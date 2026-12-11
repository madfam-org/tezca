import logging
import os
import sys
from pathlib import Path

import django

from apps.scraper.utils.law_name import normalize_law_name, normalize_short_name

logger = logging.getLogger(__name__)


class DatabaseSaver:
    """Helper to save ingested law data to Django DB."""

    def __init__(self):
        self._setup_django()

    def _setup_django(self):
        """Ensure Django environment is ready."""
        try:
            from django.conf import settings

            if not settings.configured:
                # Add project root path (three levels up from apps/ingestion/db_saver.py)
                project_root = str(Path(__file__).parent.parent.parent)
                if project_root not in sys.path:
                    sys.path.insert(0, project_root)

                os.environ.setdefault("DJANGO_SETTINGS_MODULE", "apps.indigo.settings")
                django.setup()
        except Exception as e:
            logger.error(f"Failed to setup Django: {e}")
            raise

    @staticmethod
    def _resolve_status(raw_status):
        """Normalise a registry status string to a valid Law.Status value.

        The registry uses non-canonical markers that are not model choices:
          - "active"      → a current, in-force law            → VIGENTE
          - "discovered"  → known but not yet ingested; once we are saving a
                            version it IS ingested and current  → VIGENTE
          - missing/blank                                       → VIGENTE
        Canonical values ("vigente", "abrogada", "derogada", "unknown") are
        passed through unchanged (case-insensitively).
        """
        from apps.api.models import Law

        if not raw_status:
            return Law.Status.VIGENTE

        normalized = str(raw_status).strip().lower()
        valid = {choice.value for choice in Law.Status}
        if normalized in valid:
            return normalized

        alias = {
            "active": Law.Status.VIGENTE,
            "vigent": Law.Status.VIGENTE,
            "current": Law.Status.VIGENTE,
            "discovered": Law.Status.VIGENTE,
            "in_force": Law.Status.VIGENTE,
            "abrogated": Law.Status.ABROGADA,
            "repealed": Law.Status.ABROGADA,
            "derogated": Law.Status.DEROGADA,
        }
        return alias.get(normalized, Law.Status.VIGENTE)

    @staticmethod
    def _parse_last_reform(value):
        """``date`` from the pipeline's ``last_reform_date`` (ISO str or date)."""
        from datetime import date, datetime

        if not value:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None

    def save_law_version(self, law_metadata, xml_path, pdf_path, quality_metrics=None):
        """
        Save law version to database.

        Args:
            law_metadata (dict): Metadata from registry
            xml_path (Path): Path to generated XML
            pdf_path (Path): Path to downloaded PDF
            quality_metrics: Optional QualityMetrics with grade/score
        """
        from django.utils.dateparse import parse_date

        from apps.api.models import Law, LawVersion

        # Resolve the legal status. A law present in the registry with a current
        # version is "vigente" by default. The registry historically carries
        # non-canonical status strings ("active", "discovered") that are NOT
        # valid Law.Status choices, so normalise them. Without this the Law is
        # created with the model default (UNKNOWN) and the API serves
        # status="unknown" for every freshly ingested law.
        status = self._resolve_status(law_metadata.get("status"))

        # The Diputados catalog cell carries the DOF date and a status marker
        # after the title ("… \t DOF 20/03/2025 \t Nueva reforma"); keep them
        # out of Law.name whatever the caller passed. Idempotent.
        name = normalize_law_name(law_metadata["name"])
        short_name = normalize_short_name(
            law_metadata.get("short_name"), law_metadata["name"]
        )

        # 1. Get or Create Law
        # Note: tier is hardcoded to "federal" because law_registry.json uses
        # "tier" for thematic categories (fiscal, constitutional, etc.), not
        # jurisdictional level. The Law model expects jurisdictional tier.
        law, created = Law.objects.get_or_create(
            official_id=law_metadata["id"],
            defaults={
                "name": name,
                "short_name": short_name,
                "category": law_metadata.get("category"),
                "tier": "federal",
                "status": status,
            },
        )

        if not created:
            # Update metadata if needed
            law.name = name
            if law_metadata.get("short_name") or not law.short_name:
                law.short_name = short_name
            # Promote an unknown/blank status to the resolved one. Never
            # downgrade an explicitly-curated status back to "unknown".
            if status != Law.Status.UNKNOWN or not law.status:
                law.status = status
            # A law first created from a discovery entry kept "uncategorized"
            # after its registry entry was curated (LIVA until 2026-12).
            category = law_metadata.get("category")
            if (
                category
                and category != "uncategorized"
                and (not law.category or law.category == "uncategorized")
            ):
                law.category = category
            law.save()

        # 2. Extract dates
        # Try to use publication date from metadata, or fallback to today
        pub_date_str = law_metadata.get("publication_date")
        if pub_date_str and pub_date_str != "1900-01-01":  # Skip placeholder dates
            pub_date = parse_date(pub_date_str)
        else:
            # Use None for unknown dates - don't create version
            logger.warning(
                f"Skipping version creation for {law_metadata['id']} - missing publication date"
            )
            return None

        # The registry's publication_date is the law's ORIGINAL DOF date. The
        # text the pipeline just parsed is the consolidated one, whose PDF
        # header states the reform it is current to ("Última Reforma DOF
        # 14-11-2025"). When the pipeline captured that date, the version it
        # saves is dated by it; the original-publication version, if one
        # exists, stays as it is and has its validity closed below.
        last_reform = self._parse_last_reform(law_metadata.get("last_reform_date"))
        change_summary = None
        valid_from = None
        if last_reform and pub_date and last_reform > pub_date:
            change_summary = (
                "Texto consolidado. Última reforma DOF "
                f"{last_reform.strftime('%d-%m-%Y')}."
            )
            pub_date = last_reform
            # A reform in force on a later date than its publication (the
            # registry's ``reforms_in_force``) starts its version then; the
            # prior version stays in force until that day (half-open, closed
            # below by _close_superseded_version_validity).
            from apps.parsers.diputados_pdf import reform_in_force_date

            valid_from = reform_in_force_date(law_metadata, last_reform)
            if valid_from and valid_from != last_reform:
                change_summary += (
                    f" En vigor a partir del {valid_from.strftime('%d-%m-%Y')}."
                )

        # 3. Create Version
        # Check if version exists to avoid duplicates
        version, v_created = LawVersion.objects.get_or_create(
            law=law,
            publication_date=pub_date,
            defaults={
                "dof_url": law_metadata.get("url"),
                "xml_file_path": str(xml_path),
                # Publication date unless the reform enters into force later.
                "valid_from": valid_from or pub_date,
                "change_summary": change_summary,
            },
        )

        if not v_created:
            # Update paths
            version.xml_file_path = str(xml_path)
            version.dof_url = law_metadata.get("url")
            if valid_from and version.valid_from != valid_from:
                # The registry learnt the in-force date after a first ingest:
                # move the start, and the end of the prior version with it.
                old_start = version.valid_from
                version.valid_from = valid_from
                version.change_summary = change_summary
                LawVersion.objects.filter(
                    law=law,
                    publication_date__lt=version.publication_date,
                    valid_to=old_start,
                ).update(valid_to=valid_from)
            version.save()
        else:
            # A genuinely NEW version landed. Close the validity interval of the
            # version it supersedes so the corpus carries a supersession signal.
            # Without this, LawVersion.valid_to was READ by the API/UI
            # (law_views.py, VersionTimeline.tsx) but WRITTEN nowhere — so every
            # prior version stayed valid_to=null forever and a repealed/older
            # text looked "current". See Defect #7.
            self._close_superseded_version_validity(law, version)

        # Persist quality metrics
        if quality_metrics is not None:
            version.quality_grade = quality_metrics.grade
            version.quality_score = quality_metrics.overall_score
            version.save(update_fields=["quality_grade", "quality_score"])

        return version

    @staticmethod
    def _close_superseded_version_validity(law, new_version):
        """Set ``valid_to`` on the version the new one supersedes.

        Uses the half-open-interval convention: the prior version's
        ``valid_to`` becomes the new version's ``valid_from`` (falling back to
        its ``publication_date``). So a version is valid on ``[valid_from,
        valid_to)`` and the boundary date belongs to the successor.

        Robust to out-of-order ingestion (a reform published earlier arriving
        after a later one): we close the interval of the version chronologically
        *before* the new one, and — if a version already exists chronologically
        *after* the new one — we also close the new version's own interval
        against that successor. We never overwrite a ``valid_to`` that is
        already set (a curated/earlier-computed value wins).
        """
        from apps.api.models import LawVersion

        boundary = new_version.valid_from or new_version.publication_date
        if boundary is None:
            return

        # The version immediately BEFORE the new one (newest older version).
        prior = (
            LawVersion.objects.filter(
                law=law, publication_date__lt=new_version.publication_date
            )
            .exclude(pk=new_version.pk)
            .order_by("-publication_date")
            .first()
        )
        if prior is not None and prior.valid_to is None:
            prior.valid_to = boundary
            prior.save(update_fields=["valid_to"])

        # If a later version already exists (out-of-order insert), the NEW
        # version is itself superseded — close its interval against the
        # successor's start so it doesn't read as current.
        successor = (
            LawVersion.objects.filter(
                law=law, publication_date__gt=new_version.publication_date
            )
            .exclude(pk=new_version.pk)
            .order_by("publication_date")
            .first()
        )
        if successor is not None and new_version.valid_to is None:
            successor_boundary = successor.valid_from or successor.publication_date
            if successor_boundary is not None:
                new_version.valid_to = successor_boundary
                new_version.save(update_fields=["valid_to"])

    def get_law_history(self, law_id):
        """Get all versions for a law."""
        from apps.api.models import Law

        try:
            law = Law.objects.get(official_id=law_id)
            return law.versions.all()
        except Law.DoesNotExist:
            return []
