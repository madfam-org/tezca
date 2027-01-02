"""Read an «acuerdo» of the DOF into its articles, in order and word for word.

Input: the HTML of one note, as SIDOF (``/notas/docFuente/<codigo>``) or
dof.gob.mx (``nota_detalle.php``) serves it. Both give the same articles.

What is read, and what is not:

* the articles, numbered with figures («Artículo 1.»), with ordinals
  («ARTÍCULO PRIMERO.-») or alone («ÚNICO.»), with the chapter they are in;
* the transitory articles;
* not the recitals before the first article, nor the signature, nor the forms
  printed after it.

A note is read strictly: an article opens only with the next number of its own
series. So the «Artículo 5.» that an amending agreement quotes stays inside the
article that quotes it, and a number missing or out of order is an error
(:func:`problems`), never a guess.

No word is added, changed or dropped. The only marks that are not in the note
are `` | `` between the cells of a table's row and the line breaks. When several
rows share a cell, the rows come first and the shared cell after them.

This module knows neither Django nor the network.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union

from bs4 import BeautifulSoup
from lxml import etree

from apps.parsers.patterns.articles import ARTICLE_HEADING_RE, ordinal_to_number

AKN_NS = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
CELL_MARK = " | "

_BLOCKS = ("div", "p", "h1", "h2", "h3", "h4")
_DELIMITER = r"\s*(?:\.\s*[-–]|\.|[-–])\s*"
_ORDINAL = r"[A-ZÁÉÍÓÚ]+(?:\s+[A-ZÁÉÍÓÚ]+)?"
_ARTICLE_RE = re.compile(
    rf"^(?:Art[ií]culo|ART[IÍ]CULO)\s+(\d+|{_ORDINAL}){_DELIMITER}(.*)$", re.DOTALL
)
_BARE_RE = re.compile(rf"^({_ORDINAL}){_DELIMITER}(.*)$", re.DOTALL)
_TRANSITORY_TITLE_RE = re.compile(
    r"^(?:ART[IÍ]CULOS?\s+)?TRANSITORIOS?\.?$", re.IGNORECASE
)
_DIVISION_RE = re.compile(
    r"^(T[ií]tulo|Cap[ií]tulo|Secci[oó]n)\s+(?:[IVXL]+|\w+(?:\s+\w+)?)\.?$",
    re.IGNORECASE,
)
_SIGNATURE_RE = re.compile(
    r"^(?:Ciudad de México|México,\s*(?:Distrito Federal|D\.\s?F\.))\s*,\s*a\s",
    re.IGNORECASE,
)
_LIST_MARK_RE = re.compile(r"^[a-zñ][.)]\s")
_AKN_TAG = {"t": "title", "c": "chapter", "s": "section"}


@dataclass
class Division:
    """A title, chapter or section, as printed: «Capítulo Primero»."""

    label: str
    heading: str = ""

    @property
    def tag(self) -> str:
        return _AKN_TAG[self.label[0].lower()]


@dataclass
class Provision:
    """One article. ``num`` is its number as printed: «1», «PRIMERO», «ÚNICO»."""

    num: str
    paragraphs: List[str] = field(default_factory=list)
    division: Optional[Division] = None

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


@dataclass
class Acuerdo:
    title: str = ""
    articles: List[Provision] = field(default_factory=list)
    transitory: List[Provision] = field(default_factory=list)
    signature: str = ""
    # Numbers out of order and chapters with no article, found while reading.
    misplaced: List[str] = field(default_factory=list)

    @property
    def text_sha256(self) -> str:
        """The fingerprint of what was read.

        The page itself changes every day (exchange rates, notices); the text
        of a published agreement does not.
        """
        lines = []
        for mark, provisions in (("", self.articles), ("T-", self.transitory)):
            for item in provisions:
                if item.division:
                    lines += [item.division.label, item.division.heading]
                lines += [mark + item.num, item.text]
        return hashlib.sha256("\n\n".join(lines).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# From the page to paragraphs and tables
# ---------------------------------------------------------------------------


@dataclass
class _Cell:
    paragraphs: List[str]
    rowspan: int = 1


_Table = List[List[_Cell]]
_Block = Union[str, _Table]


def _plain(node) -> str:
    return re.sub(r"\s+", " ", node.get_text("")).strip()


def _join_cut_sentences(paragraphs: List[str]) -> List[str]:
    """Join a sentence that the page break of the printed edition cut in two."""
    joined: List[str] = []
    for text in paragraphs:
        if (
            joined
            and joined[-1][-1].isalnum()
            and text[0].islower()
            and not _LIST_MARK_RE.match(text)
        ):
            joined[-1] = f"{joined[-1]} {text}"
        else:
            joined.append(text)
    return joined


def _leaves(node) -> List[str]:
    """The paragraphs inside a cell."""
    texts = [
        _plain(block)
        for block in node.find_all(_BLOCKS)
        if not block.find((*_BLOCKS, "table"))
    ]
    return _join_cut_sentences([t for t in texts or [_plain(node)] if t])


def _table(node) -> _Table:
    return [
        [
            _Cell(_leaves(cell), int(cell.get("rowspan") or 1))
            for cell in row.find_all(("td", "th"), recursive=False)
        ]
        for row in node.find_all("tr")
    ]


def _continues(table: _Table, previous: _Block) -> bool:
    """Whether ``table`` is the rest of ``previous``'s last row, on a new page."""
    return (
        isinstance(previous, list)
        and bool(previous)
        and len(table) == 1
        and len(table[0]) == len(previous[-1])
        and not table[0][0].paragraphs
    )


