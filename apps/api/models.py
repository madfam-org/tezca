from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

# Fiscal-value feed models live in their own module to keep this file under
# the 800-LOC audit ceiling. Re-exported here so `from apps.api.models import
# UMAValue` keeps working and Django's app registry discovers them.
from .fiscal_models import (  # noqa: F401
    FiscalTable,
    FiscalValueBase,
    MinimumWage,
    Provenance,
    RetencionIntereses,
    UDIValue,
    UMAValue,
)

# Feed laboral (artículos con vigencia, reglas estructuradas y catálogos del
# SAT). Mismo motivo que el fiscal: mantener este archivo bajo el techo de la
# auditoría de tamaño y que el registro de apps de Django los descubra.
from .labor_models import (  # noqa: F401
    LaborRule,
    LawArticle,
    SatCatalogEntry,
    VigenciaProvenanceBase,
)


class Law(models.Model):
    OFFICIAL_ID_MAX_LENGTH = 200

    class Status(models.TextChoices):
        VIGENTE = "vigente", "Vigente"
        ABROGADA = "abrogada", "Abrogada"
        DEROGADA = "derogada", "Derogada"
        UNKNOWN = "unknown", "Unknown"

    class LawType(models.TextChoices):
        LEGISLATIVE = "legislative", "Legislative"
        NON_LEGISLATIVE = "non_legislative", "Non-Legislative"

    official_id = models.CharField(
        max_length=OFFICIAL_ID_MAX_LENGTH,
        unique=True,
        help_text="Slug identifier (e.g., 'cpeum')",
    )
    name = models.CharField(max_length=2000, help_text="Full name of the law")
    short_name = models.CharField(max_length=200, blank=True, null=True)
    category = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    domains = models.JSONField(
        default=list,
        blank=True,
        help_text='Legal branches: ["labor", "fiscal", "criminal", ...]',
    )
    tier = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    municipality = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Municipality name for municipal laws",
    )
    state = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        db_index=True,
        help_text="State name (e.g., 'Jalisco', 'Ciudad de México')",
    )
    source_url = models.URLField(
        max_length=500,
        blank=True,
        null=True,
        help_text="URL where this law was obtained",
    )
    last_verified = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last time this law's source was verified as still available",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UNKNOWN,
        db_index=True,
        help_text="Legal status: vigente, abrogada, derogada, unknown",
    )
    law_type = models.CharField(
        max_length=20,
        choices=LawType.choices,
        default=LawType.LEGISLATIVE,
        db_index=True,
        help_text="Legislative (from Congress) or Non-Legislative (executive, judicial, autonomous)",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def state_name(self):
        """The state a state law belongs to, or None.

        Some ids start with the name of the state (``jalisco_1``) and some with
        its number (``12_nl_51697``), which names nothing to a reader.
        """
        if self.tier != "state":
            return None
        start = self.official_id.split("_")[0]
        return self.state or (None if start.isdigit() else start.title())

    def __str__(self):
        return f"{self.official_id} - {self.short_name or self.name}"

    def version_in_force(self, on=None):
        """The version whose text is in force on ``on`` (default: today, CDMX).

        The newest version (by DOF publication date) whose ``valid_from`` is on
        or before ``on``; a version with no ``valid_from`` counts as in force
        since its publication. A reform published on one date and in force on a
        later one (LISR: DOF 13-11-2026, in force 01-01-2027) is saved with
        that later ``valid_from``, so until then the prior text stays the one
        served. Falls back to the newest version when none is in force yet.
        """
        from django.utils import timezone

        on = on or timezone.localdate()
        in_force = (
            self.versions.filter(
                models.Q(valid_from__isnull=True) | models.Q(valid_from__lte=on)
            )
            .order_by("-publication_date")
            .first()
        )
        return in_force or self.versions.order_by("-publication_date").first()


class LawVersion(models.Model):
    law = models.ForeignKey(Law, on_delete=models.CASCADE, related_name="versions")
    publication_date = models.DateField(help_text="Date of publication in DOF")

    # Validity range
    valid_from = models.DateField(
        null=True, blank=True, help_text="Date this version became effective"
    )
    valid_to = models.DateField(
        null=True,
        blank=True,
        help_text="Date this version was superseded (null if current)",
    )

    # Content
    dof_url = models.URLField(max_length=500, blank=True, null=True)
    xml_file_path = models.CharField(max_length=500, blank=True, null=True)

    # Metadata
    change_summary = models.TextField(blank=True, null=True)

    # Quality metrics (populated by parser pipeline)
    quality_grade = models.CharField(
        max_length=2,
        null=True,
        blank=True,
        db_index=True,
        choices=[("A", "A"), ("B", "B"), ("C", "C"), ("D", "D"), ("F", "F")],
        help_text="Parser quality grade. D/F are quarantined.",
    )
    quality_score = models.FloatField(
        null=True,
        blank=True,
        help_text="Overall quality score 0-100.",
    )

    # Amendment tracking (2026 compliance)
    amendment_year = models.IntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Year of the amendment (extracted from publication_date).",
    )
    amendment_tags = models.JSONField(
        default=list,
        blank=True,
        help_text="Tags for regulatory categorization, e.g. ['digital_services', 'cff_30b'].",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-publication_date"]
        indexes = [
            models.Index(fields=["law", "valid_from", "valid_to"]),
        ]

    def __str__(self):
        return f"{self.law.official_id} ({self.publication_date})"


class CrossReference(models.Model):
    """
    Stores detected cross-references between articles and laws.

    Examples:
    - Article 5 in Law A references Article 107 in Law B
    - Article 27 references "Ley de Amparo" (general reference)
    """

    # Source (where the reference appears)
    source_law_slug = models.CharField(max_length=255, db_index=True)
    source_article_id = models.CharField(max_length=100, db_index=True)

    # Target (what is being referenced)
    target_law_slug = models.CharField(
        max_length=255, db_index=True, null=True, blank=True
    )
    target_article_num = models.CharField(max_length=100, null=True, blank=True)

    # Reference details
    reference_text = models.TextField(help_text="Original text of the reference")
    fraction = models.CharField(
        max_length=20, null=True, blank=True, help_text="Fraction number if specified"
    )
    confidence = models.FloatField(help_text="Detection confidence score (0-1)")

    # Position in source text
    start_position = models.IntegerField(help_text="Start position in article text")
    end_position = models.IntegerField(help_text="End position in article text")

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cross_references"
        indexes = [
            models.Index(fields=["source_law_slug", "source_article_id"]),
            models.Index(fields=["target_law_slug", "target_article_num"]),
            models.Index(fields=["confidence"]),
        ]
        ordering = ["start_position"]

    def __str__(self):
        return (
            f"{self.source_law_slug}:{self.source_article_id} -> {self.reference_text}"
        )

    def target_url(self) -> str | None:
        """Generate URL for the target reference."""
        if not self.target_law_slug:
            return None

        url = f"/leyes/{self.target_law_slug}"
        if self.target_article_num:
            url += f"#article-{self.target_article_num}"

        return url


class ExportLog(models.Model):
    """Tracks export requests for quota enforcement."""

    user_id = models.CharField(max_length=255, blank=True, default="")
    ip_address = models.GenericIPAddressField()
    law_id = models.CharField(max_length=200)
    format = models.CharField(max_length=10)
    tier = models.CharField(max_length=20, default="anon")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["user_id", "created_at"]),
            models.Index(fields=["ip_address", "created_at"]),
        ]

    def __str__(self):
        return f"{self.tier}:{self.format} {self.law_id} ({self.created_at})"


