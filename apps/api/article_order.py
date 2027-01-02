"""The order in which a law prints its articles, read from their public ids.

The article index stores no position, and Elasticsearch sorts ``article`` as a
keyword: 1, 10, 100, 11… and «30-QUATER» before «30-TER». ``article_sort_key``
gives the order of the law instead:

* the law's own articles by number, «7o» before «7-BIS»;
* after a number, in this order: further numbers («58-2»), Latin suffixes by
  their value (Bis, Ter, Quáter…), letters («1-A», «1-A-Bis», «1-B»);
* provisions numbered with a word («PRIMERO», «Segunda», «ÚNICO»), masculine first;
* transitory articles (``T-3``, then ``T-R2-1`` block by block);
* anything else, such as ``full_text``.

Measured on the 324 federal laws whose PDF was at hand (2027-01-01): 320 come out
as printed. The ids cannot settle the other four, where a law prints a letter
before a Latin suffix in one article and after it in another: CFF «29 Bis»,
«29-A» but «70-A», «70 Bis» (also LFD 257, LGOAAC 45 and LSAR 100).

This module imports neither Django nor Elasticsearch, so it can be unit-tested
directly; ``page_query`` is handed the client it uses.
"""

import re
import unicodedata

from apps.parsers.patterns.articles import ordinal_to_number

# Elasticsearch returns at most this many documents for one search.
MAX_ARTICLES_PER_LAW = 10000

_OWN, _WORD, _TRANSITORY, _OTHER = range(4)
_NUMBER, _LATIN, _LETTER, _TEXT = range(4)

_LATIN_SUFFIXES = {
    "bis": 2,
    "ter": 3,
    "quater": 4,
    "quintus": 5,
    "quinquies": 5,
    "sextus": 6,
    "sexies": 6,
    "sexties": 6,
    "septimus": 7,
    "septies": 7,
    "octavus": 8,
    "octies": 8,
    "novenus": 9,
    "nonies": 9,
    "novies": 9,
    "decies": 10,
    "undecies": 11,
    "duodecies": 12,
    "terdecies": 13,
    "quaterdecies": 14,
    "quindecies": 15,
    "quinquiesdecies": 15,
    "sexdecies": 16,
    "sexiesdecies": 16,
    "septdecies": 17,
    "septendecies": 17,
    "septiesdecies": 17,
    "octodecies": 18,
    "octiesdecies": 18,
    "novodecies": 19,
    "noniesdecies": 19,
    "vicies": 20,
}

# «1o», «12», «2.7.1.1», and whatever follows the number.
_OWN_RE = re.compile(r"^(\d+(?:\.\d+)*)[oº°ª]?(?![^\W\d_])(.*)$", re.DOTALL)
_TRANSITORY_RE = re.compile(r"^t-(?:r(\d+)-)?(\d+)(.*)$", re.DOTALL)
# The indexer's mark on a second article with a number already taken.
_DUPLICATE_RE = re.compile(r"-dup(\d+)$")
_TOKEN_RE = re.compile(r"\d+|[^\W\d_]+")


def natural_sort_key(text):
    """Order numbers numerically within a text: 'Art. 2' < 'Art. 10'."""
    parts = re.split(r"(\d+)", text or "")
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def _plain(text):
    """Lower case without accents; «ñ» stays a letter of its own."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("ñ", "\0"))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace(
        "\0", "ñ"
    )


def _suffix(text):
    """«-Bis 1» → ((latin, 2), (number, 1)), comparable token by token."""
    key = []
    for token in _TOKEN_RE.findall(text):
        if token.isdigit():
            key.append((_NUMBER, int(token), ""))
        elif token in _LATIN_SUFFIXES:
            key.append((_LATIN, _LATIN_SUFFIXES[token], ""))
        elif len(token) == 1:
            # «ñ» goes between «n» and «o».
            key.append((_LETTER, 0, "n~" if token == "ñ" else token))
        else:
            key.append((_TEXT, 0, token))
    return tuple(key)


def article_sort_key(article_id):
    """A key that sorts public article ids in the order of the law."""
    original = str(article_id or "")
    text = _plain(original).strip()
    duplicate = 0
    if match := _DUPLICATE_RE.search(text):
        duplicate, text = int(match.group(1)), text[: match.start()]

    if match := _OWN_RE.match(text):
        number = tuple(int(part) for part in match.group(1).split("."))
        return (_OWN, number, _suffix(match.group(2)), duplicate, original)
    if match := _TRANSITORY_RE.match(text):
        number = (int(match.group(1) or 1), int(match.group(2)))
        return (_TRANSITORY, number, _suffix(match.group(3)), duplicate, original)
    if text in ("unico", "unica"):
        return (_WORD, (text.endswith("a"), 1), (), duplicate, original)
    if ordinal := ordinal_to_number(text.upper()):
        return (_WORD, (text.endswith("a"), ordinal), (), duplicate, original)
    return (_OTHER, tuple(natural_sort_key(text)), (), duplicate, original)


def page_query(es, index, query, offset, page_size):
    """Narrow ``query``, which finds the articles of one law, to one page of it.

    The index sorts ids as text (1, 10, 100, 11…), so a page cut there holds the
    wrong articles. This puts all the ids in order first, then asks for the ones
    of the page.

    Returns the narrowed query and all the ids in order: with them a reader can
    tell which page holds an article without asking for every page.
    """
    res = es.search(
        index=index, query=query, source=["article"], size=MAX_ARTICLES_PER_LAW
    )
    ids = {hit["_source"].get("article") for hit in res["hits"]["hits"]}
    ordered = sorted(ids, key=article_sort_key)
    page = ordered[offset : offset + page_size]
    narrowed = {"bool": {"must": [query], "filter": [{"terms": {"article": page}}]}}
    return narrowed, ordered
