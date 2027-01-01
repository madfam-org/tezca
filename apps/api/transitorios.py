"""Transitorio detection and collision-free article ids for the article index.

Transitorio provisions ("Primero.-", "Octavo.", "Décimo Segundo.-") are
numbered with ordinals that map onto the same integers as the substantive
articles of the law. The Elasticsearch ``_id`` of an article document is
``"{law}-{article}"``, so a transitorio that derives the id ``"8"`` silently
overwrites substantive Artículo 8 (last write wins). That is the LFPDPPP
collision of #218 / #222: ``lfpdppp-8`` served the "Octavo" transitorio instead
of the sensitive-data consent article.

Id scheme (public; the API exposes it as ``article_id``):

* substantive articles keep their number verbatim: ``"8"``, ``"27-A"``;
* transitorios of the law's own decree: ``"T-8"`` (``TRANSITORIO_ID_PREFIX``);
* transitorios of the N-th later decree block (reform decrees appended after
  the first TRANSITORIOS section, each restarting at "Primero"):
  ``"T-R2-1"``, ``"T-R3-4"``. Every transitorio id starts with ``"T-"``.

A state file can claim a number before the law does: with a recital
(«PRIMERO.- Que…»), a table row («CUARTO DE MÁQUINAS») or an article its
recitals quote from another law. ``split_from_the_law`` finds those copies;
the number stays with the article of the law.

This module is pure (lxml + re, no Django) so it can be unit-tested directly
and reused by any indexer.
"""

import re
from bisect import bisect_left

from apps.parsers.patterns.articles import ordinal_to_number
from apps.parsers.patterns.structure import TRANSITORIO_ORDINAL_PATTERN

NS = {"akn": "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"}

TRANSITORIO_ID_PREFIX = "T-"
REFORM_BLOCK_MARK = "R"

KIND_ARTICULO = "articulo"
KIND_TRANSITORIO = "transitorio"

# Spanish ordinal words used to number transitorio provisions. A bare <num>
# that is one of these — no "Artículo" prefix, no digits — signals a
# transitorio node whose derived id would otherwise collide with the
# substantive article of the same number.
_ORDINAL_WORD_RE = re.compile(
    r"^(?:"
    r"primer|segund|tercer|cuart|quint|sext|s[ée]ptim|octav|noven|"
    r"d[ée]cim|und[ée]cim|duod[ée]cim|vig[ée]sim|trig[ée]sim|"
    r"cuadrag[ée]sim|quincuag[ée]sim|sexag[ée]sim|septuag[ée]sim|"
    r"octog[ée]sim|nonag[ée]sim|[úu]ltim|[úu]nic"
    r")[oa]s?\b",
    re.IGNORECASE,
)

# An ordinal heading at the start of a provision's TEXT ("Octavo.- Los
# registros…", "Décimo Primero.- …", "Primero. El presente…"). Shared with the
# parser (apps.parsers.patterns.structure) so both layers agree on what a
# transitorio heading is. Requires the "." delimiter right after the ordinal
# phrase, so a wrapped line like "Décimo Tercero del presente Decreto" is NOT
# a heading.
_TEXT_HEADING_RE = re.compile(TRANSITORIO_ORDINAL_PATTERN, re.IGNORECASE)

_NODE_ID_TRANS_RE = re.compile(r"^(?:trans|transitori|disp[-_]?trans|dt[-_])")
_NODE_ID_BLOCK_RE = re.compile(r"[-_]r(\d+)[-_](\d+)$", re.IGNORECASE)
_TRANSITORIO_ARTICLE_ID_RE = re.compile(r"^T-")
# "3.13.7." / "2.7.7.1.1" — administrative-rule numbering (RMF, RGCE).
_DOTTED_RULE_NUMBER_RE = re.compile(r"^\d{1,2}(?:\.\d{1,3}){1,4}\.?$")

# «…en términos del artículo Primero Transitorio de este Decreto»: a sentence
# that CITES a transitorio. The February 2026 parser read one of these, wrapped
# at «Capítulo VI, del Título Cuarto…», as LSS's last chapter and hung all its
# articles there; taken for a transitorios section, it would file the whole law
# under T- ids.
_TRANSITORIO_CITED_RE = re.compile(
    r"art[ií]culos?\s+(?:[\w.°º]+,?\s+){1,4}transitori[oa]s?\s+del?\b", re.IGNORECASE
)

