"""
Article patterns for Mexican laws.
Handles standard articles, lettered articles (27-A), ordinal articles, and other variations.
"""

import re
import unicodedata
from typing import List, Optional, Pattern, Tuple

# Latin ordinal suffixes of inserted articles ("82-Bis", "5 Ter", "82-Quáter").
# Case-insensitive so "BIS" in all-caps statutes also matches. The list is what
# the Chamber of Deputies prints, slips included: «Artículo 15 Sextus» (LFPED),
# «78 Novodecies» (Ley de Aviación Civil), «84 Sexíes» (Ley General de
# Víctimas), «135 Sexties» (LGDNNA). A suffix missing here is read as the plain
# number, and its article is then lost as a duplicate of it.
LATIN_SUFFIX_PATTERN = (
    r"(?i:Bis|Ter|Qu[áa]ter|Quinquies|Quintus|Sex[íi]es|Sexties|Sextus|"
    r"Septies|S[ée]ptimus|Octies|Octavus|Nonies|Nonus|Novenus|"
    r"(?:Un|Duo|Ter|Tre|Quater|Quin|Quinquies|Sex|Sexies|Sept|Septen|Septies|"
    r"Octo|Octies|Novo|Nonies)?Decies|Vicies)"
)

# The ordinal a single-digit article number is printed with ("1o.", "1º.",
# and "1/o." in the army's statutes).
ORDINAL_MARK = r"(?:/?o|º|°)"

# What may follow the Latin suffix: «Bis 1», «bis-35 A.», «bis1», and the Roman
# numeral of Nuevo León's Civil Code («21 BIS I.-», «410 Bis VII.-»), which needs
# its full stop. Without it «21 BIS I» was a second Artículo 21, and lost.
AFTER_LATIN = r"(?:(?:\s*|-)\d+(?:\s+[A-Z](?=\s*\.))?|\s+[IVX]+(?=\s*\.))?"

# The "Artículo N." heading that opens an article's first paragraph, including
# lettered ("113-E.", "1o.-A.-", "17 -B.-") and Latin-suffixed ("82-Bis.",
# "5o. Bis 1.-", "1o.-A BIS.-", "18-H QUÁTER.") numbers. Matches the heading
# only: it never reaches past the delimiter into the article's first sentence
# (the old ``\d+[\w\s]*\.`` pattern could swallow a whole sentence such as
# "Artículo 5 Bis Se deroga." and left "113-E." in place because "-" stopped
# it). After the ordinal's full stop («1o.-A») the letter only counts when a
# delimiter or a Latin suffix follows it, so «Artículo 19.-A los…» keeps "A".
# A letter after a space («69 C Bis.-», «228 b.-») needs its full stop or a
# Latin suffix, so «Artículo 5 A la…» keeps its "A". A number after the number
# or its letter («58-2.-», «195-K-1.») needs its full stop too. «Ñ» is a letter
# of its own («353-Ñ.-», LFT); «81- B.-» (LGOAAC) needs its «.-».
ARTICLE_HEADING_RE = re.compile(
    rf"^(?:Art[ií]culo|ART[ÍI]CULO)\s+\d+(?:\s*{ORDINAL_MARK}(?!\w))?"
    r"(?:\s*-[A-ZÑ](?!\w)|-\s+[A-ZÑ](?=\s*\.\s*[-–])"
    rf"|\s*\.\s*-[A-ZÑ](?=\s*[.\-–]|\s*-?\s*{LATIN_SUFFIX_PATTERN}(?!\w))"
    rf"|\s+[A-Za-zÑñ](?=\s*\.|\s+{LATIN_SUFFIX_PATTERN}(?!\w)))?"
    r"(?:-\d{1,2}(?=\s*\.|\s+(?i:bis|ter|qu[áa]ter)\b))?"
    r"\.?"
    r"(?:(?:\s*-\s*|\s+)"
    rf"{LATIN_SUFFIX_PATTERN}{AFTER_LATIN}(?!\w))?"
    r"\s*\.?\s*[-–]?\s*"
)

