#!/usr/bin/env python3
"""Compare data/law_registry.json with the Chamber of Deputies' index of laws.

Two pages are read and no PDF: the index of federal laws (index.htm) and the
list of abrogated laws (abroga.htm). Four differences are reported:

* a law of the index that no registry entry names;
* a registry address that is in neither page (moved or gone);
* a law the Chamber marks as abrogated and the registry does not;
* a publication date that is not the one the Chamber prints.

Detection only: this never edits the registry. Correcting an entry means
opening its PDF (docs/runbooks/registry-refresh-2027-01.md). Not compared:
the reglamentos of laws (regley.htm) and instruments published outside the
Chamber's site.

Why this runs outside the cluster: the Chamber's site refuses it. The weekly
``.github/workflows/registry-index-watch.yml`` runs this on a GitHub-hosted
runner.

Usage::

    python3 scripts/check_registry_index.py [--report out.md]
    python3 scripts/check_registry_index.py --index saved.htm --abrogated saved2.htm

Exit codes: 0 = compared (the differences are in the report and their number
in the ``difference_count`` GitHub output), 2 = a page could not be read, or
it lists far fewer laws than it should.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from apps.scraper.utils.law_name import normalize_law_name  # noqa: E402

BASE = "https://www.diputados.gob.mx/LeyesBiblio/"
INDEX_URL = BASE + "index.htm"
ABROGATED_URL = BASE + "abroga.htm"
REGISTRY = REPO_ROOT / "data" / "law_registry.json"
USER_AGENT = "Mozilla/5.0 (compatible; registry-index-watch)"

# 322 and 175 on 2027-01-01. Far fewer rows means a cut download or a new
# layout, which would otherwise read as hundreds of dead addresses.
MIN_INDEX_ROWS = 250
MIN_ABROGATED_ROWS = 120

# The folders the two pages list. ``regley/`` has a page of its own.
COMPARED_FOLDERS = ("pdf/", "abro/")

_ROW_RE = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)
_PDF_RE = re.compile(r"href\s*=\s*[\"']([^\"']+\.pdf)[\"']", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_DATE = r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})"
# Row number («061A», or «A» for an abrogated law), title, first DOF date. The
# Ordenanza General de la Armada prints a range of days («DOF 01 al
# 08/01/1912»): the first day is its date.
_LAW_RE = re.compile(
    r"^(?:[\s|]|\d+[A-Z]?(?=\s)|A(?=\s))*(?P<title>\S.*?)"
    rf"\s*DOF\s+(?:(?P<first>\d{{1,2}})\s+al\s+)?{_DATE}"
)
_ABROGATED_RE = re.compile(rf"abrogad[oa]\b(?P<when>[^()]*?{_DATE})?", re.IGNORECASE)


class Row(NamedTuple):
    """One law as the Chamber lists it."""

    path: str
    title: str
    published: str
    # None: no note. "": abrogated, no date given. Else the ISO date.
    abrogated: Optional[str] = None


def _iso(day: str, month: str, year: str) -> str:
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def parse_rows(page: str) -> List[Row]:
    """The laws of one page, in page order."""
    rows = []
    for raw in _ROW_RE.findall(page):
        pdf = _PDF_RE.search(raw)
        path = html.unescape(pdf.group(1)) if pdf else ""
        if not path.lower().startswith(COMPARED_FOLDERS):
            continue
        text = " ".join(html.unescape(_TAG_RE.sub(" ", raw)).split())
        law = _LAW_RE.match(text)
        if not law:
            # Kept, so that the report shows it: skipping it would hide a law.
            rows.append(Row(path, text[:200], "unreadable"))
            continue
        day, month, year = law.group(3, 4, 5)
        note = _abrogation_note(text[law.end() :])
        rows.append(
            Row(
                path=path,
                title=law.group("title").strip(),
                published=_iso(law.group("first") or day, month, year),
                abrogated=note,
            )
        )
    return rows


def _abrogation_note(text: str) -> Optional[str]:
    """«Ley abrogada el 01/01/2027» → its date; «Ley Abrogada» → "".

    The next column holds the date of the last decree («Ley Abrogada DOF
    22/05/2026»), which is not the day the law ends.
    """
    match = _ABROGATED_RE.search(text)
    if not match:
        return None
    when = match.group("when")
    if when is None or "DOF" in when:
        return ""
    return _iso(*re.search(_DATE, when).groups())


def _key(title: str) -> str:
    plain = unicodedata.normalize("NFD", title.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", plain.encode("ascii", "ignore").decode()))


def _path(url: str) -> Optional[str]:
    """The address inside the Chamber's library, or None outside it."""
    _, found, path = (url or "").partition("/LeyesBiblio/")
    return path if found and path.lower().startswith(COMPARED_FOLDERS) else None


