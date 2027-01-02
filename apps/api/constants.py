"""Shared constants for the API app."""

import unicodedata

# Domain-to-category mapping for data consumers.
# Generic domains (backward-compatible):
#   finance, criminal, labor, civil, administrative, constitutional
# SCIAN 2023-aligned sectors (Secretaría de Economía / INEGI):
#   manufacturing (31-33), commerce (43+46), foreign_trade,
#   financial_services (52), professional_services (54)
DOMAIN_MAP = {
    # Generic domains — values must match actual Law.category in the DB.
    # Production categories: ley, acuerdo, reglamento, decreto, codigo,
    # constitucion, ley_organica, manual, lineamientos, circular, otros,
    # plus English branch names: fiscal, labor, commercial, environmental,
    # administrative, criminal, civil, constitutional, etc.
    "finance": ["fiscal", "financial", "commercial"],
    "criminal": ["criminal"],
    "labor": ["labor"],
    "civil": ["civil"],
    "administrative": ["administrative"],
    "constitutional": ["constitutional", "constitucion"],
    # SCIAN 2023-aligned
    "manufacturing": ["labor", "administrative", "commercial"],
    "commerce": ["commercial", "fiscal", "administrative"],
    "foreign_trade": ["fiscal", "commercial", "administrative"],
    "financial_services": ["fiscal", "financial", "commercial"],
    "professional_services": ["civil", "administrative", "labor"],
    # Consumer-facing composite domains
    "training": ["labor", "administrative"],
    "customs": ["fiscal", "commercial", "administrative"],
    "safety": ["labor", "administrative", "environmental"],
}

KNOWN_STATES = {
    "aguascalientes": "Aguascalientes",
    "baja_california_sur": "Baja California Sur",
    "baja_california": "Baja California",
    "campeche": "Campeche",
    "chiapas": "Chiapas",
    "chihuahua": "Chihuahua",
    "ciudad_de_mexico": "Ciudad de México",
    "coahuila": "Coahuila",
    "colima": "Colima",
    "durango": "Durango",
    "estado_de_mexico": "Estado de México",
    "guanajuato": "Guanajuato",
    "guerrero": "Guerrero",
    "hidalgo": "Hidalgo",
    "jalisco": "Jalisco",
    "michoacan": "Michoacán",
    "morelos": "Morelos",
    "nayarit": "Nayarit",
    "nuevo_leon": "Nuevo León",
    "oaxaca": "Oaxaca",
    "puebla": "Puebla",
    "queretaro": "Querétaro",
    "quintana_roo": "Quintana Roo",
    "san_luis_potosi": "San Luis Potosí",
    "sinaloa": "Sinaloa",
    "sonora": "Sonora",
    "tabasco": "Tabasco",
    "tamaulipas": "Tamaulipas",
    "tlaxcala": "Tlaxcala",
    "veracruz": "Veracruz",
    "yucatan": "Yucatán",
    "zacatecas": "Zacatecas",
}

# A law's status is stored in the feminine («abrogada»). Until 2027-01-01 the API's
# documentation and the site's filter said «abrogado», which matched nothing.
_LAW_STATUS_ALIASES = {"abrogado": "abrogada", "derogado": "derogada"}


def law_status_filter(value):
    """The stored status that a ``status`` parameter asks for."""
    return _LAW_STATUS_ALIASES.get(value, value)


# Legal branches are stored in English. Until 2027-01-02 the site's filter sent
# the Spanish names, which matched nothing.
_CATEGORY_ALIASES = {
    "administrativo": "administrative",
    "constitucional": "constitutional",
    "laboral": "labor",
    "mercantil": "commercial",
    "penal": "criminal",
}


def law_category_filter(value):
    """The stored category that a ``category`` parameter asks for."""
    return _CATEGORY_ALIASES.get(value.lower(), value)


# The same words as the site's filter (`SearchFilters.tsx`).
_CATEGORY_NAMES = {
    "administrative": ("Administrativo", "Administrative"),
    "commercial": ("Mercantil", "Commercial"),
    "constitutional": ("Constitucional", "Constitutional"),
    "criminal": ("Penal", "Criminal"),
    "fiscal": ("Fiscal", "Tax"),
    "labor": ("Laboral", "Labor"),
}


def law_category_name(value):
    """How a person reads a category, in Spanish and in English."""
    stored = law_category_filter(value)
    plain = stored.replace("_", " ").capitalize()
    return _CATEGORY_NAMES.get(stored, (plain, plain))


def _fold_state(value):
    """A state's name without accents, capitals or the separators of a slug."""
    decomposed = unicodedata.normalize("NFKD", value.replace("_", " "))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.lower().split())


_STATE_NAMES = {_fold_state(name): name for name in KNOWN_STATES.values()}


def law_state_filter(value):
    """The stored state name that a ``state`` parameter asks for."""
    return _STATE_NAMES.get(_fold_state(value), value)