# Leading characters compared when deciding whether two transitorio texts are
# the same provision parsed twice (legacy XMLs carry some transitorios both as
# a proper trans-N node and as an ordinal-headed article node).
_SAME_PROVISION_PREFIX = 160


def transitorio_id(number, block=1):
    """Public article id for transitorio ``number`` of decree ``block``."""
    if block and int(block) > 1:
        return f"{TRANSITORIO_ID_PREFIX}{REFORM_BLOCK_MARK}{int(block)}-{number}"
    return f"{TRANSITORIO_ID_PREFIX}{number}"


def article_kind(source):
    """``"transitorio"`` or ``"articulo"`` for an article ES ``_source``.

    Prefers the indexed ``is_transitorio`` flag; documents indexed before the
    flag existed fall back to the id scheme (every transitorio id is ``T-…``).
    """
    flag = source.get("is_transitorio")
    if flag is None:
        flag = bool(_TRANSITORIO_ARTICLE_ID_RE.match(str(source.get("article") or "")))
    return KIND_TRANSITORIO if flag else KIND_ARTICULO


def node_id(node):
    """The node's stable id attribute (AKN-3.0 ``eId`` or generator ``id``)."""
    return node.get("eId") or node.get("id") or ""


def document_has_numeric_articles(article_nodes):
    """True if any <article> <num> carries a digit ("Artículo 8").

    Distinguishes real laws — where bare ordinals signal transitorios — from
    ordinal-only instruments (Reglas, Lineamientos) where ordinals ARE the
    substantive numbering scheme and must never be namespaced.
    """
    for node in article_nodes:
        num = node.find("akn:num", NS)
        if num is not None and num.text and re.search(r"\d", num.text):
            return True
    return False


def is_transitorio_node(node, num_text, has_numeric_articles=True):
    """Decide whether an <article> node is a transitorio provision.

    Layered, preferring AKN structure over string matching:
      0. a dotted rule number (``3.23.1.``, RMF/RGCE style) is never a
         transitorio — transitorios are numbered with ordinals. Without this,
         every rule of RMF Capítulo 3.23 "De las disposiciones transitorias de
         la Ley del ISR" matched step 2 through its chapter heading;
      1. the node id starts with a transitorio marker (the parser emits
         ``id="trans-N"`` / ``id="trans-rK-N"``);
      2. an ancestor container is headed/numbered "Transitorios" (a title that
         only cites «el artículo Primero Transitorio de…» does not count);
      3. fallback: the <num> is a bare Spanish ordinal word — only when the
         document also has digit-numbered articles (see
         ``document_has_numeric_articles``).
    """
    if num_text and _DOTTED_RULE_NUMBER_RE.match(num_text.strip()):
        return False

    if _NODE_ID_TRANS_RE.match(node_id(node).lower()):
        return True

    for tag in ("section", "hcontainer", "chapter", "title", "part", "book"):
        for anc in node.xpath(f"ancestor::akn:{tag}", namespaces=NS):
            anc_id = (anc.get("eId") or anc.get("id") or "").lower()
            if "transitori" in anc_id:
                return True
            for child_tag in ("heading", "num"):
                child = anc.find(f"akn:{child_tag}", NS)
                if (
                    child is not None
                    and child.text
                    and re.search(r"transitori", child.text, re.IGNORECASE)
                    and not _TRANSITORIO_CITED_RE.search(child.text)
                ):
                    return True

    if has_numeric_articles and num_text:
        stripped = num_text.strip()
        has_articulo = re.match(r"^(?:Art[ií]culo|ARTÍCULO)\b", stripped)
        has_digit = re.search(r"\d", stripped)
        if not has_articulo and not has_digit and _ORDINAL_WORD_RE.match(stripped):
            return True

    return False


