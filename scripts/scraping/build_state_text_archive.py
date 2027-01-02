#!/usr/bin/env python3
"""Build the archive that ``manage.py load_law_texts`` reads.

It holds the text of every ``ok`` record of a list that
``fetch_state_source_text.py`` collected, with people's identifiers hidden:
appointments, lists of beneficiaries and agreements print the RFC, the CURP or
the voter key of private persons. The owner ruled on 2027-01-01 that Tezca does
not serve them. Each one becomes a visible note, such as ``[RFC omitido]``, and
nothing else changes: a text where anything else would change stops the build.

    python scripts/scraping/build_state_text_archive.py \\
        --ids ids.txt --out out/ --archive state-texts.zip

A company's RFC (three letters) stays, and so do the generic ones of the SAT.
It prints how many numbers it hid and in which laws, never the numbers.
"""

import argparse
import json
import re
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_DATE = r"\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
_GAP = r"[ .•\-]{0,2}"
_START = r"(?<![^\W_])"
_END = r"(?![^\W_])"
# Foreigners, sales to the public, and the SAT's example for natural persons.
_NOT_GENERIC = r"(?!(?i:X[AE]XX010101000|EXTF900101NI1))"
# A person's RFC: four letters, the second one a vowel (or X).
_RFC_NAME = r"[A-ZÑ&][AEIOUX][A-ZÑ&]{2}"

# In order: the CURP and the voter key hold what looks like an RFC.
RULES = [
    (
        rf"{_START}(?i:[A-ZÑ]{{3}}[A-ZÑ0-9]{_GAP}[0-9O]{{6}}{_GAP}[HMX]{_GAP}"
        rf"[A-ZÑ]{{5}}{_GAP}[A-Z0-9]{{2}}){_END}",
        "[CURP omitida]",
    ),
    (
        rf"{_START}(?i:[A-ZÑ]{{6}}{_GAP}\d{{8}}{_GAP}[HM]{_GAP}\d{{3}}){_END}",
        "[clave de elector omitida]",
    ),
    (
        rf"{_START}{_NOT_GENERIC}{_RFC_NAME}-?{_DATE}(?:[ -]?[A-Z0-9]{{3}})?{_END}",
        "[RFC omitido]",
    ),
    (
        rf"{_START}{_NOT_GENERIC}(?i:{_RFC_NAME}{_DATE}(?=[A-Z0-9]{{0,2}}\d)"
        rf"(?=[A-Z0-9]{{0,2}}[A-Z])[A-Z0-9]{{3}}){_END}",
        "[RFC omitido]",
    ),
    (
        rf"{_START}{_NOT_GENERIC}{_RFC_NAME}{_GAP}{_DATE}{_GAP}"
        rf"(?=[A-Z0-9]{{0,2}}[A-Z])[A-Z0-9]{{3}}{_END}",
        "[RFC omitido]",
    ),
    # Typed with a letter missing, but next to its label.
    (
        r"(?i:(?<=rfc)|(?<=r\.f\.c)|(?<=r\.f\.c\.)|(?<=rfc:))"
        rf"[ .:]{{0,3}}[A-ZÑ]{{3}}\d{{7}}[ -]?[A-Z0-9]{{2}}\d{_END}",
        " [RFC omitido]",
    ),
    (
        rf"(?i:(?<=nss)|(?<=n\.s\.s)|(?<=n\.s\.s\.))[ .:]{{0,3}}\d{{11}}{_END}",
        " [NSS omitido]",
    ),
    (
        r"(?i)(\bseg(?:uro|\.)? ?social[ .:]{0,3}|\bn\.?s\.?s[ .:]{1,3})"
        r"\d{2}-\d{2}-\d{2}-\d{4}-\d\b",
        r"\1[NSS omitido]",
    ),
    (
        r"(?i)((?:\bc\.? ?s\.? ?m\.? ?n\b|\bcartilla(?: del servicio)? militar)"
        r"[ .:nº°um]{0,12})[A-Z]-?\d{6,8}\b",
        r"\1[cartilla militar omitida]",
    ),
]
RULES = [(re.compile(pattern), note) for pattern, note in RULES]
NOTES = sorted({note.replace(r"\1", "").strip() for _, note in RULES})
_NOTE = re.compile("|".join(map(re.escape, NOTES)))


def hide_identifiers(text):
    """``(text, notes)``: the text with the identifiers hidden, and how many."""
    notes = Counter()
    for pattern, note in RULES:
        text, count = pattern.subn(note, text)
        if count:
            notes[note.replace(r"\1", "").strip()] += count
    return text, dict(notes)


def only_identifiers_changed(before, after):
    """The text between the notes is the original, in order, and is all there."""
    # An identifier has at most 30 characters, its separators included.
    lost = len(before) - len(_NOTE.sub("", after))
    if lost > 30 * len(_NOTE.findall(after)):
        return False
    position = 0
    for piece in _NOTE.split(after):
        piece = piece.rstrip(" ") if piece.strip() else ""
        found = before.find(piece, position)
        if found < 0:
            return False
        position = found + len(piece)
    return not hide_identifiers(after)[1]


def read_hidden(path):
    with open(path, encoding="utf-8", newline="") as source:
        before = source.read()
    after, notes = hide_identifiers(before)
    if notes and not only_identifiers_changed(before, after):
        raise ValueError(f"{path}: more than the identifiers would change")
    return after, notes


def build(ids, out, archive):
    """Write the archive. Returns ``(laws in it, {law_id: notes})``."""
    status = {}
    for line in (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        status[record["id"]] = record["status"]
    law_ids = sorted(law_id for law_id in ids if status.get(law_id) == "ok")
    paths = [str(out / f"{law_id}.txt") for law_id in law_ids]
    hidden = {}
    with (
        ProcessPoolExecutor(4) as pool,
        zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as target,
    ):
        texts = pool.map(read_hidden, paths, chunksize=40)
        for law_id, (text, notes) in zip(law_ids, texts):
            target.writestr(f"{law_id}.txt", text.encode("utf-8"))
            if notes:
                hidden[law_id] = notes
    return law_ids, hidden


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ids", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    options = parser.parse_args()
    ids = set(options.ids.read_text(encoding="utf-8").split())
    law_ids, hidden = build(ids, options.out, options.archive)
    for law_id, notes in hidden.items():
        print(law_id, notes)
    total = sum(sum(notes.values()) for notes in hidden.values())
    print(f"{len(law_ids)} texts; {total} identifiers hidden in {len(hidden)} of them")


if __name__ == "__main__":
    main()