# A heading is never followed by the words that continue a cross-reference:
# «Artículo 192 de este Código.» at the start of a line is a wrapped
# reference. It opened a bogus Artículo 192 inside CFF 173, cutting 173 and
# dropping the real 192 as a duplicate. Other text right after the number
# («ARTÍCULO 5 Esta Ley», found in state laws) is still a heading.
# «Artículo 27 Constitucional en Materia Minera» opened a bogus Artículo 27 in
# the nuclear law (``207``), and «ARTÍCULO 225 DEL CÓDIGO PENAL FEDERAL», in a
# decree's title, one in the Ley Nacional de Ejecución Penal. «ARTÍCULO 123
# CONSTITUCIONAL» is a line of the title, and of each page's header, of LFTSE.
NOT_PROSE = (
    r"(?!\s*[,;]|\s+(?:de|del|DE|DEL|y|e|o|u|en|al|a|que|fracci[óo]n|fracciones|"
    r"p[áa]rrafos?|incisos?|apartados?|numeral|primer|segundo|tercer|"
    r"[úu]ltimo|antes|anterior|siguiente|(?i:constitucional(?:es)?))\b)"
)

# The number after the number: «ARTÍCULO 58-2.-» (LFPCA's summary trial),
# «Artículo 195-K-1.-» and «Artículo 195-Z-11 Bis.» (LFD). Read as 58 and 195-K
# they were lost as duplicates: 29 and 90 articles.
SUB_NUMBER = r"-(\d{1,2})(?!\d)"


