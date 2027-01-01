"""Compare a law's served articles with its official consolidated text.

Read-only and pure (``re``, ``difflib``, ``unicodedata``): no Django, no
Elasticsearch, no network. ``check_source_parity`` (the management command)
feeds it the official text and the articles the corpus serves; this module
says which articles are missing, which do not match, and which substantive ids
carry text that is not the article at all (a transitorio, a decree, a fe de
erratas).

The official side is split with its OWN heading reader, deliberately simpler
than the ingestion parser (``AkomaNtosoGeneratorV2``): a check that reused the
parser would agree with every parser bug. Ids follow the corpus convention:

* plain articles keep the printed ordinal: «Artículo 1o.-» → ``1o``,
  «Artículo 29.-» → ``29``, «Artículo 1º.-» → ``1``;
* suffixed articles drop it and join the suffix with a hyphen:
  «Artículo 1o.-A.-» → ``1-A``, «Artículo 17 -B.-» → ``17-B``,
  «Artículo 82-Bis.» → ``82-Bis``, «Artículo 32 Bis.-» → ``32-Bis``,
  «Artículo 3o. Bis.-» → ``3-Bis``, «Artículo 5 A.» → ``5-A`` (LSS),
  «Artículo 1o.-A BIS.-» → ``1-A-BIS``, «Artículo 18-H QUÁTER.» →
  ``18-H-QUÁTER`` (the Latin suffix keeps its printed case, as the parser
  has always done);
* a number after the number stays: «ARTÍCULO 58-2.-» → ``58-2`` (LFPCA),
  «Artículo 195-K-1.-» → ``195-K-1`` (LFD).
"""

import difflib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from apps.parsers.patterns.structure import CAPTIONS_MAX

# Latin suffixes are read by their shape, not from a list, so a suffix the
# ingestion parser does not know yet («78 Novodecies», «84 Sexíes») still shows
# up here as an article the corpus is missing.
LATIN = r"(?i:bis|ter|qu[áa]ter|[a-záéíóú]{2,16}(?:[ií]es|[iv]mus|[nt]us|vus|enus))"
_LETTER_AFTER = r"(?![A-Za-zÁÉÍÓÚÜÑáéíóúüñ])"

_HEAD_RE = re.compile(
    r"^(?:Art[íi]culo|ART[ÍI]CULO)\s+(\d{1,2},\d{3}(?=\s*\.)|\d{1,4})"
    r"(?:\s*(/?o|º|°)" + _LETTER_AFTER + ")?"
)
# What may follow the number: a letter after a dash (".-A", " -B", "-C"),
# then a Latin suffix (" BIS", "-Bis", " Ter"), then the heading delimiter.
_LETTER_RE = re.compile(
    r"\s*\.?\s*-([A-ZÑ])"
    + _LETTER_AFTER
    + r"|-\s+([A-ZÑ])(?=\s*\.\s*[-–])"  # «Artículo 81- B.-» (LGOAAC)
    + r"|\s+([A-Za-zÑñ])(?=\s*\.|\s+"
    + LATIN
    + r"\b)"
)
_LATIN_RE = re.compile(
    r"\s*\.?\s*-?\s*("
    + LATIN
    + r"(?:(?:\s+|-)\d+(?:\s+[A-Z](?=\s*\.))?)?)"
    + _LETTER_AFTER
)
# The number after the number or its letter: «58-2.-», «195-K-1.-».
_SUB_NUMBER_RE = re.compile(r"-(\d{1,2})(?!\d)")
_DELIM_RE = re.compile(r"\s*(?:\.\s*-|\.|-|–)\s*")