def derive_article_id(node, has_numeric_articles=True):
    """Return ``(article_id, is_transitorio)`` for an <article> node.

    Substantive articles keep their number ("8", "27-A"). Transitorios are
    namespaced (``T-8``, ``T-R2-1``) so they can never share an ES ``_id``
    with a substantive article.
    """
    num = node.find("akn:num", NS)
    num_text = num.text.strip() if num is not None and num.text else ""
    nid = node_id(node)
    raw = num_text or nid

    base = re.sub(r"^(?:Art[ií]culo|ARTÍCULO)\s*", "", raw).rstrip(".").strip()

    if not is_transitorio_node(node, num_text, has_numeric_articles):
        return base, False

    block = 1
    number = ""
    block_match = _NODE_ID_BLOCK_RE.search(nid)
    if block_match:
        block, number = int(block_match.group(1)), block_match.group(2)
    else:
        trailing = re.search(r"(\d+)$", nid)
        if trailing:
            number = trailing.group(1)
        else:
            mapped = ordinal_to_number(base) if base else None
            number = str(mapped) if mapped is not None else base
    if not number:
        number = nid or "x"
    return transitorio_id(number, block), True


def suffixed_id_from_heading(text, derived_id):
    """The letter/Latin-suffixed id the article's own heading states, if any.

    XMLs built before the parser read «Artículo 1o.-A.-», «Artículo 113-E.» or
    «Artículo 18-H BIS.» serialised those articles as ``<num>Artículo 1o.</num>``
    / ``<num>Artículo 113</num>`` with the full heading still opening the text.
    Their derived id is the base number, so LIVA 1o.-A…1o.-C and LISR
    113-A…113-J overwrote each other (live, 2026-12-11: ``liva/1o`` served
    1o.-C, ``lisr/113`` served 113-J). When the text's heading names a
    suffixed article of the same base number, that is the article's id.
    Anything else returns ``derived_id`` unchanged.
    """
    from apps.parsers.source_parity import parse_heading

    if not text or not derived_id or "-" in derived_id:
        return derived_id
    heading = parse_heading(text.lstrip().split("\n", 1)[0])
    if not heading or "-" not in heading[0]:
        return derived_id
    base = heading[0].split("-", 1)[0]
    if derived_id.rstrip("oº°") != base:
        return derived_id
    return heading[0]


def split_ordinal_heading(text):
    """``(number, remainder)`` if ``text`` opens with an ordinal heading.

    ``"Décimo Primero.- Los municipios…"`` → ``(11, "Los municipios…")``.
    Returns ``None`` when the text has no resolvable ordinal heading.
    """
    if not text:
        return None
    match = _TEXT_HEADING_RE.match(text)
    if not match:
        return None
    phrase = match.group(1).strip()
    if re.match(r"^[úu]nic[oa]$", phrase, re.IGNORECASE):
        number = 1
    elif re.match(r"^[úu]ltim[oa]$", phrase, re.IGNORECASE):
        number = 999
    else:
        number = ordinal_to_number(phrase)
    if number is None:
        return None
    return number, text[match.end() :].strip()


def _normalise(text):
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _same_provision(first, second):
    a, b = _normalise(first), _normalise(second)
    if not a or not b:
        return False
    if a.startswith(b) or b.startswith(a):
        return True
    return a[:_SAME_PROVISION_PREFIX] == b[:_SAME_PROVISION_PREFIX]


# «Se reforma, en Decreto No. 308, publicado en el Periódico Oficial…»: Nuevo
# León prints these notes after the law, each under the number it reforms.
_REFORM_NOTE_RE = re.compile(
    r"^\W*(?:se\s+)?(?:reform|adicion|derog|modific)[a-z]*\b"
    r"(?:(?!\b(?:ley|art[íi]culo|c[óo]digo|reglamento)\b).){0,250}?"
    r"\bdecreto\s+(?:n[úu]m|no\b|\d).{0,40}?\bpublicad",
    re.IGNORECASE | re.DOTALL,
)

# "8", "1o", "27-A", "11-Bis 3": the number an id claims, and its suffix.
_NUMBERED_ID_RE = re.compile(r"^(\d+)[oº°]?(-.+)?$")


def _claimed_number(art):
    """``(number, suffix)`` for a substantive article id; ``None`` otherwise."""
    if art["is_transitorio"]:
        return None
    match = _NUMBERED_ID_RE.match(art["article_id"])
    if not match:
        return None
    return int(match.group(1)), (match.group(2) or "").lower()


