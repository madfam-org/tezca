"""
Pattern library for Mexican legal document structure.

Reusable regex patterns for parsing different structural elements.
"""

import re
from typing import List, Pattern

# Article patterns moved to articles.py


_ORDINAL_WORD = (
    r"(?:"
    r"PRIMER[OA]|SEGUND[OA]|TERCER[OA]|CUART[OA]|QUINT[OA]|SEXT[OA]|"
    r"S[ÉE]PTIM[OA]|OCTAV[OA]|NOVEN[OA]|"
    r"UND[ÉE]CIM[OA]|DUOD[ÉE]CIM[OA]|D[ÉE]CIM[OA]|"
    r"VIG[ÉE]SIM[OA]|TRIG[ÉE]SIM[OA]|CUADRAG[ÉE]SIM[OA]|QUINCUAG[ÉE]SIM[OA]|"
    r"SEXAG[ÉE]SIM[OA]|SEPTUAG[ÉE]SIM[OA]|OCTOG[ÉE]SIM[OA]|NONAG[ÉE]SIM[OA]|"
    # ÚLTIMO / ÚNICO have no cardinal position (see _transitorio_ordinal_number:
    # ÚLTIMO→999 sentinel, ÚNICO→1). The indexer's _ORDINAL_WORD_RE already
    # recognises "único" for the same reason, so emitting it here keeps the
    # parser and the indexer's transitorio vocabulary consistent.
    r"[ÚU]LTIM[OA]|[ÚU]NIC[OA]"
    r")"
)

_ONE_WORD_ORDINAL = (
    r"(?:D[ÉE]CIM|VIG[ÉE]SIM)(?:OCTAV|[OA](?:PRIMER|SEGUND|TERCER|CUART|QUINT|"
    r"SEXT|S[ÉE]PTIM|OCTAV|NOVEN))[OA]"
)

# The number of a heading in words, with or without accents: «TITULO SEPTIMO»,
# «CAPÍTULO ÚNICO», «LIBRO DÉCIMO PRIMERO», «TITULO DIECISEIS» (LFT). A heading
# missing here left its articles under the heading before it. These go before
# the Roman numerals, which read «VIGÉSIMO» as VI.
_HEADING_WORDS = (
    rf"({_ONE_WORD_ORDINAL}|{_ORDINAL_WORD}(?:\s+{_ORDINAL_WORD})?|ONCE|DOCE|TRECE|"
    r"CATORCE|QUINCE|DIECIS[ÉE]IS|DIECISIETE|DIECIOCHO|DIECINUEVE|VEINTE)"
)

# Structure patterns (Titles, Books, Chapters)
TITLE_PATTERNS = [
    rf"^T[ÍI]TULO\s+{_HEADING_WORDS}",
    r"^T[ÍI]TULO\s+([IVX]+)",  # TÍTULO I, II, III
    r"^Título\s+([IVX]+)",  # Title case
]

BOOK_PATTERNS = [
    rf"^LIBRO\s+{_HEADING_WORDS}",
    r"^LIBRO\s+([IVX]+)",  # LIBRO I, II, III
]

PART_PATTERNS = [
    rf"^PARTE\s+{_HEADING_WORDS}",
    r"^PARTE\s+([IVX]+)",
]

CHAPTER_PATTERNS = [
    rf"^CAP[ÍI]TULO\s+{_HEADING_WORDS}",
    r"^CAP[ÍI]TULO\s+([IVX]+)",  # CAPÍTULO I, II, III
    r"^Capítulo\s+([IVX]+)",  # Title case
]

SECTION_PATTERNS = [
    rf"^SECCI[ÓO]N\s+{_HEADING_WORDS}",
    r"^SECCI[ÓO]N\s+([IVX]+)",
]


def compile_structure_patterns() -> dict:
    """Compile all structure patterns."""
    return {
        "title": [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in TITLE_PATTERNS],
        "book": [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in BOOK_PATTERNS],
        "part": [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in PART_PATTERNS],
        "chapter": [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in CHAPTER_PATTERNS
        ],
        "section": [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in SECTION_PATTERNS
        ],
    }