_TRANSITORIOS_LINE_RE = re.compile(
    r"^\s*(?:ART[ÍI]CULOS?\s+)?TRANSITORIOS?\s*:?\s*$|"
    r"^\s*DISPOSICIONES?\s+TRANSITORIAS?\s*$",
    re.IGNORECASE,
)
# The publishing decree's own provisions after a consolidated law's last
# article (LISR: «DISPOSICIONES DE VIGENCIA TEMPORAL DE LA LEY…»).
_BODY_END_RE = re.compile(
    r"^\s*DISPOSICIONES\s+(?:DE\s+VIGENCIA\s+TEMPORAL|TRANSITORIAS)\s+DE\s+(?:LA|EL)\b"
)
_STRUCTURE_LINE_RE = re.compile(
    r"^\s*(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|PARTE)\s+[IVXLC\d]+\b|"
    r"^\s*(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|PARTE)\s+[A-ZÁÉÍÓÚ]+[OA]\b",
    re.IGNORECASE,
)
# Text after a structure heading's number that makes the line prose (a wrapped
# cross-reference such as «Título IV, Capítulo II, Secciones I y II de la Ley…»).
_STRUCTURE_PROSE_RE = re.compile(
    r"^(?:[,;a-záéíóúüñ]|(?i:LIBROS?|T[ÍI]TULOS?|CAP[ÍI]TULOS?|SECCI(?:[ÓO]N|ONES)|PARTES?)\b)"
)
_REFORM_NOTE_RE = re.compile(
    r"(?:Art[íi]culo|Fracci[óo]n|P[áa]rrafo|Inciso|Apartado|Cap[íi]tulo|"
    r"T[íi]tulo|Secci[óo]n|Denominaci[óo]n|Numeral|Subinciso|Ep[íi]grafe|Fe\s+de\s+erratas)"
    r"[^.\n]{0,80}?\s(?:reformad|adicionad|derogad|abrogad|recorrid|modificad)"
    r"[oa]s?[^\n]{0,60}?DOF\s+\d{1,2}-\d{1,2}-\d{4}(?:\s*,\s*\d{1,2}-\d{1,2}-\d{4})*",
    re.IGNORECASE,
)
_BARE_REFORM_NOTE_RE = re.compile(
    r"(?:Reformad|Adicionad|Derogad|Abrogad|Recorrid)[oa]s?\s+DOF\s+"
    r"\d{1,2}-\d{1,2}-\d{4}(?:\s*,\s*\d{1,2}-\d{1,2}-\d{4})*",
    re.IGNORECASE,
)
_FE_DE_ERRATAS_RE = re.compile(r"\bFe\s+de\s+erratas\b[^\n]{0,40}DOF", re.IGNORECASE)

# Text that is never a substantive article's own text.
_TRANSITORIO_TEXT_RE = re.compile(
    r"^\s*(?:Art[íi]culo\s+)?(?:Primer[oa]|Segund[oa]|Tercer[oa]|Cuart[oa]|"
    r"Quint[oa]|Sext[oa]|S[ée]ptim[oa]|Octav[oa]|Noven[oa]|D[ée]cim[oa]|"
    r"[ÚU]nic[oa]|[ÚU]ltim[oa])\b[^\n]{0,30}?\.\s*-?\s*",
    re.IGNORECASE,
)
_DECREE_MARKERS_RE = re.compile(
    r"\bel\s+presente\s+Decreto\s+entrar[áa]\s+en\s+vigor\b|"
    r"\bDECRETO\s+por\s+el\s+que\b",
    re.IGNORECASE,
)
_ERRATA_MARKERS_RE = re.compile(r"\bDice\s*:.{0,400}?\bDebe\s+decir\s*:", re.S)

MATCH_THRESHOLD = 0.90