def _opens_with_its_ordinal(art):
    """True if the text still opens with the ordinal word of its own number.

    The parser of the state files opened an article at any line starting with
    such a word, and left the word in the text. A heading «Artículo 4.-» is
    taken out of the text, so «CUARTO DE MÁQUINAS» under the number 4 was never
    headed «Artículo 4».
    """
    number, suffix = _claimed_number(art)
    match = _ORDINAL_WORD_RE.match(art["text"].lstrip())
    if suffix or not match:
        return False
    word = match.group(0).lower().rstrip("s")
    if word in ("único", "unico", "única", "unica"):
        return number == 1
    return ordinal_to_number(word) == number


def _reads_as_an_article(text):
    """False for a reform note and for an index line that is a page number."""
    return bool(re.search(r"[^\W\d_]", text)) and not _REFORM_NOTE_RE.match(text)


def _run_lengths(keys):
    """For each key, the length of the longest rising run that ends with it."""
    tails, lengths = [], []
    for key in keys:
        position = bisect_left(tails, key)
        tails[position : position + 1] = [key]
        lengths.append(position + 1)
    return lengths


def _numbering_body(claims):
    """``(positions, length)``: the claims on the longest run of rising numbers.

    When several runs are as long, every claim on one of them counts, so two
    copies that fit equally well are both in the body. An earlier start of such
    a run is skipped if fewer than half of its numbers follow there: it is an
    «Artículo 1» of another law, quoted before the law's own. A file that holds
    several whole laws (eight Yucatán towns in one record) keeps its first.
    """
    keys = [(number, 1 if suffix else 0) for number, suffix in claims]
    onwards = _run_lengths([(-n, -s) for n, s in reversed(keys)])[::-1]
    longest = max(onwards, default=0)

    def on_a_longest_run(start):
        return [
            i
            for i, before in enumerate(_run_lengths(keys[start:]), start)
            if before + onwards[i] - 1 == longest
        ]

    starts = [i for i, length in enumerate(onwards) if length == longest]
    start = starts[0] if starts else 0
    body = on_a_longest_run(start)
    for later in starts[1:]:
        if 2 * len({keys[i] for i in body if start <= i < later}) >= longest:
            break
        start = later
    return on_a_longest_run(start), longest


def split_from_the_law(articles):
    """``(displaced, worded)``: the nodes that are not articles of the law.

    The law's own articles are those that keep the numbering in order, leaving
    out the nodes that only open with an ordinal word, the index lines that
    only hold a page number and the notes that list reforms. Each number goes
    to the first of its copies that fits that order.

    ``displaced``: indices of what claims a number before the law does, and of
    everything numbered before its Artículo 1. ``worded``: indices of the other
    nodes that only open with an ordinal word; none of them is an article.

    Both are empty in a file that repeats no number, and in an instrument
    numbered in words («PRIMERO… DÉCIMO», with an article of another law quoted
    in between).
    """
    claims = [_claimed_number(art) for art in articles]
    numbered = [i for i, claim in enumerate(claims) if claim]
    if len({claims[i] for i in numbered}) == len(numbered):
        return set(), set()

    worded = {i for i in numbered if _opens_with_its_ordinal(articles[i])}
    headed = [
        i
        for i in numbered
        if i not in worded and _reads_as_an_article(articles[i]["text"])
    ]
    positions, length = _numbering_body([claims[i] for i in headed])
    body = [headed[position] for position in positions]
    in_words = max(_run_lengths([claims[i] for i in sorted(worded)]), default=0)
    opening = [claims[i] for i in body if not claims[i][1]][:2]
    if length <= in_words and opening != [(1, ""), (2, "")]:
        return set(), set()

    owners = {}
    for i in body + headed:
        owners.setdefault(claims[i], i)
    displaced = {i for i in numbered if i < owners.get(claims[i], -1)}
    displaced.update(i for i in worded if i < body[0])
    article_one = owners.get((1, ""))
    if article_one in body:
        displaced.update(i for i in numbered if i < article_one)
    return displaced, worded - displaced