def _blocks(html: str) -> List[_Block]:
    soup = BeautifulSoup(html, "html.parser")
    for noise in soup(("script", "style", "title")):
        noise.decompose()
    for line_break in soup.find_all("br"):
        line_break.replace_with(" ")

    blocks: List[_Block] = []

    def walk(node) -> None:
        for child in node.find_all(True, recursive=False):
            if child.name == "table" and not child.find("table"):
                table = _table(child)
                if blocks and _continues(table, blocks[-1]):
                    for cell, rest in zip(blocks[-1][-1], table[0]):
                        cell.paragraphs = _join_cut_sentences(
                            cell.paragraphs + rest.paragraphs
                        )
                elif any(cell.paragraphs for row in table for cell in row):
                    blocks.append(table)
            elif child.find(("table", *_BLOCKS)):
                walk(child)
            elif text := _plain(child):
                if blocks and isinstance(blocks[-1], str):
                    blocks[-1:] = _join_cut_sentences([blocks[-1], text])
                else:
                    blocks.append(text)

    note = soup.find(id="DivDetalleNota") or soup.body or soup
    walk(note)
    return blocks


def _table_paragraphs(table: _Table) -> List[str]:
    """One paragraph a row; rows that share a cell make one paragraph."""
    paragraphs: List[str] = []
    index = 0
    while index < len(table):
        last = index
        row = index
        while row <= last:
            span = max((cell.rowspan for cell in table[row]), default=1)
            last = min(max(last, row + span - 1), len(table) - 1)
            row += 1
        group = table[index : last + 1]
        lines = [
            CELL_MARK.join("\n".join(c.paragraphs) for c in cells if c.rowspan == 1)
            for cells in group
        ]
        lines += [
            "\n".join(c.paragraphs) for cells in group for c in cells if c.rowspan > 1
        ]
        text = "\n".join(line for line in lines if line.strip(" |"))
        if text:
            paragraphs.append(text)
        index = last + 1
    return paragraphs


# ---------------------------------------------------------------------------
# From paragraphs to articles
# ---------------------------------------------------------------------------


def _position(num: str) -> Optional[int]:
    """1 for «1», «PRIMERO» and «ÚNICO»."""
    if num.isdigit():
        return int(num)
    if num.upper() in ("ÚNICO", "UNICO"):
        return 1
    return ordinal_to_number(num)


def _heading(text: str, bare: bool):
    """``(num, rest)`` when ``text`` opens with an article's number."""
    match = (_BARE_RE if bare else _ARTICLE_RE).match(text)
    if not match or _position(match.group(1)) is None:
        return None
    return match.group(1), match.group(2).strip()


def _is_single(num: str) -> bool:
    return num.upper() in ("ÚNICO", "UNICO")


def _opens_next(num: str, provisions: List[Provision]) -> bool:
    """Whether ``num`` is the next of the series the provisions follow."""
    if not provisions:
        return _position(num) == 1
    last = provisions[-1].num
    return (
        not _is_single(last)
        and not _is_single(num)
        and num.isdigit() == last.isdigit()
        and _position(num) == _position(last) + 1
    )


def read_acuerdo(html: str) -> Acuerdo:
    """Read one note. Check :func:`problems` before using the result."""
    acuerdo = Acuerdo()
    current: Optional[Provision] = None
    division: Optional[Division] = None
    awaiting_heading = False
    in_transitory = False

    for block in _blocks(html):
        if isinstance(block, list):
            if current:
                current.paragraphs += _table_paragraphs(block)
            continue
        if not acuerdo.title:
            acuerdo.title = block
        if in_transitory and _SIGNATURE_RE.match(block):
            acuerdo.signature = block
            break
        opens_division = not in_transitory and _DIVISION_RE.match(block)
        opens_transitory = acuerdo.articles and _TRANSITORY_TITLE_RE.match(block)
        if (opens_division or opens_transitory) and awaiting_heading:
            acuerdo.misplaced.append(f"{division.label} has no article")
        if opens_transitory:
            in_transitory, awaiting_heading, current = True, False, None
            continue

        series = acuerdo.transitory if in_transitory else acuerdo.articles
        heading = _heading(block, bare=in_transitory)
        if not heading and not acuerdo.articles:
            # «ÚNICO. Se modifican…»: the whole agreement is one article.
            bare = _heading(block, bare=True)
            heading = bare if bare and _is_single(bare[0]) else None
        opens_next = heading and _opens_next(heading[0], series)
        if heading and not opens_next and not (series and _is_single(series[-1].num)):
            # A single article may quote the ones it amends; another may not.
            last = series[-1].num if series else "the beginning"
            acuerdo.misplaced.append(f"{heading[0]} found after {last}")
        if opens_next:
            current = Provision(
                num=heading[0],
                paragraphs=[heading[1]] if heading[1] else [],
                division=None if in_transitory else division,
            )
            series.append(current)
            awaiting_heading = False
        elif opens_division:
            division, awaiting_heading = Division(block), True
        elif awaiting_heading and division:
            division.heading = f"{division.heading} {block}".strip()
        elif current:
            current.paragraphs.append(block)
    return acuerdo


