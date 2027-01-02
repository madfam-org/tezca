"""
The line that goes with every copy of a law that leaves Tezca (ruling TZS-6).

A file travels without the page it came from, so it must say by itself that it
is not the official text, where the text comes from, its date, whether the law
is in force and the day it was taken. Always in Spanish, as the law is.
"""

import re

from django.utils import timezone

from .law_dates import known_publication_date
from .models import Law

MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto "
    "septiembre octubre noviembre diciembre"
).split()

#: The states the site shows. Any other value says nothing about the law.
STATUSES = ("vigente", "abrogada", "derogada")


def spanish_day(day) -> str:
    """«27 de noviembre de 2026», whatever language the server speaks."""
    return f"{day.day} de {MONTHS[day.month - 1]} de {day.year}"


def _dated_by_reform(version) -> bool:
    """Whether the version's date is that of a reform. Same rule as
    ``isDatedByReform`` in ``apps/web/lib/calendar-date.ts``."""
    reform = re.search(
        r"Última reforma DOF (\d{2})-(\d{2})-(\d{4})", version.change_summary or ""
    )
    if not reform:
        return False
    return version.publication_date.isoformat() == "-".join(reform.groups()[::-1])


def unofficial_notice(law: Law) -> str:
    """The line, with what is not known said as such."""
    version = law.versions.order_by("-publication_date").first()
    source = (version and version.dof_url) or law.source_url or ""
    if not source.startswith(("http://", "https://")):
        source = "no registrada"
    if not version or not known_publication_date(version.publication_date):
        dated = "Fecha: sin dato."
    else:
        kind = "Última reforma" if _dated_by_reform(version) else "Publicación"
        dated = f"{kind}: {spanish_day(version.publication_date)}."
    status = law.status if law.status in STATUSES else "sin dato"
    return (
        f"Este no es el texto oficial. Fuente: {source}. {dated} "
        f"Estado: {status}. Descargado de tezca.mx el {spanish_day(timezone.localdate())}."
    )