class APIKey(models.Model):
    """API key for programmatic access to Tezca data."""

    class Tier(models.TextChoices):
        FREE_MEMBER = "free_member", "Free Member"
        COMMUNITY = "community", "Community"
        ESSENTIALS = "essentials", "Essentials"
        ACADEMIC = "academic", "Academic"
        INSTITUTIONAL = "institutional", "Institutional"
        MADFAM = "madfam", "MADFAM (Internal)"

    prefix = models.CharField(max_length=8, unique=True, db_index=True)
    hashed_key = models.CharField(max_length=128)
    name = models.CharField(max_length=200)
    owner_email = models.EmailField()
    organization = models.CharField(max_length=200, blank=True, default="")
    janua_user_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
        help_text="Links key to Janua account for tier sync",
    )
    tier = models.CharField(
        max_length=20, choices=Tier.choices, default=Tier.ESSENTIALS, db_index=True
    )
    # The tier without a plan: what the key returns to when a plan ends. Empty
    # until an operator sets a tier or a first plan raises the key. The database
    # defaults let the previous build keep creating keys.
    own_tier = models.CharField(
        max_length=20, choices=Tier.choices, blank=True, default="", db_default=""
    )
    own_tier_by_operator = models.BooleanField(default=False, db_default=False)
    scopes = models.JSONField(
        default=list, help_text='e.g. ["read", "search", "export", "bulk"]'
    )
    allowed_domains = models.JSONField(
        default=list,
        help_text='e.g. ["fiscal", "mercantil"] — empty list means all domains',
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    rate_limit_per_hour = models.IntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(100_000)],
        help_text="Override tier default rate limit (1–100,000)",
    )
    trial_tier = models.CharField(
        max_length=20, choices=Tier.choices, null=True, blank=True
    )
    trial_started_at = models.DateTimeField(null=True, blank=True)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    trial_cc_provided = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["prefix", "is_active"])]
        verbose_name = "API Key"
        verbose_name_plural = "API Keys"

    def __str__(self):
        return f"{self.name} ({self.prefix}...) [{self.tier}]"