# Between two articles a law prints headings, captions and reform notes. More
# characters than this are text of the article before them: LIGIE prints its
# tariff, 1.7 million characters, under «Sección I / Capítulo 1» in Artículo 1o.
CAPTIONS_MAX = 2000


# Transitory article patterns
# The heading with a mark after it, in capitals («TRANSITORIOS:»; «…el Segundo\n
# Transitorio.» is a reference), or with its letters spaced out. «Artículos
# Transitorios.» alone in its line is a heading too (Colima's Constitution).
TRANSITORIOS_HEADER_VARIANTS = [
    r"^\s*(?-i:(?:ART[ÍI]CULOS?\s+)?TRANSITORIOS?)\s*[:.]\s*$",
    r"^\s*(?-i:Art[íi]culos\s+Transitorios)\s*\.\s*$",
    r"^\s*T +R +A +N +S +I +T +O +R +I +O(?: +S)?\s*$",
]
TRANSITORIOS_HEADER = [
    r"^\s*ART[ÍI]CULOS?\s+TRANSITORIOS?\s*$",
    r"^\s*TRANSITORIOS?\s*$",
    r"^\s*DISPOSICIONES?\s+TRANSITORIAS?\s*$",
    *TRANSITORIOS_HEADER_VARIANTS,
]

ORDINAL_PATTERNS = {
    "PRIMER[OA]": 1,
    "SEGUND[OA]": 2,
    "TERCER[OA]": 3,
    "CUART[OA]": 4,
    "QUINT[OA]": 5,
    "SEXT[OA]": 6,
    "S[ÉE]PTIM[OA]": 7,
    "OCTAV[OA]": 8,
    "NOVEN[OA]": 9,
    "D[ÉE]CIM[OA]": 10,
    "UND[ÉE]CIM[OA]": 11,
    "DUOD[ÉE]CIM[OA]": 12,
    "[ÚU]LTIM[OA]": 999,  # Special case for last
}

# --- Compound-ordinal transitorio matching ---------------------------------
# ORDINAL_PATTERNS above only reaches the 12th ordinal, so a law's 13th and
# later transitorios (CCF has ~50, LFT ~33, LIVA ~27) were silently dropped by
# the parser. The token alternation below covers every Spanish ordinal WORD —
# units 1–9, the "-décimo/-undécimo/-duodécimo" forms, and the tens
# 10/20/…/90 — so the transitorio finder can match single ("PRIMERO.-") and
# two-word compound ("DÉCIMO TERCERO.-", "VIGÉSIMO QUINTO.-") ordinals alike.
# The numeric value of a matched phrase is resolved by
# apps.parsers.patterns.articles.ordinal_to_number (single source of truth),
# which combines a tens base with a unit (e.g. TRIGÉSIMO PRIMERO → 31).
# A transitorio ordinal at line start: one ordinal word, optionally followed by
# a second (the unit of a compound tens ordinal), then the "." / ".-" delimiter
# these headings use. Captured as group 1 so callers can resolve the number.
TRANSITORIO_ORDINAL_PATTERN = rf"^\s*({_ORDINAL_WORD}(?:\s+{_ORDINAL_WORD})?)\s*\.\-?"