def parse_heading(line: str) -> Optional[Tuple[str, int]]:
    """``(article_id, end)`` if ``line`` opens with an article heading.

    ``end`` is the offset where the article's own text starts. A line such as
    «Artículo 27 de esta Ley» (a wrapped cross-reference) has no delimiter
    after the number and is not a heading.
    """
    head = _HEAD_RE.match(line)
    if not head:
        return None
    number, ordinal = head.group(1).replace(",", ""), head.group(2)
    pos = head.end()
    if ordinal == "o" and len(number) > 1 and line[head.end(1)].isspace():
        # «Artículo 228 o.-» (LGTOC) is the letter o, not an ordinal.
        ordinal, pos = None, head.end(1)
    parts = []
    letter = _LETTER_RE.match(line, pos)
    if letter:
        parts.append(letter.group(letter.lastindex))
        pos = letter.end()
    sub_number = _SUB_NUMBER_RE.match(line, pos)
    if sub_number:
        parts.append(sub_number.group(1))
        pos = sub_number.end()
    latin = _LATIN_RE.match(line, pos)
    if latin:
        parts.append(re.sub(r"-(?=\d)", " ", latin.group(1)))
        pos = latin.end()
    delim = _DELIM_RE.match(line, pos)
    if not delim or delim.end() == pos:
        # «Artículo 1» alone on its line (LGSMIME, Reglamento del Senado).
        if line[pos:].strip():
            return None
        delim_end = len(line)
    else:
        delim_end = delim.end()
    if parts:
        article_id = "-".join([number] + parts)
    else:
        article_id = number + ("o" if ordinal == "o" else "")
    return article_id, delim_end


def _is_structure_heading(line: str, previous: str) -> bool:
    """A TÍTULO/CAPÍTULO/Sección heading line, not a wrapped reference."""
    match = _STRUCTURE_LINE_RE.match(line)
    if not match:
        return False
    rest = line[match.end() :].strip()
    if not rest:
        return True
    if re.search(r"[a-záéíóúüñ,;]$", previous.rstrip()):
        return False
    return not _STRUCTURE_PROSE_RE.match(rest)


def split_official_articles(text: str) -> Dict[str, str]:
    """The substantive articles of an official consolidated text, in order.

    Stops at the first «TRANSITORIOS» heading. The first occurrence of an id
    wins (a later repeat is a quotation or a decree article). Structural
    headings (TÍTULO, CAPÍTULO, Sección…) are not article text, unless more than
    captions follows them before the next article (LIGIE's tariff).
    """
    articles: Dict[str, List[str]] = {}
    current: Optional[List[str]] = None
    owner: Optional[List[str]] = None
    under_headings: List[str] = []

    def close_headings():
        if owner is not None and sum(map(len, under_headings)) > CAPTIONS_MAX:
            owner.extend(under_headings)
        under_headings.clear()

    for raw_line in (text or "").split("\n"):
        line = raw_line.strip()
        if _TRANSITORIOS_LINE_RE.match(line) or _BODY_END_RE.match(line):
            break
        heading = parse_heading(line)
        if heading:
            close_headings()
            owner = None
            article_id, end = heading
            if article_id in articles:
                current = None
                continue
            current = [line[end:]]
            articles[article_id] = current
            continue
        if _is_structure_heading(line, current[-1] if current else ""):
            # A heading ends the article; its caption and notes are not text.
            owner = current if current is not None else owner
            current = None
            under_headings.append(line)
            continue
        if owner is not None and line:
            under_headings.append(line)
        if current is None or not line:
            continue
        current.append(line)
    close_headings()
    return {aid: "\n".join(lines).strip() for aid, lines in articles.items()}


def normalise(text: str) -> str:
    """Text reduced to what both sides must agree on.

    Drops reform notes («Párrafo reformado DOF 12-11-2021»), structural
    headings, a leading «Artículo N.-» heading, dotted leaders, and folds case,
    accents, punctuation spacing and whitespace (extractors split words with
    spurious spaces, so all whitespace is removed).
    """
    if not text:
        return ""
    lines = []
    for line in text.split("\n"):
        if _is_structure_heading(line.strip(), lines[-1] if lines else ""):
            continue
        lines.append(line)
    text = "\n".join(lines)
    heading = parse_heading(text.strip())
    if heading:
        text = text.strip()[heading[1] :]
    text = _REFORM_NOTE_RE.sub(" ", text)
    text = _BARE_REFORM_NOTE_RE.sub(" ", text)
    # Dates in dd-mm-yyyy form only appear in reform notes; a parser that
    # removed a note's first date only left the others behind.
    text = re.sub(r"\b\d{1,2}-\d{1,2}-\d{4}\b", " ", text)
    text = re.sub(r"[.…]{3,}", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^\w]", "", text)
    return text


