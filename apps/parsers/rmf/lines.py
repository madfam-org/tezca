"""Typographic lines of an RMF PDF: text + font style + horizontal alignment.

The RMF is typeset with a fixed visual grammar, in the DOF edition as well as
in SAT's compiled ("compilada") edition:

* the epígrafe (rule title) is **bold**, left-aligned at the body indent;
* the rule number (``3.13.1.``) hangs to the left of the body indent, on the
  same line as the first words of the rule;
* the legal references that close a rule (``LISR 113-E, 113-G, CFF 27``) are
  *italic*;
* Títulos, Capítulos and Secciones are bold and centred;
* the compiled edition adds compiler notes before an amended rule: a
  ***bold-italic*** marker (``Regla 2.1.6.``) followed by italic
  ``- Reformada en la Primera RMRMF …`` lines.

Plain-text extraction (``pdftotext``) loses exactly that information, so a
title cannot be told apart from the last line of the previous rule, and a
wrapped cross-reference such as "conforme a la regla\\n2.3.8. y la ficha …"
looks like a new rule. This module keeps style and alignment per line; the
segmenter in :mod:`apps.parsers.rmf.segmenter` works only on these
``SourceLine`` records, so it is pure and can be tested on a fixture without
the PDF.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

STYLE_REGULAR = "regular"
STYLE_BOLD = "bold"
STYLE_ITALIC = "italic"
STYLE_BOLD_ITALIC = "bold_italic"

ALIGN_HANGING = "hanging"  # left of the body indent: rule numbers, ordinals
ALIGN_BODY = "body"  # at the body indent: paragraphs, epígrafes
ALIGN_INSET = "inset"  # right of the body indent: fracciones, centred headings

# Distance (PDF points) from the body indent that still counts as "at" it.
# Measured: body 128 / numbers 70 (compiled), body 156 / numbers 99 (DOF);
# fracciones sit at +42 or more.
_ALIGN_TOLERANCE = 15.0


@dataclass(frozen=True)
class SourceLine:
    text: str
    style: str = STYLE_REGULAR
    align: str = ALIGN_BODY
    page: int = 0


def style_from_fonts(fontnames: Iterable[str]) -> str:
    """Majority style of a line from its characters' PDF font names."""
    counts: Counter = Counter()
    for name in fontnames:
        lowered = (name or "").lower()
        bold = "bold" in lowered or "black" in lowered
        italic = "italic" in lowered or "oblique" in lowered
        if bold and italic:
            counts[STYLE_BOLD_ITALIC] += 1
        elif bold:
            counts[STYLE_BOLD] += 1
        elif italic:
            counts[STYLE_ITALIC] += 1
        else:
            counts[STYLE_REGULAR] += 1
    if not counts:
        return STYLE_REGULAR
    return counts.most_common(1)[0][0]


def classify_align(x0: float, body_x: float) -> str:
    if x0 < body_x - _ALIGN_TOLERANCE:
        return ALIGN_HANGING
    if x0 > body_x + _ALIGN_TOLERANCE:
        return ALIGN_INSET
    return ALIGN_BODY


# --------------------------------------------------------------------------
# Page furniture
# --------------------------------------------------------------------------

_PAGE_NUMBER_RE = re.compile(r"^Página \d+ de \d+$")
# SAT compiled edition: a three-line disclaimer at the foot of every page.
_COMPILED_FOOTER_RE = re.compile(r"^NOTA: Este documento constituye una compilación")
# DOF running head: "Domingo 28 de diciembre de 2025 DIARIO OFICIAL" (either
# order), sometimes with "(Edición Vespertina)".
_DOF_HEAD_RE = re.compile(
    r"^(?:\d+\s+)?(?:\(Edición Vespertina\)\s*)?"
    r"(?:(?:Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo)\s+\d{1,2}\s+de\s+\w+\s+de\s+\d{4}\s+DIARIO OFICIAL"
    r"|DIARIO OFICIAL\s+(?:Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo)\s+\d{1,2}\s+de\s+\w+\s+de\s+\d{4})"
    r"(?:\s*\(Edición Vespertina\))?(?:\s+\d+)?$"
)


