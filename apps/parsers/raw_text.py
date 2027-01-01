"""Text of a law kept whole, without articles.

Agreements, resolutions, notices and plans have no «Artículo 1». Such a
document is served as one text. These helpers say whether stored bytes are text
at all, clean what a Word or PDF extraction leaves behind, and tell a document
from a file that holds only its title. Pure: no Django, no network.
"""

import re

_SIGNATURES = (
    (b"%PDF", "pdf"),
    (b"\xd0\xcf\x11\xe0", "doc"),
    (b"PK\x03\x04", "docx"),
    (b"{\\rtf", "rtf"),
)
_HTML_RE = re.compile(rb"^\s*<(?:!doctype html|html|head|body)", re.I)

# Word's soft line and page breaks. They separate lines: deleting them glued the
# 28 articles of a regulation into one line, and none was found.
_BREAK_RE = re.compile("\r\n?|[\x0b\x0c\u2028\u2029]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")
# Word ends each table cell with BEL, and each row with one more. Deleting them
# glued the figures of a budget: «INMUEBLES10000080000».
_ROW_RE = re.compile("\x07{2,}")
# Field codes a .doc extraction prints next to, or instead of, their result.
_LINK_FIELD_RE = re.compile(r'[ \t]*HYPERLINK[ \t]+(?:\\l[ \t]+)?"[^"\n]*"[ \t]*')
_PAGE_FIELD_RE = re.compile(
    r"^[ \t]*(?:P[áa]gina[ \t]*)?PAGE(?:[ \t]*\\\*[ \t]*\w+)*[ \t]*\d*"
    r"(?:[ \t]*(?:de|/)[ \t]*NUMPAGES[ \t]*\d*)?[ \t]*$",
    re.M,
)
_SHAPE_FIELD_RE = re.compile(r"[ \t]*\bSHAPE[ \t]+\\\*[ \t]*MERGEFORMAT[ \t]*")
_EMBED_FIELD_RE = re.compile(r"[ \t]*\bEMBED[ \t]+[\w.]+(?:[ \t]+\\\w+)*[ \t]*")
OBJECT_NOTE = "[Tabla o imagen del original, no incluida]"

# A source under this length is a document only if something in it is enacted.
TITLE_ONLY_MAX = 1500
# A line that opens a provision: «Artículo Primero», «ÚNICO.-», «CLÁUSULA», «I.».
# The ordinal needs its punctuation: «SEGUNDO CONVENIO MODIFICATORIO» is a title.
_PROVISION_RE = re.compile(
    r"^\s*[“\"]?(?:art(?:[ií]culo|\.)|cl[aá]usula|a\s*\)"
    r"|(?:primer[oa]|[uú]nic[oa]|segund[oa]|I|1)\s*(?:[.\-–—:)]|$))",
    re.I | re.M,
)
# «El presente ordenamiento puede ser consultado en la siguiente liga: …»
_ELSEWHERE_RE = re.compile(
    r"consultad[oa]s?\s+en\s+(?:la|el)\s+siguiente\s+(?:liga|link|enlace)", re.I
)


def document_kind(data):
    """``pdf``, ``doc``, ``docx``, ``rtf``, ``html``, ``text`` or ``empty``."""
    for signature, kind in _SIGNATURES:
        if data.startswith(signature):
            return kind
    if _HTML_RE.match(data[:200]):
        return "html"
    return "text" if data.strip() else "empty"


def is_binary(text):
    """True when ``text`` is a PDF or Word file that was decoded as if it were text."""
    head = text[:2000]
    return "\x00" in head or head.startswith(("%PDF", "PK\x03\x04", "{\\rtf"))


def clean_text(text):
    """``text`` with plain line breaks, and no control characters or field codes."""
    text = _BREAK_RE.sub("\n", text or "")
    text = _ROW_RE.sub("\n", text).replace("\x07", " | ")
    text = _CONTROL_RE.sub("", text)
    text = _LINK_FIELD_RE.sub(" ", text)
    text = _PAGE_FIELD_RE.sub("", text)
    text = _SHAPE_FIELD_RE.sub("", text)
    text = _EMBED_FIELD_RE.sub(f" {OBJECT_NOTE} ", text)
    text = re.sub(r"[ \t\u00a0]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def is_title_only(text):
    """True when the source gives the title and not the document.

    Many files of the Orden Jurídico site hold a title and then a scanned
    picture, or a link to the state gazette («puede ser consultado en la
    siguiente liga»). Serving that as the full text would be false.
    """
    if len(text) >= TITLE_ONLY_MAX:
        return False
    return bool(_ELSEWHERE_RE.search(text)) or not _PROVISION_RE.search(text)


def _word_runs(text, length=5):
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def holds(text, parts, share=0.8):
    """True when ``text`` says what ``parts`` say: 80 % of their runs of five words.

    Not all of them: an article is stored without its heading, and its last
    words next to the first ones of the following article make no run.
    """
    runs = set().union(*(_word_runs(part) for part in parts))
    return len(runs & _word_runs(text)) >= share * len(runs)


# A law served whole is one search document. Elasticsearch refuses to highlight
# a field of more than 1,000,000 characters
# (``index.highlight.max_analyzed_offset``), and the refusal fails the whole
# search, not that one result.
RAW_TEXT_MAX = 990_000
RAW_TEXT_CUT_NOTE = "\n\n[El texto continúa en la fuente oficial.]"


def cut_raw_text(text: str) -> str:
    """``text`` within the limit, cut at a line end and saying so if it is cut."""
    if len(text) <= RAW_TEXT_MAX:
        return text
    cut = text.rfind("\n", RAW_TEXT_MAX // 2, RAW_TEXT_MAX)
    return text[: cut if cut > 0 else RAW_TEXT_MAX] + RAW_TEXT_CUT_NOTE