def resolve_article_ids(articles, has_numeric_articles, warn=None):
    """Make article ids unique without ever letting one overwrite another.

    ``articles`` are dicts in document order carrying at least ``article_id``,
    ``is_transitorio`` and ``text``. Returns a new list. Rules, in order:

    1. The first node to claim a substantive id owns it, unless the law prints
       that article later (``split_from_the_law``): the earlier copy is then
       suffixed ``-dupN``. In a law with headed articles, a node that only
       opens with an ordinal word owns none. Substantive ids never change
       (``lfpdppp-8`` stays Artículo 8).
    2. Legacy XMLs (generated by the pre-#218 parser) serialise transitorios as
       ``<num>Artículo N</num>`` nodes whose TEXT opens with the ordinal
       heading ("Octavo.- …"). A non-transitorio node whose id is already
       owned by a substantive article (``8o`` owns ``8``: a law that prints
       «Artículo 8o.» has no second article 8) — or that appears after a
       transitorio has been seen — and whose text opens with an ordinal heading
       is a transitorio: it is renumbered from the heading (``Décimo Primero`` →
       ``T-11``) and the heading is stripped. A numbering restart ("Primero"
       after "Vigésimo") opens a new decree block (``T-R2-1``).
    3. A duplicate-id node with no heading that directly follows a transitorio
       is a wrapped-line fragment of it ("…Octavo y" / "Décimo Tercero del
       presente Decreto…"); its text is appended to that transitorio.
    4. A transitorio whose id is already taken by a transitorio with the same
       text is the same provision parsed twice; the first copy is kept.
    5. Anything still colliding is suffixed ``-dupN`` and reported through
       ``warn`` — visible, never a silent overwrite.
    """
    warn = warn or (lambda message: None)
    resolved = []
    by_id = {}
    substantive_ids = set()
    dup_counts = {}
    seen_transitorio = False
    content_block = 0
    content_last = None
    displaced, worded = (
        split_from_the_law(articles) if has_numeric_articles else (set(), set())
    )

    for position, original in enumerate(articles):
        art = dict(original)
        aid = art["article_id"]
        if position in displaced:
            dup_counts[aid] = dup_counts.get(aid, 0) + 1
            art["article_id"] = f"{aid}-dup{dup_counts[aid]}"
            warn(
                f"article '{aid}' is printed before the law's own article "
                f"{aid}; indexing as '{art['article_id']}'"
            )
            by_id[art["article_id"]] = art
            resolved.append(art)
            continue
        is_dup_substantive = not art["is_transitorio"] and (
            aid in substantive_ids or f"{aid}o" in substantive_ids or position in worded
        )

        if (
            has_numeric_articles
            and not art["is_transitorio"]
            and (is_dup_substantive or seen_transitorio)
        ):
            heading = split_ordinal_heading(art["text"])
            if heading:
                number, remainder = heading
                if content_last is None or number <= content_last:
                    content_block += 1
                content_last = number
                new_id = transitorio_id(number, content_block)
                warn(f"article '{aid}' is transitorio text; indexing as '{new_id}'")
                art.update(
                    article_id=new_id,
                    is_transitorio=True,
                    text=remainder or art["text"],
                )
                aid = new_id
                is_dup_substantive = False
            elif is_dup_substantive and resolved and resolved[-1]["is_transitorio"]:
                previous = resolved[-1]
                warn(
                    f"article '{aid}' is a fragment of transitorio "
                    f"'{previous['article_id']}'; merging its text"
                )
                # The split fell inside a sentence ("…Octavo y" / "Décimo
                # Tercero del presente Decreto…"): join it back with a space.
                # A paragraph break is only kept after a finished sentence.
                glue = "\n\n" if re.search(r"[.:;]\s*$", previous["text"]) else " "
                previous["text"] = f"{previous['text'].rstrip()}{glue}{art['text']}"
                continue

        if aid in by_id or is_dup_substantive:
            prior = by_id.get(aid)
            if (
                prior
                and art["is_transitorio"]
                and prior["is_transitorio"]
                and _same_provision(prior["text"], art["text"])
            ):
                continue
            dup_counts[aid] = dup_counts.get(aid, 0) + 1
            deduped = f"{aid}-dup{dup_counts[aid]}"
            warn(
                f"Duplicate article id '{aid}'; indexing later occurrence as "
                f"'{deduped}' to avoid overwrite"
            )
            art["article_id"] = aid = deduped

        if art["is_transitorio"]:
            seen_transitorio = True
        else:
            substantive_ids.add(aid)
        by_id[aid] = art
        resolved.append(art)

    return resolved
