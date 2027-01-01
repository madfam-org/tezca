"""
State/Municipal Law Parser - Adapts IngestionPipeline for non-federal laws.

State and municipal laws are already downloaded as raw text (.txt) or PDF (.pdf).
This parser reads existing files, generates AKN XML via AkomaNtosoGeneratorV2,
calculates quality metrics, and optionally detects cross-references.

Unlike the federal IngestionPipeline, this does NOT download from URLs.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.quality import QualityCalculator, QualityMetrics
from apps.parsers.raw_text import clean_text, is_title_only

logger = logging.getLogger(__name__)


@dataclass
class StateParseResult:
    """Result of parsing a state/municipal law."""

    official_id: str
    law_name: str
    success: bool = False
    error: Optional[str] = None

    text_path: Optional[Path] = None
    akn_path: Optional[Path] = None
    # Set instead of ``akn_path`` for a document without numbered articles.
    raw_text_path: Optional[Path] = None
    quality_metrics: Optional[QualityMetrics] = None
    duration_seconds: float = 0.0
    article_count: int = 0

    def summary(self) -> str:
        status = "OK" if self.success else "FAIL"
        grade = self.quality_metrics.grade if self.quality_metrics else "N/A"
        return (
            f"[{status}] {self.official_id}: "
            f"{self.article_count} articles, Grade {grade} "
            f"({self.duration_seconds:.1f}s)"
        )


class StateLawParser:
    """
    Parser for state and municipal laws.

    Reads existing text files, generates Akoma Ntoso XML using V2 parser,
    calculates quality, and saves AKN XML alongside source files.
    """

    def __init__(self, base_dir: Path = None):
        if base_dir is None:
            base_dir = Path(__file__).resolve().parent.parent.parent
        self.base_dir = base_dir
        self.parser = AkomaNtosoGeneratorV2()
        self.quality_calc = QualityCalculator()

    def _slugify(self, text: str) -> str:
        """Create a URL-safe slug from text."""
        slug = text.lower().strip()
        # Remove accents (simple approach)
        replacements = {
            "á": "a",
            "é": "e",
            "í": "i",
            "ó": "o",
            "ú": "u",
            "ñ": "n",
            "ü": "u",
        }
        for char, replacement in replacements.items():
            slug = slug.replace(char, replacement)
        slug = re.sub(r"[^a-z0-9]+", "-", slug)
        slug = slug.strip("-")
        return slug[:100]  # Cap length

    def _create_state_frbr_metadata(
        self, law_metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create FRBR metadata adapted for state/municipal laws."""
        law_name = law_metadata.get("law_name", "Unknown")
        state = law_metadata.get("state", "unknown")
        tier = law_metadata.get("tier", "state")
        municipality = law_metadata.get("municipality", "")
        pub_date = law_metadata.get("publication_date") or "2023-01-01"
        official_id = law_metadata.get("official_id", "unknown")

        state_slug = self._slugify(state)
        law_slug = self._slugify(law_name)

        # Build jurisdiction path
        if tier == "municipal" and municipality:
            muni_slug = self._slugify(municipality)
            jurisdiction = f"mx/{state_slug}/{muni_slug}"
        else:
            jurisdiction = f"mx/{state_slug}"

        # Determine law type from name
        name_lower = law_name.lower()
        if "código" in name_lower or "codigo" in name_lower:
            law_type = "codigo"
        elif "reglamento" in name_lower:
            law_type = "reglamento"
        elif "decreto" in name_lower:
            law_type = "decreto"
        else:
            law_type = "ley"

        return {
            "work_uri": f"/{jurisdiction}/{law_type}/{pub_date}/{law_slug}/main",
            "expression_uri": (
                f"/{jurisdiction}/{law_type}/{pub_date}/{law_slug}/spa@/main"
            ),
            "manifestation_uri": (
                f"/{jurisdiction}/{law_type}/{pub_date}/{law_slug}/spa@/main.xml"
            ),
            "date": pub_date,
            "title": law_name,
            "country": "mx",
            "language": "spa",
            "law_id": official_id,
            "status": law_metadata.get("status", "vigente"),
        }

    def _determine_akn_output_path(self, law_metadata: Dict[str, Any]) -> Path:
        """Determine where to write the AKN XML file."""
        tier = law_metadata.get("tier", "state")
        state = law_metadata.get("state", "unknown")
        state_slug = self._slugify(state)
        official_id = law_metadata.get("official_id", "unknown")

        if tier == "municipal":
            municipality = law_metadata.get("municipality", "unknown")
            muni_slug = self._slugify(municipality)
            akn_dir = self.base_dir / "data" / "municipal" / muni_slug / "akn"
        else:
            akn_dir = self.base_dir / "data" / "state_laws" / state_slug / "akn"

        akn_dir.mkdir(parents=True, exist_ok=True)
        return akn_dir / f"{official_id}-v2.xml"

    def _keep_whole_text(self, akn_path: Path, text: str) -> Path:
        """Store ``text`` itself, and no XML, for a law without numbered articles.

        The XML holds headings, numbered articles and transitorios, and nothing
        else. An agreement or a decree of «Artículo Primero» came out empty, and
        at best with its transitorios alone: 10,266 state records served a name
        and no text. The indexer serves a text file as one «Texto completo».
        """
        akn_path.unlink(missing_ok=True)
        official_id = akn_path.name.removesuffix("-v2.xml")
        text_path = akn_path.parent.parent / "text" / f"{official_id}.txt"
        text_path.parent.mkdir(parents=True, exist_ok=True)
        text_path.write_text(text, encoding="utf-8")
        return text_path

    @staticmethod
    def _articles_in_order(elements) -> bool:
        """True when the articles start at 1 and never go back."""
        numbers = [
            int(re.match(r"\d+", e["number"])[0])
            for e in elements
            if e["type"] == "article" and re.match(r"\d+", e["number"])
        ]
        return numbers[:1] == [1] and numbers == sorted(numbers)

    def parse_law(
        self, law_metadata: Dict[str, Any], only_ordered_articles: bool = False
    ) -> StateParseResult:
        """
        Parse a single state/municipal law to AKN XML.

        Args:
            law_metadata: Dict with keys: official_id, law_name, state, tier,
                         text_file (relative path to raw text),
                         publication_date (optional), municipality (optional)
            only_ordered_articles: Keep the whole text unless the articles run
                from 1 upwards and hold most of the document. A court ruling that quotes other laws parsed as
                34 articles of its own: 2, 30, 66, 16…

        Returns:
            StateParseResult with paths and quality info. A document without
            numbered articles has ``raw_text_path`` and no ``akn_path``.
        """
        start_time = time.time()
        official_id = law_metadata.get("official_id", "unknown")
        law_name = law_metadata.get("law_name", "Unknown")

        result = StateParseResult(official_id=official_id, law_name=law_name)

        try:
            # 1. Locate source text file
            text_file = law_metadata.get("text_file", "")
            if not text_file:
                result.error = "No text_file in metadata"
                return result

            # Resolve path (Docker or local)
            from apps.api.utils.paths import resolve_data_path_or_none

            text_path = resolve_data_path_or_none(text_file)
            if not text_path:
                result.error = f"Text file not found: {text_file}"
                return result

            result.text_path = text_path

            # 2. Read text content
            # For .doc files, look for pre-extracted .txt in *_processed/ dirs
            if text_path.suffix.lower() == ".doc":
                text_path_str = str(text_path)
                candidates = [
                    Path(
                        text_path_str.replace(
                            "/state_laws/", "/state_laws_processed/"
                        ).replace(".doc", ".txt")
                    ),
                    Path(
                        text_path_str.replace(
                            "/state_laws_non_legislative/",
                            "/state_laws_non_legislative_processed/",
                        ).replace(".doc", ".txt")
                    ),
                ]
                txt_path = None
                for candidate in candidates:
                    if candidate.exists():
                        txt_path = candidate
                        break
                if txt_path:
                    text = txt_path.read_text(encoding="utf-8", errors="ignore")
                else:
                    result.error = (
                        f"Text file not found: {text_file} "
                        f"(no .txt in *_processed/ directory)"
                    )
                    return result
            elif text_path.suffix.lower() == ".pdf":
                text = self._extract_pdf_text(text_path)
            else:
                text = text_path.read_text(encoding="utf-8", errors="ignore")

            # Control characters and Word field codes, common in .doc extracts
            text = clean_text(text)

            if not text or len(text.strip()) < 100:
                result.error = f"Text too short ({len(text.strip())} chars)"
                return result
            if is_title_only(text):
                result.error = "The source holds only the title, not the text"
                return result

            # 3. Generate AKN XML
            akn_path = self._determine_akn_output_path(law_metadata)
            metadata = self._create_state_frbr_metadata(law_metadata)

            _, parse_result = self.parser.generate_xml(text, metadata, akn_path)

            result.article_count = parse_result.metadata.get("articles", 0)
            if not result.article_count or (
                only_ordered_articles
                and not (
                    self._articles_in_order(parse_result.elements)
                    and self._articles_hold_the_text(parse_result.elements, text)
                )
            ):
                result.article_count = 0
                result.raw_text_path = self._keep_whole_text(akn_path, text)
                result.success = True
                result.duration_seconds = time.time() - start_time
                return result
            result.akn_path = akn_path

            # 4. Calculate quality
            parse_time = time.time() - start_time
            slug = self._slugify(law_name)
            try:
                quality = self.quality_calc.calculate(
                    xml_path=akn_path,
                    law_name=law_name,
                    law_slug=slug,
                    articles_expected=None,
                    parse_time=parse_time,
                    parser_confidence=parse_result.confidence,
                )
                result.quality_metrics = quality
            except Exception:  # noqa: BLE001 — quality calc failure is non-fatal
                logger.debug("quality calc failed for %s", slug, exc_info=True)

            # 5. Cross-references (optional, non-fatal)
            try:
                from apps.parsers.cross_reference_integration import (
                    detect_and_store_cross_references,
                )

                detect_and_store_cross_references(official_id, akn_path)
            except Exception:
                # Cross-ref detection is non-fatal — the law is parsed +
                # quality-graded successfully without it. Log so a curious
                # operator can see the failure rate.
                logger.debug(
                    "Cross-reference detection failed for %s",
                    official_id,
                    exc_info=True,
                )

            result.success = True
            result.duration_seconds = time.time() - start_time
            return result

        except Exception as e:
            result.error = str(e)
            result.duration_seconds = time.time() - start_time
            return result

    @staticmethod
    def _articles_hold_the_text(elements, text, share=0.75):
        """False for an agreement whose recitals are a third of it, for example."""
        held = sum(
            len(e["content"])
            for e in elements
            if e["type"] in ("article", "transitorio")
        )
        return held >= share * len(text)

    def _extract_pdf_text(self, pdf_path: Path) -> str:
        """Extract text from a PDF file using pdfplumber."""
        try:
            import pdfplumber

            text_parts = []
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n".join(text_parts)
        except ImportError:
            raise RuntimeError(
                "pdfplumber required for PDF extraction: pip install pdfplumber"
            )
        except Exception as e:
            raise RuntimeError(f"PDF extraction failed for {pdf_path}: {e}")