def compare(
    entries: List[dict], index: List[Row], abrogated: List[Row], today: str
) -> Dict[str, List[dict]]:
    """The differences, by kind. ``today`` is an ISO date."""
    in_index = {row.path.lower(): row for row in index}
    in_abrogated = {row.path.lower(): row for row in abrogated}
    by_title: Dict[str, List[Row]] = {}
    for row in {**in_abrogated, **in_index}.values():
        by_title.setdefault(_key(row.title), []).append(row)

    result: Dict[str, List[dict]] = {
        kind: [] for kind in ("new", "gone", "abrogated", "date", "announced")
    }
    known = {(_path(e.get("url")) or "").lower() for e in entries}
    moved_to = set()

    for entry in entries:
        path = _path(entry.get("url"))
        # A retired id repeats the address of the entry that is kept.
        if path is None or entry.get("status") == "retired":
            continue
        row = in_index.get(path.lower()) or in_abrogated.get(path.lower())
        if row is None:
            same = [
                r
                for r in by_title.get(_key(normalize_law_name(entry["name"])), [])
                if r.path.lower() not in known
            ]
            dated = [r for r in same if r.published == entry.get("publication_date")]
            # Two laws can share a title; the date tells them apart.
            row = dated[0] if dated else None
            moved_to.update(r.path.lower() for r in dated)
            result["gone"].append(
                {"entry": entry, "path": path, "now": dated or same, "sure": bool(row)}
            )
            if row is None:
                continue
        elif row.published != entry.get("publication_date"):
            result["date"].append({"entry": entry, "row": row})

        if entry.get("status") == "abrogated":
            continue
        listed = in_abrogated.get(row.path.lower())
        if listed is None and row.abrogated is None:
            continue
        since = row.abrogated or (listed.abrogated if listed else None)
        ahead = listed is None and bool(since) and since > today
        result["announced" if ahead else "abrogated"].append(
            {"entry": entry, "since": since}
        )

    result["new"] = [
        {"row": row}
        for row in index
        if row.path.lower() not in known and row.path.lower() not in moved_to
    ]
    return result


def count(differences: Dict[str, List[dict]]) -> int:
    """What needs an operator. An abrogation still to come does not."""
    return sum(len(v) for kind, v in differences.items() if kind != "announced")


def _cell(text: object) -> str:
    """Page text made safe for a table cell of a GitHub issue."""
    return re.sub(r"[|<>\[\]`@\\]", " ", str(text)).strip()


def _link(path: str) -> str:
    return f"[{_cell(path)}]({BASE}{urllib.request.quote(path)})"


def _table(title: str, header: List[str], rows: List[List[str]]) -> List[str]:
    if not rows:
        return []
    return [
        f"### {title}: {len(rows)}",
        "",
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *["| " + " | ".join(row) + " |" for row in rows],
        "",
    ]


