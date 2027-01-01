#!/usr/bin/env python3
"""Fetch the source text of state laws from the Orden Jurídico Nacional site.

For a list of Tezca ids (``17_nl_86884``) it opens the law's page, downloads
the document the page links and writes its text as UTF-8. It is the first step
of ``docs/runbooks/state-laws-without-text.md`` and runs OUTSIDE the cluster:
the API image has nothing that reads a Word 97 file.

    LOCAL_LEGAL_DATA_OPS=yes python scripts/scraping/fetch_state_source_text.py \\
        --ids ids.txt --out out/

Writes ``out/<id>.txt`` and one line per law in ``out/manifest.jsonl``. Only the
text is kept; ``--keep-source`` keeps the documents too. Run it again to go on
where it stopped: a law whose line has a final status is skipped.

The site is slow. Keep ``--workers`` at 2, never above 4.
"""

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urljoin

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from apps.parsers.raw_text import clean_text, document_kind, is_title_only  # noqa: E402

BASE_URL = "http://compilacion.ordenjuridico.gob.mx/"
USER_AGENT = "Mozilla/5.0 (compatible; TezcaBot/1.0)"
MAX_WORKERS = 4
MIN_CHARS = 100
# Statuses worth another try: the site or the network failed, not the document.
RETRYABLE = {"page_failed", "download_failed"}

_LINK_RE = re.compile(r"""href=["']([^"']*obtenerdoc\.php[^"']*)["']""", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_ID_RE = re.compile(r"_(\d+)$")
_FIELDS = {
    "publication_date": "Fecha de publicación",
    "law_status": "Estatus",
    "type": "Tipo",
}


def archive_number(law_id):
    """``"86884"`` for ``17_nl_86884``: the site's own number for the document."""
    match = _ID_RE.search(law_id)
    return match.group(1) if match else None


def page_url(law_id):
    return f"{BASE_URL}fichaOrdenamiento2.php?idArchivo={archive_number(law_id)}&ambito=ESTATAL"


def parse_page(page):
    """Title, download link and the printed fields of a law's page."""
    found = {}
    link = _LINK_RE.search(page)
    if link:
        href = html.unescape(link.group(1)).replace("\\", "/")
        found["download_url"] = urljoin(BASE_URL, quote(href, safe="/?&=%:+"))
    title = re.search(r'class="td_titulo_gral"[^>]*>(.*?)</TD>', page, re.I | re.S)
    if title:
        found["title"] = _plain(title.group(1))
    cells = [_plain(c) for c in re.split(r"(?i)</td>", page)]
    cells = [c for c in cells if c]
    for key, label in _FIELDS.items():
        for cell, following in zip(cells, cells[1:]):
            if cell.rstrip(":").strip() == label:
                found[key] = following
                break
    return found


def _plain(fragment):
    return " ".join(html.unescape(_TAG_RE.sub(" ", fragment)).split())


def extract_text(path, kind):
    """Text of a downloaded document, or ``""`` when nothing here can read it."""
    if kind == "pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages)
    if kind == "text":
        from apps.api.utils.paths import _decode_bytes

        return _decode_bytes(Path(path).read_bytes())
    if kind not in ("doc", "docx", "rtf", "html"):
        return ""
    if shutil.which("textutil"):
        command = ["textutil", "-convert", "txt", "-encoding", "UTF-8", "-stdout"]
        # The site names every file .doc; the format comes from its content.
        command += ["-format", kind, str(path)]
    elif kind == "doc" and shutil.which("antiword"):
        command = ["antiword", "-w", "0", "-m", "UTF-8.txt", str(path)]
    else:
        raise RuntimeError("needs textutil (macOS) or antiword to read Word files")
    done = subprocess.run(command, capture_output=True, timeout=120)
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


class Fetcher:
    def __init__(self, out, keep_source=False, delay=1.0, retries=3):
        self.out = Path(out)
        self.keep_source = keep_source
        self.delay = delay
        self.retries = retries
        self._local = threading.local()

    def _get(self, url):
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
            self._local.session.headers["User-Agent"] = USER_AGENT
        for attempt in range(self.retries):
            try:
                time.sleep(self.delay * 2**attempt)
                response = self._local.session.get(url, timeout=120)
                response.raise_for_status()
                return response.content
            except requests.RequestException as error:
                print(f"  {url}: {error}", file=sys.stderr)
        return None

    def fetch(self, law_id):
        """One manifest record. ``status`` is ``ok`` or says what is missing."""
        record = {"id": law_id, "source_url": page_url(law_id)}
        page = self._get(record["source_url"])
        if page is None:
            return {**record, "status": "page_failed"}
        record.update(parse_page(page.decode("latin-1")))
        if "download_url" not in record:
            return {**record, "status": "no_link"}
        data = self._get(record["download_url"])
        if data is None:
            return {**record, "status": "download_failed"}
        kind = document_kind(data)
        record.update(
            kind=kind, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
        )
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / f"source.{kind}"
            source.write_bytes(data)
            try:
                text = clean_text(extract_text(source, kind))
            except Exception as error:  # noqa: BLE001 - one bad file, not the run
                return {**record, "status": "unreadable", "error": str(error)[:200]}
            if self.keep_source:
                shutil.copy(source, self.out / f"{law_id}.{kind}")
        record["chars"] = len(text)
        if len(text) < MIN_CHARS:
            # A scan: a picture of the pages, with no text in the file.
            return {**record, "status": "no_text"}
        if is_title_only(text):
            return {**record, "status": "title_only"}
        (self.out / f"{law_id}.txt").write_text(text, encoding="utf-8")
        return {**record, "status": "ok"}


def read_manifest(path):
    """Last record per law id."""
    records = {}
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                records[record["id"]] = record
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ids", required=True, help="File with one law id per line")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds per request")
    parser.add_argument("--keep-source", action="store_true")
    parser.add_argument(
        "--min-free-mb", type=int, default=500, help="Stop below this free disk"
    )
    args = parser.parse_args(argv)
    if os.environ.get("LOCAL_LEGAL_DATA_OPS") != "yes":
        parser.error("set LOCAL_LEGAL_DATA_OPS=yes to download legal documents")
    if not 1 <= args.workers <= MAX_WORKERS:
        parser.error(f"--workers must be 1 to {MAX_WORKERS}: the site is slow")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "manifest.jsonl"
    known = read_manifest(manifest)
    wanted = [i.strip() for i in Path(args.ids).read_text().splitlines() if i.strip()]
    bad = [i for i in wanted if not archive_number(i)]
    if bad:
        parser.error(f"not Orden Jurídico ids: {', '.join(bad[:5])}")
    todo = [
        i
        for i in dict.fromkeys(wanted)
        if i not in known or known[i]["status"] in RETRYABLE
    ]
    print(f"{len(wanted)} laws, {len(todo)} to fetch")

    fetcher = Fetcher(out, args.keep_source, args.delay)
    lock = threading.Lock()
    stop = threading.Event()
    counts = {}

    def work(law_id):
        if stop.is_set():
            return
        if shutil.disk_usage(out).free < args.min_free_mb * 1024**2:
            stop.set()
            return
        record = fetcher.fetch(law_id)
        with lock:
            with manifest.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            counts[record["status"]] = counts.get(record["status"], 0) + 1
            done = sum(counts.values())
            if done % 25 == 0:
                print(f"  {done}/{len(todo)} {counts}", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(work, todo))
    print(f"Done: {counts}")
    if stop.is_set():
        print(f"Stopped: under {args.min_free_mb} MB free", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