class KeyHolder(models.Model):
    """One person who owns API keys. Its row is the lock that puts the writers
    of that person's plan in order (`apps/api/subscriptions.py`)."""

    janua_user_id = models.CharField(max_length=255, primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.janua_user_id


class KeySubscription(models.Model):
    """A paid subscription recorded against the one person whose keys it raises.

    The row outlives the subscription: only an event that says the plan was
    restored opens an ended reference again, so a late or repeated event cannot
    give back what an exit removed.
    """

    reference = models.CharField(max_length=255, unique=True)
    holder = models.ForeignKey(
        KeyHolder, on_delete=models.PROTECT, related_name="subscriptions"
    )
    plan = models.CharField(max_length=255)
    tier = models.CharField(max_length=20, choices=APIKey.Tier.choices)
    # The best tier it is known to have given: its end reaches keys up to here.
    # Empty when only the end has arrived. The database default lets the
    # previous build keep writing rows.
    highest_tier = models.CharField(
        max_length=20,
        choices=APIKey.Tier.choices,
        blank=True,
        default="",
        db_default="",
    )
    ended_at = models.DateTimeField(null=True, blank=True)
    # When the plan was last restored: an end dated before this changes nothing.
    restored_at = models.DateTimeField(null=True, blank=True)
    last_event_id = models.CharField(max_length=255)
    last_event_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        state = "ended" if self.ended_at else "open"
        return f"{self.reference} [{self.tier}, {state}]"


class APIUsageLog(models.Model):
    """Tracks API usage per API key: the customer's own export and the chat budget.

    The caller's address is not kept, because nothing reads it: rate limits count
    in the cache (`tier_throttles.py`). The column stays, for the rows it already
    holds, and new rows write ``ADDRESS_NOT_STORED`` in it.
    """

    ADDRESS_NOT_STORED = "0.0.0.0"

    api_key_prefix = models.CharField(
        max_length=8, blank=True, default="", db_index=True
    )
    ip_address = models.GenericIPAddressField()
    endpoint = models.CharField(max_length=200)
    method = models.CharField(max_length=10, default="GET")
    status_code = models.IntegerField(default=200)
    response_time_ms = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["api_key_prefix", "created_at"]),
            models.Index(fields=["ip_address", "created_at"]),
        ]

    def __str__(self):
        return f"{self.method} {self.endpoint} [{self.status_code}] ({self.api_key_prefix or 'anon'})"


class SearchQuery(models.Model):
    """Tracks search queries for analytics (top queries, zero-results, response times)."""

    query = models.CharField(max_length=500, db_index=True)
    filters = models.JSONField(default=dict, blank=True)
    result_count = models.IntegerField(default=0)
    response_time_ms = models.IntegerField(null=True, blank=True)
    # No longer written, and nothing reads it: the analytics group by the words.
    session_id = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="Hashed IP for session grouping",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["query", "created_at"]),
            models.Index(fields=["result_count", "created_at"]),
        ]

    def __str__(self):
        return (
            f'"{self.query}" → {self.result_count} results ({self.response_time_ms}ms)'
        )