# Other ways the decrees head their transitorios. Each section keeps to one, so
# the parser reads a section in the form of its first heading. They are apart
# from the pattern above because a reform decree heads its own articles the same
# way ("ARTÍCULO PRIMERO.- Se reforma …"): they only count inside a section. The
# capital is required: a wrapped reference ("… en el\nartículo segundo. …") is
# not a heading.
_ARTICLE_WORD = r"(?:ART[ÍI]CULO|Art[íi]culo)[ \t]+"
TRANSITORIO_OTHER_PATTERNS = [
    # "ARTÍCULO PRIMERO.-", "Artículo Segundo.", "ARTICULO DECIMOQUINTO.-"
    rf"^[ \t]*{_ARTICLE_WORD}"
    rf"(?i:({_ONE_WORD_ORDINAL}|{_ORDINAL_WORD}(?:[ \t]+{_ORDINAL_WORD})?))"
    rf"[ \t]*(?:\.-?|:)",
    # "Artículo 1o.-", "ARTICULO 2º.-", "3º-"
    rf"^[ \t]*(?:{_ARTICLE_WORD}(\d{{1,2}}[ \t]?[oº°]?)[ \t]*\.-?"
    rf"|(\d{{1,2}}[oº°])[ \t]*\.?-)",
    # "Primero: "
    rf"^[ \t]*(?i:({_ORDINAL_WORD}(?:[ \t]+{_ORDINAL_WORD})?))[ \t]*:",
]

# «Disposiciones Transitorias de la Ley Aduanera», «Disposición Transitoria»: a
# decree that reforms many laws gives each its own. They open a section only
# after the law's own TRANSITORIOS, and with an ordinal article in the next three
# lines: «…las\ndisposiciones transitorias de la Ley…» is a reference.
NAMED_TRANSITORIOS_HEADER = (
    r"^[ \t]*(?:Disposici(?:[óo]n|ones)[ \t]+[Tt]ransitorias?"
    r"|DISPOSICI(?:[ÓO]N|ONES)[ \t]+TRANSITORIAS?)\b[^\n]*\n(?:[^\n]*\n){0,2}?"
    rf"(?=[ \t]*(?:{_ARTICLE_WORD})?(?i:{_ONE_WORD_ORDINAL}|{_ORDINAL_WORD}"
    rf"(?:[ \t]+{_ORDINAL_WORD})?)[ \t]*[.:])"
)


def compile_transitorios_patterns() -> dict:
    """Compile transitory article patterns."""
    return {
        "header": [
            re.compile(p, re.IGNORECASE | re.MULTILINE) for p in TRANSITORIOS_HEADER
        ],
        "named_header": re.compile(NAMED_TRANSITORIOS_HEADER, re.MULTILINE),
        "ordinals": {
            k: re.compile(f"^({k})\\.-", re.IGNORECASE | re.MULTILINE)
            for k in ORDINAL_PATTERNS.keys()
        },
        # Single compiled pattern that matches any ordinal (incl. compounds
        # past the 12th) at the start of a transitorio provision.
        "ordinal_any": re.compile(
            TRANSITORIO_ORDINAL_PATTERN, re.IGNORECASE | re.MULTILINE
        ),
        "ordinal_other": [
            re.compile(p, re.MULTILINE) for p in TRANSITORIO_OTHER_PATTERNS
        ],
    }


# Roman numeral conversion
ROMAN_NUMERALS = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
    "XIII": 13,
    "XIV": 14,
    "XV": 15,
    "XVI": 16,
    "XVII": 17,
    "XVIII": 18,
    "XIX": 19,
    "XX": 20,
}


def roman_to_int(s: str) -> int:
    """Convert roman numeral to integer."""
    if not s:
        return 0
    s = s.upper()
    roman = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    result = 0
    for i in range(len(s)):
        if s[i] not in roman:
            return 0
        if i + 1 < len(s) and roman.get(s[i + 1], 0) > roman[s[i]]:
            result -= roman[s[i]]
        else:
            result += roman[s[i]]
    return result


# Fraction/subdivision patterns
FRACTION_PATTERNS = [
    r"^\s*([IVX]+)\.",  # Roman: I., II., III.
    r"^\s*([a-z])\)",  # Lowercase letter: a), b), c)
    r"^\s*(\d+)\)",  # Number: 1), 2), 3)
]


def compile_fraction_patterns() -> List[Pattern]:
    """Compile fraction patterns."""
    return [re.compile(p, re.MULTILINE) for p in FRACTION_PATTERNS]