def build_report(
    differences: Dict[str, List[dict]], index_rows: int, abrogated_rows: int, today: str
) -> str:
    def law(entry: dict) -> List[str]:
        return [f"`{_cell(entry['id'])}`", _cell(normalize_law_name(entry["name"]))]

    def now(item: dict) -> str:
        if not item["now"]:
            return "Not found by its title"
        places = ", ".join(f"{_link(r.path)} (DOF {r.published})" for r in item["now"])
        return places if item["sure"] else f"Same title, other date: {places}"

    def when(item: dict) -> str:
        return item["since"] or "No date given"

    lines = [
        f"## Registry and Chamber's index: {count(differences)} difference(s)",
        "",
        f"Read on {today}: [index]({INDEX_URL}), {index_rows} laws; "
        f"[abrogated laws]({ABROGATED_URL}), {abrogated_rows}.",
        "",
        *_table(
            "In the index, not in the registry",
            ["Law", "Published", "PDF"],
            [
                [_cell(i["row"].title), i["row"].published, _link(i["row"].path)]
                for i in differences["new"]
            ],
        ),
        *_table(
            "Registry address in neither page",
            ["Id", "Law", "Address", "Now at"],
            [[*law(i["entry"]), _cell(i["path"]), now(i)] for i in differences["gone"]],
        ),
        *_table(
            "Abrogated for the Chamber, not in the registry",
            ["Id", "Law", "Since"],
            [[*law(i["entry"]), when(i)] for i in differences["abrogated"]],
        ),
        *_table(
            "Another publication date",
            ["Id", "Law", "Registry", "Chamber"],
            [
                [
                    *law(i["entry"]),
                    _cell(i["entry"].get("publication_date")),
                    i["row"].published,
                ]
                for i in differences["date"]
            ],
        ),
        *_table(
            "Announced, nothing to do yet",
            ["Id", "Law", "Abrogated by"],
            [[*law(i["entry"]), when(i)] for i in differences["announced"]],
        ),
    ]
    if count(differences):
        lines += [
            "Next step: open each PDF, correct `data/law_registry.json` and the titles "
            "in `tests/fixtures/law_registry_pdf_titles.json`, and take production "
            "through the steps of `docs/runbooks/registry-refresh-2027-01.md`. The day "
            "a law ends is in the decree, not in these pages.",
            "",
        ]
    return "\n".join(lines)


def fetch(url: str, attempts: int = 3, wait: float = 20) -> str:
    """The page as text. The server drops a connection now and then."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
                return response.read().decode("cp1252", errors="replace")
        except Exception as exc:
            if attempt == attempts:
                raise
            print(f"Attempt {attempt} failed: {exc}", file=sys.stderr)
            time.sleep(wait)
    raise AssertionError("unreachable")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--index", help="Read a saved index.htm instead of fetching")
    parser.add_argument("--abrogated", help="Read a saved abroga.htm instead")
    parser.add_argument("--registry", default=str(REGISTRY))
    parser.add_argument("--report", help="Write the markdown report here")
    args = parser.parse_args(argv)

    pages = []
    for saved, url, least in (
        (args.index, INDEX_URL, MIN_INDEX_ROWS),
        (args.abrogated, ABROGATED_URL, MIN_ABROGATED_ROWS),
    ):
        try:
            page = (
                Path(saved).read_text(encoding="cp1252", errors="replace")
                if saved
                else fetch(url)
            )
        except Exception as exc:  # network, HTTP errors, a cut download
            print(f"Cannot read {saved or url}: {exc}", file=sys.stderr)
            return 2
        rows = parse_rows(page)
        if len(rows) < least:
            print(
                f"{saved or url} lists {len(rows)} laws, fewer than {least}: "
                "cut download or new layout",
                file=sys.stderr,
            )
            return 2
        pages.append(rows)

    registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    today = datetime.date.today().isoformat()
    differences = compare(registry["federal_laws"], *pages, today)
    report = build_report(differences, len(pages[0]), len(pages[1]), today)
    print(report)
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as fh:
            fh.write(f"difference_count={count(differences)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
