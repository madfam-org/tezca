"""
Akoma Ntoso XML Generator V2 - Enhanced Parser

Improvements over v1:
- Multi-pattern matching for better coverage
- TRANSITORIOS parsing
- Reform metadata extraction
- Confidence scoring
- Better error reporting
"""

import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Tuple

from lxml import etree

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.parsers.diputados_pdf import (
    decree_end,
    strip_trailing_decree_stubs,
    trim_decree_tail,
)

# Import pattern library
from apps.parsers.patterns import (
    compile_article_patterns,
    compile_structure_patterns,
    compile_transitorios_patterns,
    extract_reforms,
    is_derogated,
    roman_to_int,
)

# Import ordinal mapping helper
from apps.parsers.patterns.articles import join_thousands, ordinal_to_number
from apps.parsers.patterns.structure import CAPTIONS_MAX, TRANSITORIOS_HEADER_VARIANTS


@dataclass
class ParseResult:
    """Result of parsing operation with metadata."""

    elements: List[Dict] = field(default_factory=list)
    confidence: float = 0.0
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def add_warning(self, message: str):
        """Add a warning message."""
        self.warnings.append(message)


class AkomaNtosoGeneratorV2:
    """
    Enhanced Akoma Ntoso XML generator with improved accuracy.

    Key improvements:
    - Multi-pattern matching for articles
    - LIBRO/TÍTULO/PARTE detection
    - TRANSITORIOS parsing
    - Reform metadata extraction
    - Confidence scoring
    """

    # Akoma Ntoso namespaces
    NS = {"akn": "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"}

    def __init__(self):
        self.nsmap = {None: self.NS["akn"]}

        # Compile patterns
        self.article_patterns = compile_article_patterns()
        self.structure_patterns = compile_structure_patterns()
        self.transitorios_patterns = compile_transitorios_patterns()
        # Warnings from the last _find_articles run (read by parse_structure_v2).
        self._last_warnings: List[str] = []

    def create_frbr_metadata(
        self, law_type: str, date_str: str, slug: str, title: str
    ) -> Dict[str, Any]:
        """Create FRBR metadata for the law."""
        return {
            "work_uri": f"/mx/fed/{law_type}/{date_str}/{slug}/main",
            "expression_uri": f"/mx/fed/{law_type}/{date_str}/{slug}/spa@/main",
            "manifestation_uri": f"/mx/fed/{law_type}/{date_str}/{slug}/spa@/main.xml",
            "date": date_str,
            "title": title,
            "country": "mx",
            "language": "spa",
        }

    def _try_patterns(
        self, text: str, patterns: List, line_num: int = 0
    ) -> Tuple[bool, Any]:
        """
        Try multiple patterns on text.

        Returns:
            (matched, match_object)
        """
        for pattern in patterns:
            match = pattern.match(text)
            if match:
                return True, match
        return False, None

    def _find_structure_elements(
        self, lines: List[str], element_type: str
    ) -> List[Dict]:
        """
        Find structural elements (titles, books, chapters, etc).

        Args:
            lines: Text lines
            element_type: 'title', 'book', 'chapter', etc.

        Returns:
            List of element dicts
        """
        elements = []
        patterns = self.structure_patterns.get(element_type, [])

        for i, line in enumerate(lines):
            line = line.strip()
            previous = lines[i - 1] if i else ""
            match = self._structure_match(line, element_type, previous)

            if match:
                number = match.group(1)

                # Get description (often on next line)
                description = ""
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    # Check if next line is content, not another structure element
                    is_structure = any(
                        self._structure_match(next_line, k, line)
                        for k in self.structure_patterns.keys()
                    )
                    if next_line and not is_structure:
                        description = next_line

                elements.append(
                    {
                        "type": element_type,
                        "id": f"{element_type}-{len(elements) + 1}",
                        "number": number,
                        "description": description,
                        "line_number": i,
                        "full_text": f"{line} {description}".strip(),
                    }
                )

        return elements

    # Regex for detecting TRANSITORIOS headers (compiled once at class level)
    _TRANSITORIOS_RE = re.compile(
        "|".join(
            [
                r"^\s*(ART[ÍI]CULOS?\s+)?TRANSITORIOS?\s*$",
                *TRANSITORIOS_HEADER_VARIANTS,
            ]
        ),
        re.IGNORECASE,
    )
    # Headings, printed in capitals, of the publishing decree's own provisions
    # that a consolidated law keeps after its last article. Case-sensitive: a
    # sentence about «disposiciones transitorias» is not a heading.
    _BODY_END_RE = re.compile(
        r"^\s*DISPOSICIONES\s+(?:DE\s+VIGENCIA\s+TEMPORAL|TRANSITORIAS)\s+DE\s+(?:LA|EL)\b"
    )
    # What may follow a structure heading's number on its own line. A wrapped
    # cross-reference («Título V de esta Ley», «Capítulo II, Sección IV de la
    # Ley…», «Título IV Capítulo II del Código…») is prose, not a heading.
    _STRUCTURE_PROSE_RE = re.compile(
        r"^(?:[,;a-záéíóúüñ]|"
        r"(?i:LIBROS?|T[ÍI]TULOS?|CAP[ÍI]TULOS?|SECCI(?:[ÓO]N|ONES)|PARTES?)\b)"
    )
    # A line that ends mid-sentence: the next line continues it.
    _MID_SENTENCE_RE = re.compile(r"[a-záéíóúüñ,;]$")

    def _structure_match(self, line: str, kind: str, previous: str = ""):
        """The structure-heading match for ``line``, or ``None`` if it is prose.

        The structure patterns are case-insensitive and anchored only at the
        start, so a wrapped line such as «Título V de esta Ley o de los pagos…»
        used to open a TÍTULO and cut the article it belonged to (LISR art. 76
        ended at «…de acuerdo con lo previsto por el»). ``previous`` is the
        line before: a heading with more text after its number («Capítulo II
        Secciones I o II del mismo, …», LISR art. 149) that follows a line
        ending mid-sentence is that sentence's continuation.
        """
        matched, match = self._try_patterns(line, self.structure_patterns.get(kind, []))
        if not matched:
            return None
        rest = line[match.end() :].strip()
        if not rest:
            return match
        if self._MID_SENTENCE_RE.search(previous.rstrip()):
            return None
        first_word = rest.split()[0]
        # «Capítulo II bis» is a heading even with a lower-case suffix.
        if self._STRUCTURE_PROSE_RE.match(rest) and not re.fullmatch(
            r"(?i:bis|ter|qu[áa]ter)\.?", first_word
        ):
            return None
        return match

    def _next_article(self, lines: List[str], start: int) -> int:
        """The line after ``start`` where the next article, or the body's end, is."""
        for i in range(start, len(lines)):
            line = lines[i].strip()
            if (
                self._TRANSITORIOS_RE.match(line)
                or self._BODY_END_RE.match(line)
                or self._try_patterns(line, self.article_patterns)[0]
            ):
                return i
        return len(lines)

    def _text_under_headings(self, lines: List[str], start: int) -> List[str]:
        """What follows the heading at ``start``, if it is the article's own text.

        Empty for the headings, captions and notes that separate two articles.
        """
        block = [
            line.strip() for line in lines[start : self._next_article(lines, start)]
        ]
        block = [line for line in block if line]
        return block if sum(map(len, block)) > CAPTIONS_MAX else []

    def _find_articles(self, lines: List[str]) -> List[Dict]:
        """
        Find articles with enhanced pattern matching.

        Stops scanning at the first TRANSITORIOS header so that reform
        decrees appended after the main body are not double-counted.

        Returns:
            List of article dicts
        """
        articles = []
        seen_ids: set = set()
        self._last_warnings = []
        lines = [join_thousands(line) for line in lines]
        i = 0

        while i < len(lines):
            line = lines[i].strip()

            # Stop at TRANSITORIOS boundary — those are parsed separately
            if self._TRANSITORIOS_RE.match(line):
                break
            # Stop where the publishing decree's own articles begin (LISR:
            # «DISPOSICIONES DE VIGENCIA TEMPORAL…», then «ARTÍCULO OCTAVO.»).
            # They were filed as the text of the law's last article (215).
            if self._BODY_END_RE.match(line):
                self._last_warnings.append(
                    f"Body ends at decree heading {line[:60]!r}; the decree "
                    "articles after it are not indexed as articles"
                )
                break

            # Try all article patterns
            matched, match = self._try_patterns(line, self.article_patterns)

            if matched:
                raw_num = match.group(1)

                # Build article number and ID based on which pattern matched
                suffixes = [
                    # «Bis-1» and «Bis 1» are the same suffix: "45-Bis 1".
                    re.sub(r"-(?=\d)", " ", g.strip().rstrip("."))
                    for g in match.groups()[1:]
                    if g and g.strip()
                ]
                if suffixes:
                    # Bis or lettered article (groups: base_num, suffix[, latin]).
                    # The printed ordinal is dropped: «1o.-A» → "1-A",
                    # «1o.-A BIS» → "1-A-BIS", «18-H QUÁTER» → "18-H-QUÁTER".
                    base = raw_num.rstrip("./oº° ")
                    art_num = "-".join([base] + suffixes)
                    # Normalise for dedup: "27-A" → "art-27a", "5-Bis 1" →
                    # "art-5bis1", "82-Quáter" → "art-82quater" (ASCII ids).
                    norm = (
                        unicodedata.normalize("NFKD", art_num)
                        .encode("ascii", "ignore")
                        .decode("ascii")
                        .lower()
                        .replace(".", "")
                        .replace(" ", "")
                        .replace("-", "")
                    )
                    if suffixes[-1].isdigit():
                        # «58-2» is not Artículo 582.
                        norm = f"{norm[: -len(suffixes[-1])]}-{suffixes[-1]}"
                    art_id = f"art-{norm}"
                else:
                    # Standard numeric article
                    art_num = raw_num
                    clean_num = raw_num.rstrip(".o")
                    art_id = f"art-{clean_num}"

                # Deduplicate — keep first occurrence only
                if art_id in seen_ids:
                    i += 1
                    continue
                seen_ids.add(art_id)

                # Collect content until next article/structure/transitorios
                content_lines = [line]
                j = i + 1
                while j < len(lines):
                    next_line = lines[j].strip()

                    # Stop at TRANSITORIOS
                    if self._TRANSITORIOS_RE.match(next_line):
                        break
                    # Stop at next article or major structure
                    if self._try_patterns(next_line, self.article_patterns)[0]:
                        break
                    # A structure heading ends the article; so does a section
                    # or part heading, whose caption used to be appended to
                    # the article before it (LISR 113 carried «Sección III De
                    # los ingresos por la enajenación…»).
                    if any(
                        self._structure_match(next_line, k, content_lines[-1])
                        for k in ["book", "title", "chapter", "part", "section"]
                    ):
                        under_headings = self._text_under_headings(lines, j)
                        content_lines += under_headings
                        if under_headings:
                            j = self._next_article(lines, j)
                        break
                    if self._BODY_END_RE.match(next_line):
                        break

                    if next_line:
                        content_lines.append(next_line)
                    j += 1

                # The last body article of a law published inside a
                # multi-article decree is followed by the ellipsis stubs of
                # the decree's other articles ("Artículo Cuarto.- ……..").
                full_content = strip_trailing_decree_stubs("\n".join(content_lines))

                # Extract reform metadata
                cleaned_content, reforms = extract_reforms(full_content)

                # Check if derogated
                derogated = is_derogated(cleaned_content)

                articles.append(
                    {
                        "type": "article",
                        "id": art_id,
                        "number": art_num,
                        "content": cleaned_content,
                        "reforms": reforms,
                        "derogated": derogated,
                        "line_number": i,
                        "confidence": self._article_confidence(cleaned_content),
                    }
                )

                i = j - 1

            i += 1

        return articles

    def _find_transitorios(self, text: str) -> List[Dict]:
        """
        Parse TRANSITORIOS section.

        Returns:
            List of transitory article dicts
        """
        # Every TRANSITORIOS header, from ALL header patterns, in text order.
        # The earliest one opens the section (taking the first pattern that
        # matched anywhere skipped an earlier "TRANSITORIOS" whenever a later
        # "ARTÍCULOS TRANSITORIOS" existed); each later one closes the previous
        # segment so a decree preamble never bleeds into a transitorio.
        headers = sorted(
            {
                (m.start(), m.end())
                for pattern in self.transitorios_patterns["header"]
                for m in pattern.finditer(text)
            }
        )
        # Drop spans overlapping an earlier one (``^\s*`` can reach back over
        # blank lines, so two patterns may report the same header).
        merged = []
        for start, end in headers:
            if merged and start < merged[-1][1]:
                continue
            merged.append((start, end))
        headers = merged
        if not headers:
            return []

        # Match EVERY ordinal heading in each segment — single ("PRIMERO.-")
        # and two-word compound ("DÉCIMO TERCERO.-") alike, so the count is
        # unbounded (CCF ~50, LFT ~33, LIVA ~27 transitorios).
        ordinal_re = self.transitorios_patterns["ordinal_any"]
        transitorios = []
        block = 0
        for seg_idx, (_, seg_start) in enumerate(headers):
            seg_end = (
                headers[seg_idx + 1][0] if seg_idx + 1 < len(headers) else len(text)
            )
            if seg_end <= seg_start:
                continue
            block, found = self._parse_transitorio_segment(
                text[seg_start:seg_end], ordinal_re, block
            )
            transitorios.extend(found)

        transitorios.sort(key=lambda x: (x["block"], x["number"]))
        return transitorios

    def _parse_transitorio_segment(self, segment, ordinal_re, block):
        """Parse one TRANSITORIOS segment; return ``(last_block, items)``.

        A consolidated law carries one transitorios block per decree: the
        law's own decree, then one per reform decree, each restarting at
        "Primero". Block 1 keeps ``id="trans-N"``; block K > 1 gets
        ``id="trans-rK-N"`` (indexed as ``T-RK-N``). Previously every
        repeated number was dropped as a "stray heading", silently losing
        every reform decree's transitorios (LFPDPPP: the DOF 14-11-2025
        reform). A new block opens at each TRANSITORIOS header and when the
        numbering restarts at 1 without one.
        """
        markers, end = self._transitorio_markers(segment, ordinal_re)
        if not markers:
            return self._unnumbered_transitorio(segment, block)
        items = []
        seen_numbers = set()
        opened = False
        for idx, (match, number) in enumerate(markers):
            ordinal_phrase = match.group(match.lastindex).strip()
            if not opened or (number == 1 and seen_numbers):
                block += 1
                seen_numbers = set()
                opened = True
            content_end = (
                markers[idx + 1][0].start() if idx + 1 < len(markers) else len(segment)
            )
            if match.start() < end:
                content_end = min(content_end, end)
            # The last transitorio of a decree runs into the signatures, the
            # promulgation and — in consolidated laws — the next reform
            # decree's preamble. None of that is the transitorio's text.
            content = trim_decree_tail(segment[match.end() : content_end].strip())
            # Within one block a repeated number is a stray heading; keep the
            # first occurrence so ids stay stable.
            if number in seen_numbers:
                continue
            seen_numbers.add(number)
            items.append(
                {
                    "type": "transitorio",
                    "id": (
                        f"trans-{number}" if block == 1 else f"trans-r{block}-{number}"
                    ),
                    "number": number,
                    "block": block,
                    "ordinal": ordinal_phrase,
                    "content": content,
                    "confidence": 0.95,  # High confidence for transitorios
                }
            )
        return block, items

    @staticmethod
    def _unnumbered_transitorio(segment, block):
        """A section whose only provision has no heading; ``(block, items)``.

        LRCDN: «ARTICULO TRANSITORIO: / La presente ley entrará en vigor …»,
        then the signatures. Without the decree's closing to end it, the text
        under the heading may be anything (a table of contents), so it is left.
        """
        end = decree_end(segment)
        content = segment[:end].strip()
        if end == len(segment) or not content[:1].isupper():
            return block, []
        block += 1
        return block, [
            {
                "type": "transitorio",
                "id": "trans-1" if block == 1 else f"trans-r{block}-1",
                "number": 1,
                "block": block,
                "ordinal": "ÚNICO",
                "content": content,
                "confidence": 0.95,
            }
        ]

    def _transitorio_markers(self, segment, ordinal_re):
        """The headings of one TRANSITORIOS segment; return ``(markers, end)``.

        ``markers`` are ``(match, number)`` pairs. A section headed «ARTÍCULO
        PRIMERO.-» matched nothing and all of its provisions were lost (LBOGM:
        the eight of the law's own decree). When the first heading is not a
        plain «PRIMERO.-», the section is read in the form of that heading, in
        increasing order, up to ``end``, where its decree ends. A plain ordinal
        counts there only as the next number, and only if no heading of the
        section's form has that number, so an enumeration inside a provision
        stays in the provision. Any other section is read as before, and ``end``
        is 0.
        """
        plain = self._numbered(ordinal_re.finditer(segment))
        end = decree_end(segment)
        forms = [
            self._numbered(pattern.finditer(segment, 0, end))
            for pattern in self.transitorios_patterns["ordinal_other"]
        ]
        own = min(filter(None, forms), key=lambda f: f[0][0].start(), default=None)
        if own is None or (plain and plain[0][0].start() < own[0][0].start()):
            return plain, 0

        own_numbers = {number for _, number in own}
        markers, last = [], 0
        for match, number in sorted(own + plain, key=lambda m: m[0].start()):
            if match.start() >= end:
                break
            is_own = (match, number) in own
            if is_own and number == 1 and last:
                # Numbering starts again with no heading: the next decree.
                end = match.start()
                break
            is_next = number == last + 1 and number not in own_numbers
            if is_next or (is_own and number > last):
                markers.append((match, number))
                last = number

        # Past the decree only a new «PRIMERO.-» opens provisions. Anything
        # else there (LOPDC: the points of a court ruling) is not this law's.
        rest = [m for m in plain if m[0].start() >= end]
        first = next((k for k, m in enumerate(rest) if m[1] == 1), len(rest))
        return markers + rest[first:], end

    def _numbered(self, matches):
        """``(match, number)`` of each heading whose ordinal has a value."""
        pairs = (
            (m, self._transitorio_ordinal_number(m.group(m.lastindex))) for m in matches
        )
        return [(m, number) for m, number in pairs if number is not None]

    @staticmethod
    def _transitorio_ordinal_number(ordinal_phrase: str):
        """Resolve a transitorio ordinal phrase to its integer value.

        Delegates to the shared ``ordinal_to_number`` (which handles units,
        tens, and two-word compounds like ``DÉCIMO TERCERO`` → 13). A numeral
        («1o») is its own value. Two ordinals
        have no cardinal position and are mapped explicitly:
          - ``ÚLTIMO`` / ``ÚLTIMA`` ("the last transitorio") → sentinel 999,
            matching the historical ORDINAL_PATTERNS behaviour and the indexer's
            trailing-digit id derivation (``trans-999``);
          - ``ÚNICO`` / ``ÚNICA`` ("the single transitorio") → 1, since a lone
            transitorio is effectively the first. The indexer already recognises
            "único" as a transitorio ordinal, so emitting it keeps the layers
            consistent.
        """
        clean = ordinal_phrase.strip().rstrip(".-").strip()
        if clean[:1].isdigit():
            return int(re.match(r"\d+", clean).group())
        # «DECIMOQUINTO» and «Decimoctavo» are two ordinals in one word.
        clean = re.sub(
            r"^(d[ée]cim|vig[ée]sim)(?:(?=octav)|[oa](?=\w))",
            r"\1O ",
            clean.upper(),
            flags=re.IGNORECASE,
        )
        if re.match(r"^[ÚU]LTIM[OA]$", clean, re.IGNORECASE):
            return 999
        if re.match(r"^[ÚU]NIC[OA]$", clean, re.IGNORECASE):
            return 1
        return ordinal_to_number(clean)

    def _article_confidence(self, content: str) -> float:
        """
        Calculate confidence score for article parsing.

        Returns:
            Float between 0-1
        """
        score = 1.0

        # Reduce score for very short content
        if len(content) < 50:
            score -= 0.1

        # Reduce score if no punctuation (likely incomplete)
        if not re.search(r"[.;:]", content):
            score -= 0.2

        # Boost score for typical legal language
        if re.search(
            r"(en términos|conforme|de acuerdo|lo dispuesto)", content, re.IGNORECASE
        ):
            score += 0.05

        return max(0.0, min(1.0, score))

    def _detect_gaps(self, article_numbers: List[str]) -> List[str]:
        """
        Detect gaps in article numbering.

        Returns:
            List of gap descriptions
        """
        gaps = []

        # Extract numeric parts
        nums = []
        for art_num in article_numbers:
            # Extract number part (before dash or letter)
            match = re.match(r"(\d+)", art_num)
            if match:
                nums.append(int(match.group(1)))

        nums.sort()

        # Find gaps
        for i in range(len(nums) - 1):
            if nums[i + 1] - nums[i] > 1:
                gaps.append(f"Gap between Article {nums[i]} and {nums[i+1]}")

        return gaps

    def _without_listed_transitorios(self, text: str) -> str:
        """Blank the TRANSITORIOS line of a table of contents.

        The articles end at the first TRANSITORIOS header, so a regulation whose
        contents list «TRANSITORIOS» lost all 145 of its articles. A header is
        taken for a line of the contents when no article comes before it and the
        articles between it and the next header are most of the document. That
        last condition keeps «TRANSITORIOS / Artículo 1.-» of a decree without
        numbered articles out of the body.
        """
        lines = text.split("\n")
        headers = [
            i for i, line in enumerate(lines) if self._TRANSITORIOS_RE.match(line)
        ]
        if len(headers) < 2:
            return text
        first_article = next(
            (
                i
                for i, line in enumerate(lines)
                if self._try_patterns(line.strip(), self.article_patterns)[0]
            ),
            None,
        )
        if first_article is None:
            return text
        following = [i for i in headers if i > first_article]
        if headers[0] > first_article or not following:
            return text
        body = sum(len(line) for line in lines[first_article : following[0]])
        if body * 2 < len(text):
            return text
        return "\n".join(
            "" if i in headers and i < first_article else line
            for i, line in enumerate(lines)
        )

    def parse_structure_v2(self, text: str) -> ParseResult:
        """
        Enhanced structure parser with better accuracy.

        Returns:
            ParseResult with elements, confidence, warnings
        """
        result = ParseResult()
        text = self._without_listed_transitorios(text)
        lines = text.split("\n")

        # Find all structure types
        for struct_type in ["book", "title", "part", "chapter", "section"]:
            elements = self._find_structure_elements(lines, struct_type)
            result.elements.extend(elements)

            if struct_type in ["book", "title"] and len(elements) == 0:
                result.add_warning(
                    f"No {struct_type.upper()} elements found - verify structure"
                )

        # Find articles
        articles = self._find_articles(lines)
        result.elements.extend(articles)
        for warning in self._last_warnings:
            result.add_warning(warning)

        # Find TRANSITORIOS
        transitorios = self._find_transitorios(text)
        result.elements.extend(transitorios)

        if len(transitorios) == 0:
            result.add_warning(
                "No TRANSITORIOS found - verify if law has transitory articles"
            )

        # Detect gaps
        article_nums = [e["number"] for e in result.elements if e["type"] == "article"]
        gaps = self._detect_gaps(article_nums)
        for gap in gaps:
            result.add_warning(gap)

        # Calculate overall confidence
        if len(articles) > 0:
            avg_confidence = sum(a["confidence"] for a in articles) / len(articles)
            result.confidence = avg_confidence
        else:
            result.confidence = 0.0
            result.add_warning("No articles found!")

        # Store metadata
        result.metadata = {
            "total_elements": len(result.elements),
            "articles": len(articles),
            "transitorios": len(transitorios),
            "structure": {
                k: len([e for e in result.elements if e["type"] == k])
                for k in ["book", "title", "chapter", "section"]
            },
        }

        return result

    def generate_xml(
        self, text: str, metadata: Dict[str, Any], output_path: Path
    ) -> Tuple[Path, ParseResult]:
        """
        Generate Akoma Ntoso XML from text.

        Returns:
            (output_path, parse_result)
        """
        # Parse structure
        result = self.parse_structure_v2(text)

        print(f"\n📊 Parsed {result.metadata['total_elements']} structural elements:")
        for struct_type, count in result.metadata["structure"].items():
            if count > 0:
                print(f"   - {struct_type.title()}s: {count}")
        print(f"   - Articles: {result.metadata['articles']}")
        print(f"   - Transitorios: {result.metadata['transitorios']}")
        print(f"\n🎯 Overall Confidence: {result.confidence:.1%}")

        if result.warnings:
            print(f"\n⚠️  Warnings ({len(result.warnings)}):")
            for warning in result.warnings[:5]:  # Show first 5
                print(f"   - {warning}")

        # Create XML structure (same as v1 for now)
        root = etree.Element("akomaNtoso", nsmap=self.nsmap)
        act = etree.SubElement(root, "act", name="law")

        # Meta section
        meta = etree.SubElement(act, "meta")
        identification = etree.SubElement(meta, "identification", source="#antigravity")

        # FRBR Work
        work = etree.SubElement(identification, "FRBRWork")
        etree.SubElement(work, "FRBRthis", value=metadata["work_uri"])
        etree.SubElement(work, "FRBRuri", value=metadata["work_uri"].rsplit("/", 1)[0])
        etree.SubElement(work, "FRBRdate", date=metadata["date"], name="Generation")
        etree.SubElement(work, "FRBRauthor", href="#congress")
        etree.SubElement(work, "FRBRcountry", value=metadata["country"])

        # FRBR Expression
        expression = etree.SubElement(identification, "FRBRExpression")
        etree.SubElement(expression, "FRBRthis", value=metadata["expression_uri"])
        etree.SubElement(
            expression, "FRBRuri", value=metadata["expression_uri"].rsplit("/", 1)[0]
        )
        etree.SubElement(
            expression, "FRBRdate", date=metadata["date"], name="Generation"
        )
        etree.SubElement(expression, "FRBRauthor", href="#antigravity")
        etree.SubElement(expression, "FRBRlanguage", language=metadata["language"])

        # FRBR Manifestation
        manifestation = etree.SubElement(identification, "FRBRManifestation")
        etree.SubElement(manifestation, "FRBRthis", value=metadata["manifestation_uri"])
        etree.SubElement(
            manifestation,
            "FRBRuri",
            value=metadata["manifestation_uri"].replace(".xml", ".akn"),
        )
        etree.SubElement(
            manifestation, "FRBRdate", date=str(date.today()), name="Generation"
        )
        etree.SubElement(manifestation, "FRBRauthor", href="#antigravity")

        # Body
        body = etree.SubElement(act, "body")

        # Build hierarchical structure
        self._build_xml_hierarchy(body, result.elements)

        # Write to file
        tree = etree.ElementTree(root)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tree.write(
            str(output_path), encoding="utf-8", xml_declaration=True, pretty_print=True
        )

        print(f"\n✅ Generated Akoma Ntoso XML: {output_path}")
        return output_path, result

    def _build_xml_hierarchy(self, body: etree.Element, elements: List[Dict]):
        """Build hierarchical XML structure from parsed elements."""
        current_book = None
        current_title = None
        current_chapter = None
        current_section = None

        for elem in elements:
            elem_type = elem["type"]

            if elem_type == "book":
                current_book = etree.SubElement(body, "book", id=elem["id"])
                num = etree.SubElement(current_book, "num")
                num.text = elem["full_text"]
                current_title = None
                current_chapter = None

            elif elem_type == "title":
                parent = current_book if current_book is not None else body
                current_title = etree.SubElement(parent, "title", id=elem["id"])
                num = etree.SubElement(current_title, "num")
                num.text = elem["full_text"]
                current_chapter = None

            elif elem_type == "chapter":
                if current_title is not None:
                    parent = current_title
                elif current_book is not None:
                    parent = current_book
                else:
                    parent = body

                current_chapter = etree.SubElement(parent, "chapter", id=elem["id"])
                num = etree.SubElement(current_chapter, "num")
                num.text = elem["full_text"]

            elif elem_type in ["article", "transitorio"]:
                # Determine parent
                if current_chapter is not None:
                    parent = current_chapter
                elif current_title is not None:
                    parent = current_title
                elif current_book is not None:
                    parent = current_book
                else:
                    parent = body

                article_elem = etree.SubElement(parent, "article", id=elem["id"])
                num_elem = etree.SubElement(article_elem, "num")

                if elem_type == "transitorio":
                    num_elem.text = elem["ordinal"]
                else:
                    num_elem.text = f"Artículo {elem['number']}"

                # Content
                para = etree.SubElement(
                    article_elem, "paragraph", id=f"{elem['id']}-para-1"
                )
                content = etree.SubElement(para, "content")
                p = etree.SubElement(content, "p")
                p.text = elem["content"]

                # Add reform metadata as notes
                if elem.get("reforms"):
                    for reform in elem["reforms"]:
                        note = etree.SubElement(
                            article_elem,
                            "note",
                            placementBase=f"#{elem['id']}",
                            placement="bottom",
                        )
                        note_p = etree.SubElement(note, "p")
                        note_p.text = reform["full_text"]


def main():
    """Test v2 parser on Ley de Amparo."""

    # Load extracted text
    text_file = Path("data/raw/ley_amparo_extracted.txt")
    if not text_file.exists():
        print(f"❌ Text file not found: {text_file}")
        return

    print("📖 Loading extracted text...")
    text = text_file.read_text(encoding="utf-8")

    # Create v2 generator
    generator = AkomaNtosoGeneratorV2()

    # Metadata
    metadata = generator.create_frbr_metadata(
        law_type="ley",
        date_str="2013-04-02",
        slug="amparo",
        title="Ley de Amparo, Reglamentaria de los Artículos 103 y 107 de la Constitución Política de los Estados Unidos Mexicanos",
    )

    # Generate XML
    output_path = Path("data/federal/mx-fed-amparo-v2.xml")
    generator.generate_xml(text, metadata, output_path)

    print(f"\n🎉 V2 generation complete!")
    print(f"   Output: {output_path}")


if __name__ == "__main__":
    main()