class UserPreference(models.Model):
    """Cross-device user preferences, bookmarks, and recently viewed laws."""

    janua_user_id = models.CharField(max_length=255, unique=True, db_index=True)
    bookmarks = models.JSONField(default=list)
    recently_viewed = models.JSONField(default=list)
    preferences = models.JSONField(
        default=dict,
        help_text="User preferences: font_size, language, theme, etc.",
    )
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Prefs for {self.janua_user_id} ({len(self.bookmarks)} bookmarks)"


class Annotation(models.Model):
    """User annotations/notes on law articles."""

    janua_user_id = models.CharField(max_length=255, db_index=True)
    law_id = models.CharField(max_length=200, db_index=True)
    article_id = models.CharField(max_length=100, db_index=True)
    text = models.TextField()
    highlight_start = models.IntegerField(null=True, blank=True)
    highlight_end = models.IntegerField(null=True, blank=True)
    color = models.CharField(max_length=20, default="yellow")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["janua_user_id", "law_id"]),
            models.Index(fields=["law_id", "article_id"]),
        ]
        ordering = ["created_at"]

    def __str__(self):
        return f"Note on {self.law_id}:{self.article_id} by {self.janua_user_id[:8]}"


class UserAlert(models.Model):
    """User alert subscription for law change notifications."""

    janua_user_id = models.CharField(max_length=255, db_index=True)
    law_id = models.CharField(max_length=200, blank=True, default="")
    category = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    alert_type = models.CharField(
        max_length=20, help_text="law_updated, new_version, new_law"
    )
    delivery = models.CharField(max_length=20, default="in_app")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["janua_user_id", "is_active"]),
        ]

    def __str__(self):
        target = self.law_id or self.category or self.state or "all"
        return f"Alert {self.alert_type} on {target} for {self.janua_user_id[:8]}"


class Notification(models.Model):
    """In-app notification for users."""

    janua_user_id = models.CharField(max_length=255, db_index=True)
    title = models.CharField(max_length=200)
    # The same message in English. Empty on rows written before it existed.
    title_en = models.CharField(max_length=200, blank=True, default="", db_default="")
    body = models.TextField()
    link = models.CharField(max_length=500, blank=True, default="")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["janua_user_id", "is_read", "created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        status = "read" if self.is_read else "unread"
        return f"[{status}] {self.title} for {self.janua_user_id[:8]}"


class NewsletterSubscription(models.Model):
    """Collects newsletter subscribers for future delivery setup."""

    email = models.EmailField(unique=True)
    janua_user_id = models.CharField(max_length=255, blank=True, default="")
    topics = models.JSONField(
        default=list, help_text="e.g. ['federal', 'fiscal', 'weekly_digest']"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["email", "is_active"]),
        ]

    def __str__(self):
        status = "active" if self.is_active else "unsubscribed"
        return f"{self.email} ({status})"


class FeatureInterest(models.Model):
    """Captures user interest in gated features before monetization is enabled."""

    ALLOWED_FEATURES = [
        "latex_export",
        "docx_export",
        "epub_export",
        "webhooks",
        "graph_api",
        "bulk_download",
        "search_analytics",
        "advanced_search",
        "platform_access",
        "early_access",
    ]
    ALLOWED_USE_CASES = ["research", "work", "personal", "government", "education"]

    email = models.EmailField(db_index=True)
    feature_key = models.CharField(
        max_length=50,
        db_index=True,
        help_text="latex_export, docx_export, epub_export, webhooks, graph_api, bulk_download, search_analytics, advanced_search, platform_access, early_access",
    )
    use_case = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="research, work, personal, government, education",
    )
    janua_user_id = models.CharField(max_length=255, blank=True, default="")
    source_page = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="export_dropdown, pricing, search, graph",
    )
    wishlist = models.TextField(
        blank=True,
        default="",
        help_text="Free-text: what the user needs for full adoption",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["feature_key", "created_at"]),
            models.Index(fields=["email", "feature_key"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["email", "feature_key"],
                name="unique_email_feature_interest",
            ),
        ]

    def __str__(self):
        return f"{self.email} → {self.feature_key}"