_SHINGLE = 6
# Texts up to this size (normalised characters) get the exact ``difflib``
# ratio; longer ones (LISR articles run past 40 000) the linear shingle score.
_DIFFLIB_MAX = 4000


def _shingle_score(a: str, b: str) -> float:
    """Dice coefficient of the two texts' character 6-gram multisets."""
    if len(a) < _SHINGLE or len(b) < _SHINGLE:
        return 1.0 if a == b else 0.0
    grams_a = Counter(a[i : i + _SHINGLE] for i in range(len(a) - _SHINGLE + 1))
    grams_b = Counter(b[i : i + _SHINGLE] for i in range(len(b) - _SHINGLE + 1))
    common = sum((grams_a & grams_b).values())
    return 2.0 * common / (sum(grams_a.values()) + sum(grams_b.values()))


def similarity(served: str, official: str) -> float:
    """How alike the two normalised texts are (0–1).

    ``difflib``'s ratio for short texts; for long ones, where the quadratic
    matcher takes minutes, a character 6-gram Dice score, which is linear and
    scores the same kind of difference (a missing or replaced paragraph) the
    same way.
    """
    a, b = normalise(served), normalise(official)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    if max(len(a), len(b)) <= _DIFFLIB_MAX:
        return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    return _shingle_score(a, b)


def foreign_text_kind(text: str) -> Optional[str]:
    """``"transitorio"``, ``"decreto"`` or ``"fe_de_erratas"`` if ``text`` is
    not a substantive article's own text, else ``None``."""
    if not text:
        return None
    head = text.strip()[:600]
    if _ERRATA_MARKERS_RE.search(head) or _FE_DE_ERRATAS_RE.match(head):
        return "fe_de_erratas"
    if _TRANSITORIO_TEXT_RE.match(head):
        return "transitorio"
    if _DECREE_MARKERS_RE.search(head[:300]):
        return "decreto"
    return None


@dataclass
class ParityReport:
    """What a law's served articles get wrong against the official text."""

    law_id: str
    official_count: int = 0
    served_count: int = 0
    missing: List[str] = field(default_factory=list)
    extra: List[str] = field(default_factory=list)
    mismatched: List[Tuple[str, float]] = field(default_factory=list)
    foreign: List[Tuple[str, str]] = field(default_factory=list)
    matched: int = 0

    @property
    def ok(self) -> bool:
        return not (self.missing or self.mismatched or self.foreign)

    def as_dict(self) -> dict:
        return {
            "law_id": self.law_id,
            "ok": self.ok,
            "official_count": self.official_count,
            "served_count": self.served_count,
            "matched": self.matched,
            "missing": self.missing,
            "extra": self.extra,
            "mismatched": [
                {"article": aid, "ratio": round(r, 3)} for aid, r in self.mismatched
            ],
            "foreign": [{"article": aid, "kind": k} for aid, k in self.foreign],
        }


def compare(
    law_id: str,
    official: Mapping[str, str],
    served: Mapping[str, str],
    only: Optional[Iterable[str]] = None,
    threshold: float = MATCH_THRESHOLD,
) -> ParityReport:
    """Compare served substantive articles with the official ones.

    ``official`` and ``served`` map article id → text (served transitorios,
    ``T-…`` ids, must be left out by the caller). ``only`` restricts the
    comparison to those ids.
    """
    wanted = list(only) if only else list(official)
    report = ParityReport(
        law_id=law_id, official_count=len(official), served_count=len(served)
    )
    for aid in wanted:
        if aid not in official:
            continue
        if aid not in served:
            report.missing.append(aid)
            continue
        kind = foreign_text_kind(served[aid])
        if kind and not foreign_text_kind(official[aid]):
            report.foreign.append((aid, kind))
            continue
        ratio = similarity(served[aid], official[aid])
        if ratio < threshold:
            report.mismatched.append((aid, ratio))
        else:
            report.matched += 1
    if not only:
        report.extra = [aid for aid in served if aid not in official]
        for aid in report.extra:
            kind = foreign_text_kind(served[aid])
            if kind:
                report.foreign.append((aid, kind))
    return report