def problems(acuerdo: Acuerdo) -> List[str]:
    """What is wrong with what was read; empty when it can be used."""
    found = []
    if not acuerdo.articles:
        found.append("no article read")
    if not acuerdo.transitory:
        found.append("no transitory article read")
    if not acuerdo.signature:
        found.append("the signature was not found, so the end of the text is unknown")
    found += acuerdo.misplaced
    for name, series in (
        ("article", acuerdo.articles),
        ("transitory article", acuerdo.transitory),
    ):
        found += [f"{name} {item.num} is empty" for item in series if not item.text]
    return found


# ---------------------------------------------------------------------------
# Akoma Ntoso
# ---------------------------------------------------------------------------


def _el(parent, tag: str, text: Optional[str] = None, **attrs):
    node = etree.SubElement(parent, f"{{{AKN_NS}}}{tag}", **attrs)
    if text is not None:
        node.text = text
    return node


def _index_paragraphs(paragraphs: List[str]) -> List[str]:
    """``paragraphs`` with no quoted heading at the start of any of them.

    The indexer drops an «Artículo 5.» that opens a ``<p>``, because in a law it
    repeats the article's own number. In an agreement that amends another one
    it says which article the text that follows replaces.
    """
    safe: List[str] = []
    for text in paragraphs:
        if safe and ARTICLE_HEADING_RE.match(text):
            safe[-1] = f"{safe[-1]}\n\n{text}"
        else:
            safe.append(text)
    return safe


def _article(parent, item: Provision, eid: str, num: str) -> None:
    article = _el(parent, "article", eId=eid, id=eid)
    _el(article, "num", num)
    for index, text in enumerate(_index_paragraphs(item.paragraphs), start=1):
        paragraph = _el(article, "paragraph", eId=f"{eid}-para-{index}")
        _el(_el(paragraph, "content"), "p", text)


def build_akn(acuerdo: Acuerdo, metadata: Dict[str, str]) -> str:
    """Write ``acuerdo`` as the XML that ``index_laws`` reads.

    ``metadata``: ``official_id``, ``publication_date`` and ``author``
    (``#stps``). The public ids are «1» or «PRIMERO» for the articles, as
    printed, and ``T-1`` for the transitory ones.
    """
    date = metadata["publication_date"]
    work = f"/mx/fed/acuerdo/{date}/{metadata['official_id']}"
    root = etree.Element(f"{{{AKN_NS}}}akomaNtoso", nsmap={None: AKN_NS})
    act = _el(root, "act", name="acuerdo")
    ident = _el(_el(act, "meta"), "identification", source="#tezca-dof-acuerdo")
    for tag, uri, name, author in (
        ("FRBRWork", work, "", metadata["author"]),
        ("FRBRExpression", f"{work}/spa@{date}", "", metadata["author"]),
        ("FRBRManifestation", f"{work}/spa@{date}", ".xml", "#tezca-dof-acuerdo"),
    ):
        node = _el(ident, tag)
        _el(node, "FRBRthis", value=f"{uri}/main{name}")
        _el(node, "FRBRuri", value=uri)
        _el(node, "FRBRdate", date=date, name="publication")
        _el(node, "FRBRauthor", href=author)
        if tag == "FRBRWork":
            _el(node, "FRBRcountry", value="mx")
        elif tag == "FRBRExpression":
            _el(node, "FRBRlanguage", language="spa")

    body = _el(act, "body")
    parent, shown, count = body, None, 0
    for position, item in enumerate(acuerdo.articles, start=1):
        if item.division is not shown:
            shown, count = item.division, count + 1
            eid = f"{shown.tag}-{count}"
            parent = _el(body, shown.tag, eId=eid, id=eid)
            _el(parent, "num", shown.label)
            if shown.heading:
                _el(parent, "heading", shown.heading)
        _article(parent, item, f"art-{position}", f"Artículo {item.num}")

    if acuerdo.transitory:
        container = _el(body, "hcontainer", name="transitorios", eId="transitorios")
        _el(container, "heading", "Transitorios")
        for position, item in enumerate(acuerdo.transitory, start=1):
            _article(container, item, f"trans-{position}", item.num)

    return etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", pretty_print=True
    ).decode("utf-8")