class Contribution(models.Model):
    """Community data contribution submissions."""

    class DataType(models.TextChoices):
        FEDERAL = "federal", "Legislación federal"
        STATE = "state", "Legislación estatal"
        MUNICIPAL = "municipal", "Reglamentación municipal"
        NOM = "nom", "Norma Oficial Mexicana"
        JUDICIAL = "judicial", "Jurisprudencia"
        TREATY = "treaty", "Tratado internacional"
        REGULATION = "regulation", "Regulación/reglamento"
        OTHER = "other", "Otro"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        REVIEWING = "reviewing", "En revisión"
        APPROVED = "approved", "Aprobado"
        REJECTED = "rejected", "Rechazado"
        INGESTED = "ingested", "Ingresado"

    # Submitter info
    submitter_name = models.CharField(max_length=200)
    submitter_email = models.EmailField()
    submitter_institution = models.CharField(max_length=300, blank=True, default="")

    # Contribution details
    data_type = models.CharField(max_length=20, choices=DataType.choices)
    jurisdiction = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="State, municipality, or 'federal'",
    )
    description = models.TextField()
    file_url = models.URLField(max_length=500, blank=True, default="")
    file_format = models.CharField(max_length=50, blank=True, default="")

    # Status tracking
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    reviewer_notes = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "data_type"]),
        ]

    def __str__(self):
        return (
            f"[{self.get_status_display()}] {self.data_type} from {self.submitter_name}"
        )


class JudicialRecord(models.Model):
    """SCJN jurisprudencia and tesis aisladas."""

    class RecordType(models.TextChoices):
        JURISPRUDENCIA = "jurisprudencia", "Jurisprudencia"
        TESIS_AISLADA = "tesis_aislada", "Tesis Aislada"

    class Materia(models.TextChoices):
        CIVIL = "civil", "Civil"
        PENAL = "penal", "Penal"
        ADMINISTRATIVA = "administrativa", "Administrativa"
        LABORAL = "laboral", "Laboral"
        CONSTITUCIONAL = "constitucional", "Constitucional"
        COMUN = "comun", "Común"

    registro = models.CharField(
        max_length=100, unique=True, help_text="SCJN registry key"
    )
    epoca = models.CharField(max_length=50, db_index=True, help_text="Epoch (e.g. 11a)")
    instancia = models.CharField(
        max_length=200, help_text="Issuing body (Pleno, Primera Sala, TCC, etc.)"
    )
    materia = models.CharField(max_length=30, choices=Materia.choices, db_index=True)
    tipo = models.CharField(max_length=30, choices=RecordType.choices, db_index=True)
    rubro = models.TextField(help_text="Subject heading / title")
    texto = models.TextField(help_text="Full text of the thesis")
    precedentes = models.TextField(blank=True, default="", help_text="Precedent cases")
    votos = models.TextField(
        blank=True, default="", help_text="Dissenting/concurring votes"
    )
    ponente = models.CharField(
        max_length=200, blank=True, default="", help_text="Reporting justice"
    )
    fuente = models.CharField(
        max_length=300,
        blank=True,
        default="",
        help_text="Source publication (Semanario Judicial, Gaceta)",
    )
    fecha_publicacion = models.DateField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_publicacion"]
        indexes = [
            models.Index(fields=["tipo", "materia"]),
            models.Index(fields=["epoca", "instancia"]),
        ]

    def __str__(self):
        return f"[{self.get_tipo_display()}] {self.rubro[:80]}"


class WebhookSubscription(models.Model):
    """Webhook subscription for push notifications on law changes."""

    api_key = models.ForeignKey(
        APIKey, on_delete=models.CASCADE, related_name="webhooks"
    )
    url = models.URLField(max_length=500)
    events = models.JSONField(
        default=list,
        help_text='e.g. ["law.updated", "law.created", "version.created"]',
    )
    domain_filter = models.JSONField(
        default=list,
        help_text='e.g. ["fiscal"] — empty list means all domains',
    )
    law_id_filter = models.JSONField(
        default=list,
        help_text='e.g. ["cff", "lisr"] — empty list means all laws',
    )
    secret = models.CharField(max_length=64, help_text="HMAC-SHA256 signing secret")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    failure_count = models.IntegerField(
        default=0, help_text="Auto-disable after 10 consecutive failures"
    )

    class Meta:
        indexes = [
            models.Index(fields=["api_key", "is_active"]),
        ]

    def __str__(self):
        return (
            f"Webhook {self.url} [{','.join(self.events)}] (key={self.api_key.prefix})"
        )