def suffixed_element_id(article_number: str) -> str:
    """The XML id of a suffixed article, in ASCII; it also tells duplicates.

    ``27-A`` → ``art-27a``, ``5-Bis 1`` → ``art-5bis1``, ``82-Quáter`` →
    ``art-82quater``; ``58-2`` → ``art-58-2``, which is not Artículo 582.
    ``353-Ñ`` → ``art-353ntilde``, which is not Artículo 353-N.
    """
    article_number = unicodedata.normalize("NFC", article_number)
    ascii_number = (
        unicodedata.normalize("NFKD", re.sub("[Ññ]", "ntilde", article_number))
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    number = re.sub(r"[. ]|-(?!\d+$)", "", ascii_number)
    return f"art-{number}"


# «Artículo 1,000.-» (Ordenanza General de la Armada) is Artículo 1000. Read
# digit by digit it is «Artículo 1», and 400 articles share that number.
_THOUSANDS_HEADING_RE = re.compile(
    r"^(\s*(?:Art[íi]culo|ART[ÍI]CULO)\s+\d{1,2}),(\d{3})(?=\s*\.)"
)


# «ARTÍCULO. 446.-» (Nuevo León's Penal Code) and «Art. 309 BIS.-» (its Civil
# Code). Only before a number closed by «.-» or alone in its line: «Art. 27 de la Ley…» is a reference.
_HEADING_WORD_RE = re.compile(
    r"^(\s*)(?:ART[ÍI]CULO|Art[íi]culo|ART|Art)\.\s*(?=\d[^.\n]{0,12}(?:\.\s*[-–]|$))"
)


def plain_heading(line: str) -> str:
    """``line`` with an article heading's word and number in their usual form."""
    line = _HEADING_WORD_RE.sub(r"\1Artículo ", line)
    return _THOUSANDS_HEADING_RE.sub(r"\1\2", line)


def compile_article_patterns() -> List[Pattern]:
    """
    Compile list of regex patterns for article detection.

    Patterns ordered from most specific to least specific so that
    ``_try_patterns`` returns the best match first.

    Returns:
        List of compiled regex objects
    """
    latin = LATIN_SUFFIX_PATTERN
    o = ORDINAL_MARK
    # «Artículo 249 Bis 1.-» (LGSM), «Artículo 350 BIS-6.-» and «Artículo 77
    # bis 35 A.-» (Ley General de Salud): each is an article of its own, never
    # a repeat of the plain «Bis». The number must be taken whole, so «Artículo
    # 46 Bis 3 de la presente Ley» cannot fall back to a heading «46 Bis».
    numbered = rf"{latin}{AFTER_LATIN}(?!\w)(?!(?:\s+|-)\d)"
    # A letter suffix may carry a Latin one after it: «Artículo 1o.-A BIS.-»
    # (LIVA), «Artículo 18-H QUÁTER.» (LIVA), «Artículo 87-C Bis 1.-» (LGOAAC).
    lettered_tail = rf"(?:\s*-?\s*({numbered}))?"
    # A letter after a space: «5 A.» (LSS), «228 b.-» (LGTOC). «1 o.» is the
    # ordinal of a one-digit number, «228 o.-» the letter.
    spaced_letter = r"([A-Za-np-zÑñ]|(?<=\d\d\s)o)"
    patterns = []
    for word in (r"Art[íi]culo", r"ART[ÍI]CULO"):
        patterns += [
            # A number after the number or its letter: «58-2.-», «195-K-1.»,
            # «195-Z-11 Bis.». The full stop is required: «Artículo 58-2 de
            # esta Ley» is a wrapped reference.
            rf"^{word}\s+(\d+){o}?{SUB_NUMBER}(?=\s*\.)",
            rf"^{word}\s+(\d+)\s*{o}?\s*-([A-ZÑ]){SUB_NUMBER}"
            rf"(?:\s*-?\s*({latin})(?!\w))?(?=\s*\.)",
            # Latin suffix after a dash: Artículo 82-Bis, 82-Ter, 82-Quáter.
            # Must precede the lettered patterns, which would otherwise read
            # "82-Bis" as article "82-B" (LISR 82-Bis/Ter/Quáter → 82-B/T/Q).
            rf"^{word}\s+(\d+){o}?\.?\s*-\s*({numbered}){NOT_PROSE}",
            # Latin suffix after a space: Artículo 5 Bis, Artículo 5o. Bis 1
            rf"^{word}\s+(\d+{o}?\.?)\s+({numbered}){NOT_PROSE}",
            # Lettered after the ordinal's full stop: «Artículo 1o.-A.-»,
            # «Artículo 4o.-A.», «Artículo 1o. -B.-» (the Chamber's PDFs
            # sometimes print a space before the dash). ".-" is also the
            # delimiter of a plain heading, so the letter must be glued to
            # the dash and followed by a delimiter or a Latin suffix:
            # «Artículo 19.- A los…» is Artículo 19, not 19-A.
            rf"^{word}\s+(\d+)\s*{o}?\s*\.\s*-([A-ZÑ])"
            rf"(?:\s*-?\s*({latin})(?!\w))?(?=\s*[.\-–])",
            # Lettered with a bare dash: Artículo 27-A, Artículo 113-E,
            # «Artículo 17 -B.-». The letter must stand alone so "27-Bis"
            # never reads as "27-B".
            rf"^{word}\s+(\d+)\s*{o}?\s*-([A-ZÑ])(?!\w|-\d){lettered_tail}\.?{NOT_PROSE}",
            # A space after the dash: «Artículo 81- B.-» (LGOAAC). Only before
            # «.-», so «Artículo 5- A los…» keeps its "A".
            rf"^{word}\s+(\d+){o}?-\s+([A-ZÑ])(?=\s*\.\s*[-–])",
            # Lettered with a space: «Artículo 5 A.», «Artículo 286 N.» (LSS),
            # «Artículo 69 C Bis.-» (LFPA). The full stop is required:
            # «Artículo 5 A la…» is prose.
            rf"^{word}\s+(\d+){o}?\s+{spaced_letter}(?:\s+({numbered}))?(?=\s*\.)",
        ]
    # A suffix the patterns above refused belongs to a wrapped reference, and
    # the plain patterns must refuse it too. «Artículo 27-A de esta Ley» is not
    # «Artículo 27»; «Artículo 33 Bis de esta Ley;» opened a bogus Artículo 33
    # inside article 11 of the Ley General de Sociedades Cooperativas, and the
    # real 33 was dropped as its duplicate.
    not_suffixed = (
        rf"(?!{o}?-(?:\d|[A-ZÑ](?![^\W\d_])))(?!{o}?\s*\.?\s*-?\s*{latin}(?!\w))"
    )
    patterns += [
        # Standard: Artículo 5, Artículo 5., Artículo 1o.-, Artículo 5o
        rf"^Art[íi]culo\s+(\d+(?!\d){not_suffixed}[o]?\.?){NOT_PROSE}",
        # Uppercase: ARTICULO 5
        rf"^ART[ÍI]CULO\s+(\d+(?!\d){not_suffixed}[o]?\.?){NOT_PROSE}",
        # Abbreviated: Art. 5
        r"^Art\.\s+(\d+)",
    ]

    return [re.compile(p, re.MULTILINE) for p in patterns]


def compile_ordinal_article_patterns() -> List[Pattern]:
    """
    Compile ordinal article patterns for municipal regulations.

    Separated from main article patterns because ordinals (Primero, Segundo)
    collide with TRANSITORIOS entries in federal/state laws.
    """
    patterns = [
        r"^(PRIMER[OA]|Primer[oa])\.?\s*-?\s*",
        r"^(SEGUND[OA]|Segund[oa])\.?\s*-?\s*",
        r"^(TERCER[OA]|Tercer[oa])\.?\s*-?\s*",
        r"^(CUART[OA]|Cuart[oa])\.?\s*-?\s*",
        r"^(QUINT[OA]|Quint[oa])\.?\s*-?\s*",
        r"^(SEXT[OA]|Sext[oa])\.?\s*-?\s*",
        r"^(S[ÉE]PTIM[OA]|S[ée]ptim[oa])\.?\s*-?\s*",
        r"^(OCTAV[OA]|Octav[oa])\.?\s*-?\s*",
        r"^(NOVEN[OA]|Noven[oa])\.?\s*-?\s*",
        r"^(D[ÉE]CIM[OA]|D[ée]cim[oa])\.?\s*-?\s*",
        r"^(UND[ÉE]CIM[OA]|Und[ée]cim[oa])\.?\s*-?\s*",
        r"^(DUOD[ÉE]CIM[OA]|Duod[ée]cim[oa])\.?\s*-?\s*",
        r"^(DECIM[OA]\s+PRIMER[OA]|D[ée]cim[oa]\s+primer[oa])\.?\s*-?\s*",
        r"^(DECIM[OA]\s+SEGUND[OA]|D[ée]cim[oa]\s+segund[oa])\.?\s*-?\s*",
        r"^(DECIM[OA]\s+TERCER[OA]|D[ée]cim[oa]\s+tercer[oa])\.?\s*-?\s*",
        r"^(VIGESIM[OA]|Vig[ée]sim[oa])\.?\s*-?\s*",
    ]

    return [re.compile(p, re.MULTILINE) for p in patterns]


# Mapping from Spanish ordinals to numbers
ORDINAL_TO_NUMBER = {
    "PRIMERO": 1,
    "PRIMERA": 1,
    "Primero": 1,
    "Primera": 1,
    "primero": 1,
    "primera": 1,
    "SEGUNDO": 2,
    "SEGUNDA": 2,
    "Segundo": 2,
    "Segunda": 2,
    "segundo": 2,
    "segunda": 2,
    "TERCERO": 3,
    "TERCERA": 3,
    "Tercero": 3,
    "Tercera": 3,
    "tercero": 3,
    "tercera": 3,
    "CUARTO": 4,
    "CUARTA": 4,
    "Cuarto": 4,
    "Cuarta": 4,
    "cuarto": 4,
    "cuarta": 4,
    "QUINTO": 5,
    "QUINTA": 5,
    "Quinto": 5,
    "Quinta": 5,
    "quinto": 5,
    "quinta": 5,
    "SEXTO": 6,
    "SEXTA": 6,
    "Sexto": 6,
    "Sexta": 6,
    "sexto": 6,
    "sexta": 6,
    "SÉPTIMO": 7,
    "SÉPTIMA": 7,
    "Séptimo": 7,
    "Séptima": 7,
    "SEPTIMO": 7,
    "SEPTIMA": 7,
    "Septimo": 7,
    "Septima": 7,
    "séptimo": 7,
    "séptima": 7,
    "OCTAVO": 8,
    "OCTAVA": 8,
    "Octavo": 8,
    "Octava": 8,
    "octavo": 8,
    "octava": 8,
    "NOVENO": 9,
    "NOVENA": 9,
    "Noveno": 9,
    "Novena": 9,
    "noveno": 9,
    "novena": 9,
    "DÉCIMO": 10,
    "DÉCIMA": 10,
    "Décimo": 10,
    "Décima": 10,
    "DECIMO": 10,
    "DECIMA": 10,
    "Decimo": 10,
    "Decima": 10,
    "décimo": 10,
    "décima": 10,
    "UNDÉCIMO": 11,
    "UNDÉCIMA": 11,
    "Undécimo": 11,
    "Undécima": 11,
    "UNDECIMO": 11,
    "UNDECIMA": 11,
    "Undecimo": 11,
    "Undecima": 11,
    "DUODÉCIMO": 12,
    "DUODÉCIMA": 12,
    "Duodécimo": 12,
    "Duodécima": 12,
    "DUODECIMO": 12,
    "DUODECIMA": 12,
    "Duodecimo": 12,
    "Duodecima": 12,
    "VIGÉSIMO": 20,
    "VIGÉSIMA": 20,
    "Vigésimo": 20,
    "Vigésima": 20,
    "VIGESIMO": 20,
    "VIGESIMA": 20,
    "Vigesimo": 20,
    "Vigesima": 20,
    # Tens 30–90. Real codes carry long transitorio blocks (CCF ~50, LFT ~33,
    # LIVA ~27); without these the compound parser caps at 29 and every higher
    # transitorio is silently dropped. The compound handler in
    # ordinal_to_number() combines these with a unit (e.g. TRIGÉSIMO PRIMERO=31).
    "TRIGÉSIMO": 30,
    "TRIGÉSIMA": 30,
    "Trigésimo": 30,
    "Trigésima": 30,
    "TRIGESIMO": 30,
    "TRIGESIMA": 30,
    "Trigesimo": 30,
    "Trigesima": 30,
    "CUADRAGÉSIMO": 40,
    "CUADRAGÉSIMA": 40,
    "Cuadragésimo": 40,
    "Cuadragésima": 40,
    "CUADRAGESIMO": 40,
    "CUADRAGESIMA": 40,
    "Cuadragesimo": 40,
    "Cuadragesima": 40,
    "QUINCUAGÉSIMO": 50,
    "QUINCUAGÉSIMA": 50,
    "Quincuagésimo": 50,
    "Quincuagésima": 50,
    "QUINCUAGESIMO": 50,
    "QUINCUAGESIMA": 50,
    "Quincuagesimo": 50,
    "Quincuagesima": 50,
    "SEXAGÉSIMO": 60,
    "SEXAGÉSIMA": 60,
    "Sexagésimo": 60,
    "Sexagésima": 60,
    "SEXAGESIMO": 60,
    "SEXAGESIMA": 60,
    "Sexagesimo": 60,
    "Sexagesima": 60,
    "SEPTUAGÉSIMO": 70,
    "SEPTUAGÉSIMA": 70,
    "Septuagésimo": 70,
    "Septuagésima": 70,
    "SEPTUAGESIMO": 70,
    "SEPTUAGESIMA": 70,
    "Septuagesimo": 70,
    "Septuagesima": 70,
    "OCTOGÉSIMO": 80,
    "OCTOGÉSIMA": 80,
    "Octogésimo": 80,
    "Octogésima": 80,
    "OCTOGESIMO": 80,
    "OCTOGESIMA": 80,
    "Octogesimo": 80,
    "Octogesima": 80,
    "NONAGÉSIMO": 90,
    "NONAGÉSIMA": 90,
    "Nonagésimo": 90,
    "Nonagésima": 90,
    "NONAGESIMO": 90,
    "NONAGESIMA": 90,
    "Nonagesimo": 90,
    "Nonagesima": 90,
}


def ordinal_to_number(ordinal: str) -> Optional[int]:
    """
    Convert Spanish ordinal (e.g., 'Primero', 'SEGUNDO') to number.

    Args:
        ordinal: Spanish ordinal word

    Returns:
        Number if found, None otherwise
    """
    # Clean up the ordinal
    clean = ordinal.strip().rstrip(".-")

    # Direct lookup
    if clean in ORDINAL_TO_NUMBER:
        return ORDINAL_TO_NUMBER[clean]

    # Handle compound ordinals like "DÉCIMO PRIMERO"
    parts = clean.split()
    if len(parts) == 2:
        base = ORDINAL_TO_NUMBER.get(parts[0], 0)
        unit = ORDINAL_TO_NUMBER.get(parts[1], 0)
        if base and unit:
            return base + unit

    return None


# Derogation patterns
DEROGATION_PATTERNS = [
    r"Se\s+deroga",
    r"Queda\s+derogad[oa]",
    r"\(derogad[oa]\)",
    r"\(Se\s+deroga\)",
    r"^derogad[oa]\.?$",
    r"^se\s+abroga\.?$",
]


def is_derogated(text: str) -> bool:
    """
    Check if article content indicates it is derogated.
    """
    # Check for short content that matches derogation patterns
    if len(text.strip()) < 100:
        for pattern in DEROGATION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE | re.MULTILINE):
                return True

    return False
