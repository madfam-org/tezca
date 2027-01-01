"""Does a served article number show its own text, or a sibling's?

Articles 76, 76 BIS and 76 BIS 1 are siblings: three articles, one number. An
index that loses the suffix files all three under ``76`` and keeps whichever
was written last, so «76» answers with the text of 76 BIS 1 and the two
suffixed articles do not exist. Transitorios collide the same way («Séptimo»
filed as ``7``). Nothing in such an answer warns the reader.

``find_sibling_faults`` compares what a law serves with what it should serve
and names, for each wrong number, the article whose text it shows. Read-only
and pure: no Django, no Elasticsearch, no network. The expected side is either
the official text (``source_parity.split_official_articles``) or the stored
XML as today's indexer reads it; ``check_article_siblings`` feeds it both.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Tuple

from apps.parsers.diputados_pdf import strip_furniture, strip_trailing_decree_stubs
from apps.parsers.source_parity import foreign_text_kind, normalise

# At or above OWN_TEXT a served text is the article's own (a reform note or a
# cut last paragraph still passes). A sibling must reach SIBLING_TEXT, and beat
# the article's own score, to be named. Under UNKNOWN_TEXT the text is neither.
OWN_TEXT = 0.80
SIBLING_TEXT = 0.60
UNKNOWN_TEXT = 0.50

_GRAM = 8
# Siblings differ from their first words on; comparing the opening keeps a law
# of 3,000 articles linear and quick.
_OPENING = 2000
# Raw characters read for it: enough to survive notes and page furniture.
_RAW_OPENING = 4000
_MIN_CUT = 200

# «(Se deroga).» is ten letters: any note or page footer one side still carries
# outweighs it. In a text this short, repealed on both sides is the same text.
_REPEALED_RE = re.compile(r"(?:se)?derog(?:ado|ada|a(?!n))")
_REPEALED_MAX = 160

_BASE_RE = re.compile(r"\d+")
_ORDINAL_WORD_ID_RE = re.compile(r"^[^\W\d_]+(?:\s+[^\W\d_]+)?$")


def base_number(article_id: str) -> Optional[str]:
    """``"76"`` for ``76``, ``76-BIS 1`` and ``76o``; ``None`` for ``Primero``."""
    match = _BASE_RE.match(article_id or "")
    return match.group(0) if match else None


def is_suffixed(article_id: str) -> bool:
    """True for ``27-A``, ``76-BIS``; False for ``76``, ``1o``, ``T-3``."""
    return "-" in article_id and base_number(article_id) is not None


def _opening(text: str) -> str:
    text = strip_furniture(text[:_RAW_OPENING])
    return normalise(strip_trailing_decree_stubs(text))[:_OPENING]


def _alike(a: str, b: str) -> float:
    """How alike two normalised openings are (0–1), cut to the same length."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    if max(len(a), len(b)) <= _REPEALED_MAX and (
        _REPEALED_RE.match(a) and _REPEALED_RE.match(b)
    ):
        return 1.0
    cut = max(_MIN_CUT, min(len(a), len(b)))
    a, b = a[:cut], b[:cut]
    if len(a) < _GRAM or len(b) < _GRAM:
        return 0.0
    grams_a = Counter(a[i : i + _GRAM] for i in range(len(a) - _GRAM + 1))
    grams_b = Counter(b[i : i + _GRAM] for i in range(len(b) - _GRAM + 1))
    common = sum((grams_a & grams_b).values())
    return 2.0 * common / (sum(grams_a.values()) + sum(grams_b.values()))


@dataclass
class SiblingReport:
    """What one law's served articles get wrong about its numbers."""

    law_id: str
    expected_count: int = 0
    served_count: int = 0
    # Suffixed articles the law has, and those the index lacks.
    suffixed: List[str] = field(default_factory=list)
    missing_suffixed: List[str] = field(default_factory=list)
    missing_plain: List[str] = field(default_factory=list)
    # (served number, the article whose text it shows)
    sibling: List[Tuple[str, str]] = field(default_factory=list)
    # (served number, "transitorio" | "decreto" | "fe_de_erratas")
    foreign: List[Tuple[str, str]] = field(default_factory=list)
    # (served number, likeness to its own text): wrong, source not identified
    unknown: List[Tuple[str, float]] = field(default_factory=list)
    # Ids that are an ordinal word («PRIMERO»): written by an indexer older
    # than August 2026, so the law was never indexed again after the fix.
    word_ids: List[str] = field(default_factory=list)

    @property
    def no_suffix_served(self) -> bool:
        """The law has suffixed articles and the index has none of them."""
        return bool(self.suffixed) and len(self.missing_suffixed) == len(self.suffixed)

    @property
    def wrong_numbers(self) -> List[str]:
        """Numbers that answer with another provision's text."""
        return [aid for aid, _ in self.sibling] + [aid for aid, _ in self.foreign]

    @property
    def ok(self) -> bool:
        return not (
            self.missing_suffixed
            or self.missing_plain
            or self.sibling
            or self.foreign
            or self.unknown
        )

    def as_dict(self) -> dict:
        return {
            "law_id": self.law_id,
            "ok": self.ok,
            "expected_count": self.expected_count,
            "served_count": self.served_count,
            "suffixed_count": len(self.suffixed),
            "no_suffix_served": self.no_suffix_served,
            "missing_suffixed": self.missing_suffixed,
            "missing_plain": self.missing_plain,
            "sibling": [{"article": a, "shows": b} for a, b in self.sibling],
            "foreign": [{"article": a, "kind": k} for a, k in self.foreign],
            "unknown": [{"article": a, "ratio": round(r, 2)} for a, r in self.unknown],
            "word_ids": self.word_ids,
        }


def find_sibling_faults(
    law_id: str, expected: Mapping[str, str], served: Mapping[str, str]
) -> SiblingReport:
    """Compare served substantive articles with the expected ones.

    Both map article id → text, without transitorios (``T-…`` ids).
    """
    report = SiblingReport(
        law_id=law_id, expected_count=len(expected), served_count=len(served)
    )
    openings: Dict[str, str] = {aid: _opening(text) for aid, text in expected.items()}
    family: Dict[str, List[str]] = {}
    for aid in expected:
        family.setdefault(base_number(aid) or aid, []).append(aid)

    report.suffixed = [aid for aid in expected if is_suffixed(aid)]
    for aid in expected:
        if aid not in served:
            missing = (
                report.missing_suffixed if is_suffixed(aid) else report.missing_plain
            )
            missing.append(aid)

    numbered = any(base_number(aid) for aid in expected)
    for aid, text in served.items():
        base = base_number(aid)
        if base is None:
            # Ordinal words are the numbering itself in Reglas and Lineamientos.
            if numbered and _ORDINAL_WORD_ID_RE.match(aid) and aid not in expected:
                report.word_ids.append(aid)
            continue
        opening = _opening(text)
        own = _alike(opening, openings[aid]) if aid in openings else 0.0
        if own >= OWN_TEXT:
            continue
        siblings = [
            (_alike(opening, openings[other]), other)
            for other in family.get(base, [])
            if other != aid
        ]
        best = max(siblings, default=(0.0, ""))
        if best[0] >= SIBLING_TEXT and best[0] > own:
            report.sibling.append((aid, best[1]))
            continue
        kind = foreign_text_kind(text)
        if kind and not foreign_text_kind(expected.get(aid, "")):
            report.foreign.append((aid, kind))
        elif aid in openings and own < UNKNOWN_TEXT:
            report.unknown.append((aid, own))
    return report
