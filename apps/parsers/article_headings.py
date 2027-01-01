"""Which headings open an article, and which only look like one.

State codes print what the federal ones do not: a table of contents with a line
per article, a list of reforms after the last article, a number twice. The
helpers of ``AkomaNtosoGeneratorV2`` for them.
"""

import re
from typing import List

from apps.parsers.patterns.articles import ARTICLE_HEADING_RE, suffixed_element_id
from apps.parsers.patterns.structure import CAPTIONS_MAX


class ArticleHeadings:
    """Mixed into ``AkomaNtosoGeneratorV2``, which has the patterns."""

    # An entry of the list of reforms some codes print after their last article:
    # «ARTÍCULO 157.- Reformado en su primer párrafo, por Decreto No. 118, …».
    _REFORM_LIST_RE = re.compile(
        r"^(?:Se\s+)?(?:reforma|adiciona|deroga|modifica)(?:d[oa]s?|n)?\b.*\bDecreto\b",
        re.IGNORECASE,
    )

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

    def _is_bare_heading(self, lines: List[str], i: int) -> bool:
        """An article's heading with no text: a line of a table of contents."""
        if re.search(r"\w", ARTICLE_HEADING_RE.sub("", lines[i].strip(), count=1)):
            return False
        following = next((line.strip() for line in lines[i + 1 :] if line.strip()), "")
        return bool(
            not following
            or self._TRANSITORIOS_RE.match(following)
            or self._try_patterns(following, self.article_patterns)[0]
            or any(self._structure_match(following, k) for k in self.structure_patterns)
        )

    def _numbering_goes_on(self, lines: List[str], start: int, last: int) -> bool:
        """«TRANSITORIO / Artículo 136.-» after Artículo 135: one more article."""
        following = next((line.strip() for line in lines[start:] if line.strip()), "")
        matched, match = self._try_patterns(following, self.article_patterns)
        return bool(matched and last and self._leading_number(match) == last + 1)

    @staticmethod
    def _leading_number(match) -> int:
        return int(re.match(r"\d+", match.group(1)).group())

    def _is_a_slip(self, lines: List[str], start: int, seen_ids: set) -> bool:
        """One or two headings that repeat a number, not a numbering of its own.

        «53, 54, 53, 54, 55» is a slip of the drafter. Numbers that start at 1
        again, or a longer run, are another law or a list of reforms.
        """
        run, i = [], start
        while i < len(lines) and len(run) < 3:
            matched, match = self._try_patterns(lines[i].strip(), self.article_patterns)
            if not matched or self._article_number(match)[1] not in seen_ids:
                break
            run.append(self._leading_number(match))
            i = self._next_article(lines, i + 1)
        return len(run) < 3 and run[:1] != [1]

    def _text_under_repeat(self, lines: List[str], i: int) -> str:
        """The heading at ``i`` and its text, up to the next heading of any kind."""
        block = []
        for line in map(str.strip, lines[i : self._next_article(lines, i + 1)]):
            if any(
                self._structure_match(line, k, block[-1] if block else "")
                for k in self.structure_patterns
            ):
                break
            if line:
                block.append(line)
        return "\n".join(block)

    @staticmethod
    def _article_number(match):
        """``(number, id)`` of the article a heading opens."""
        raw_num = match.group(1)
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
            number = "-".join([raw_num.rstrip("./oº° ")] + suffixes)
            return number, suffixed_element_id(number)
        return raw_num, f"art-{raw_num.rstrip('.o')}"