def drop_page_furniture(lines: Sequence[SourceLine]) -> List[SourceLine]:
    """Remove running heads, page numbers and the compiled-edition footer.

    ``lines`` must be one page, top to bottom. The compiled footer always
    closes the page, so everything from its first line down is dropped.
    """
    kept: List[SourceLine] = []
    for line in lines:
        text = line.text.strip()
        if _COMPILED_FOOTER_RE.match(text):
            break
        if _PAGE_NUMBER_RE.match(text) or _DOF_HEAD_RE.match(text):
            continue
        kept.append(line)
    return kept


# --------------------------------------------------------------------------
# PDF extraction (pdfplumber)
# --------------------------------------------------------------------------


# Pages read per open of the PDF. pdfminer keeps every object it has parsed
# for as long as the document is open, so one open over a whole 860-page RMF
# grew past 1.4 GB and got the production worker container OOM-killed
# (2026-11-10). Re-opening per chunk bounds memory to one chunk's objects.
DEFAULT_CHUNK_PAGES = 40


def page_count(pdf_path: Path | str) -> int:
    import pdfplumber

    with pdfplumber.open(str(pdf_path)) as pdf:
        return len(pdf.pages)


def extract_raw(pdf_path: Path | str, first: int, last: int) -> List[tuple]:
    """``(page_no, text, style, x0)`` for pages ``first``..``last`` (1-based,
    inclusive), from a fresh open of the PDF."""
    import pdfplumber  # heavy import, only needed when reading a PDF

    raw: List[tuple] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_no in range(first, min(last, len(pdf.pages)) + 1):
            page = pdf.pages[page_no - 1]
            for line in page.extract_text_lines(return_chars=True):
                text = re.sub(r"\s+", " ", line["text"]).strip()
                if not text:
                    continue
                style = style_from_fonts(
                    c.get("fontname", "") for c in line["chars"] if c["text"].strip()
                )
                raw.append((page_no, text, style, float(line["x0"])))
            page.flush_cache()
    return raw


def extract_lines(
    pdf_path: Path | str,
    chunk_pages: int = DEFAULT_CHUNK_PAGES,
    *,
    source_pages: tuple[int, int] | None = None,
) -> List[SourceLine]:
    """Read the full PDF or a 1-based, inclusive range of its original pages.

    A complete DOF issue can include a cover, annexes and unrelated texts.
    Keep page references in the source's numbering and measure indentation
    only within the resolution. Never crop or re-save the signed PDF.

    The PDF is read ``chunk_pages`` pages per open (see
    ``DEFAULT_CHUNK_PAGES``). The body indent is measured once per document
    (the most common left edge of regular-weight lines): the RMF keeps one
    indent throughout, while a per-page measure is skewed on pages made mostly
    of fracciones.
    """
    total = page_count(pdf_path)
    start, end = (1, total) if source_pages is None else source_pages
    if not 1 <= start <= end <= total:
        raise ValueError(f"Invalid RMF page range {start}..{end} for {total} pages")
    raw: List[tuple] = []
    for first in range(start, end + 1, chunk_pages):
        raw.extend(extract_raw(pdf_path, first, min(first + chunk_pages - 1, end)))
    return lines_from_raw(raw)


def lines_from_raw(raw: Sequence[tuple]) -> List[SourceLine]:
    """Classify alignment against the document's body indent and drop page
    furniture. ``raw`` is ``(page_no, text, style, x0)`` in page order."""
    left_edges: Counter = Counter(
        round(x0) for _page, _text, style, x0 in raw if style == STYLE_REGULAR
    )
    if not raw:
        return []
    body_x = float(left_edges.most_common(1)[0][0]) if left_edges else raw[0][3]

    lines: List[SourceLine] = []
    page_lines: List[SourceLine] = []
    current_page = raw[0][0]
    for page_no, text, style, x0 in raw:
        if page_no != current_page:
            lines.extend(drop_page_furniture(page_lines))
            page_lines = []
            current_page = page_no
        page_lines.append(
            SourceLine(
                text=text, style=style, align=classify_align(x0, body_x), page=page_no
            )
        )
    lines.extend(drop_page_furniture(page_lines))
    return lines


# --------------------------------------------------------------------------
# JSON Lines round-trip (fixtures and extraction caches)
# --------------------------------------------------------------------------


def dump_jsonl(lines: Iterable[SourceLine], path: Path | str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for line in lines:
            fh.write(json.dumps(asdict(line), ensure_ascii=False) + "\n")


def load_jsonl(path: Path | str) -> List[SourceLine]:
    out: List[SourceLine] = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if raw:
                out.append(SourceLine(**json.loads(raw)))
    return out
