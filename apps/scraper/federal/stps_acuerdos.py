"""The STPS agreements on training that are published only in the DOF.

Four pinned documents, each with what it must read as: its articles, its
transitory articles and the SHA-256 of its text. The DOF page changes every day
(exchange rates, notices), so the fingerprint is taken of the text that was
read, not of the page.

Each one is served as published. Tezca does not write a consolidated text of
its own: ``vigencia_note`` says what a later agreement changed or ended, and the
law page shows it next to the version. Read the later agreement before changing
a note.

Found on the way and not here: the agreement of 2015-12-28 (codigo 5421470),
which changed forms DC-4 and DC-5 and no article.

``manage.py ingest_stps_acuerdos`` loads them; see
``docs/runbooks/stps-training-agreements.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from apps.parsers.dof_acuerdo import Acuerdo, problems
from apps.scraper.federal.jcf_scraper import JCF_DOCUMENTS_BY_ID, JcfDocument

CATEGORY = "acuerdo"
SOURCE = "stps_acuerdos"


@dataclass(frozen=True)
class PinnedAcuerdo:
    document: JcfDocument
    articles: Tuple[str, ...]  # as printed, in order
    transitory: int
    text_sha256: str
    folder: str = "stps"

    @property
    def xml_path(self) -> str:
        """Where the XML is kept, as ``LawVersion.xml_file_path`` records it."""
        return f"data/{self.folder}/{self.document.text_filename}"

    def differences(self, read: Acuerdo) -> List[str]:
        """Why ``read`` is not this document; empty when it is."""
        found = problems(read)
        if self.document.title_marker.lower() not in read.title.lower():
            found.append(f"another document: «{read.title[:120]}»")
        numbers = tuple(item.num for item in read.articles)
        if numbers != self.articles:
            found.append(f"articles {', '.join(numbers) or 'none'}")
        if len(read.transitory) != self.transitory:
            found.append(
                f"{len(read.transitory)} transitory articles, not {self.transitory}"
            )
        if read.text_sha256 != self.text_sha256:
            found.append(f"the text has another fingerprint: {read.text_sha256}")
        return found


def _document(official_id, name, short_name, codigo, published, in_force, marker, note):
    return JcfDocument(
        official_id=official_id,
        name=name,
        short_name=short_name,
        dof_codigo=codigo,
        publication_date=published,
        valid_from=in_force,
        document_type="acuerdo",
        status="vigente",
        vigencia_note=note,
        title_marker=marker,
        category=CATEGORY,
        source=SOURCE,
    )


STPS_ACUERDOS: Tuple[PinnedAcuerdo, ...] = (
    PinnedAcuerdo(
        document=_document(
            "stps-acuerdo-capacitacion-2013",
            "ACUERDO por el que se dan a conocer los criterios administrativos, "
            "requisitos y formatos para realizar los trámites y solicitar los "
            "servicios en materia de capacitación, adiestramiento y productividad "
            "de los trabajadores",
            "Acuerdo de capacitación STPS 2013",
            "5302582",
            "2013-06-14",
            # Transitorio Primero: the day after its publication, and ninety
            # calendar days after it for chapters 2 to 5, 9 and 10.
            "2013-06-15",
            "se dan a conocer los criterios administrativos",
            "Texto original, como se publicó el 14 de junio de 2013; no incorpora "
            "los cambios posteriores. El acuerdo del 16 de noviembre de 2017 "
            "modificó los artículos 2, fracción III; 5; 15, primer párrafo; 16; 17; "
            "18 y 27. Los formatos anexos no se incluyen: el acuerdo del 28 de "
            "diciembre de 2015 modificó los formatos DC-4 y DC-5, y el del 4 de "
            "abril de 2025 dejó sin efectos el DC-4. El acuerdo del 27 de mayo de "
            "2026 eliminó el trámite «Constitución de la comisión mixta de "
            "capacitación, adiestramiento y productividad».",
        ),
        articles=tuple(str(number) for number in range(1, 32)),
        transitory=8,
        text_sha256="0026adc1737388bc7e8edfb4fbb5ec3545138c2f04c4eb917dff932b934fd08d",
    ),
    PinnedAcuerdo(
        document=_document(
            "stps-acuerdo-capacitacion-2017",
            "ACUERDO por el que se modifican los artículos 2, fracción III, 5, 15, "
            "primer párrafo, 16, 17, 18 y 27 del Acuerdo por el que se dan a conocer "
            "los criterios administrativos, requisitos y formatos para realizar los "
            "trámites y solicitar los servicios en materia de capacitación, "
            "adiestramiento y productividad de los trabajadores",
            "Modificación 2017 al Acuerdo de capacitación STPS",
            "5504803",
            "2017-11-16",
            "2017-11-16",
            "se modifican los artículos 2, fracción iii",
            "En vigor desde el 16 de noviembre de 2017. Modifica los artículos 2, "
            "fracción III; 5; 15, primer párrafo; 16; 17; 18 y 27 del acuerdo "
            "publicado el 14 de junio de 2013.",
        ),
        articles=("ÚNICO",),
        transitory=1,
        text_sha256="3aa591ae8a05c58b6e3b4200900db19d8c0cce9104fd28d19e7d6f29dff535a9",
    ),
    PinnedAcuerdo(
        document=_document(
            "stps-acuerdo-simplificacion-2025",
            "ACUERDO por el que se establecen acciones de simplificación para "
            "trámites que se realizan ante la Secretaría del Trabajo y Previsión "
            "Social",
            "Acuerdo de simplificación STPS 2025",
            "5754179",
            "2025-04-04",
            # Transitorio Primero: the next business day. 2025-04-04 is a Friday.
            "2025-04-07",
            "acciones de simplificación",
            "En vigor desde el 7 de abril de 2025. El acuerdo publicado el 27 de "
            "mayo de 2026 dejó sin efectos el numeral 4 de su artículo tercero "
            "(registro, modificación o baja de Agente Capacitador Externo).",
        ),
        articles=("PRIMERO", "SEGUNDO", "TERCERO", "CUARTO"),
        transitory=4,
        text_sha256="6676979a4c5857ebaa8ffb650fa23c030441ade88faa034eb228a90465958ef9",
    ),
    # Also one of the documents of Jóvenes Construyendo el Futuro, which keeps
    # its id, its data and its file: ``ingest_jcf`` writes the same row.
    PinnedAcuerdo(
        document=JCF_DOCUMENTS_BY_ID["jcf-acuerdo-simplificacion-2026"],
        articles=(
            "PRIMERO",
            "SEGUNDO",
            "TERCERO",
            "CUARTO",
            "QUINTO",
            "SEXTO",
            "SÉPTIMO",
            "OCTAVO",
            "NOVENO",
        ),
        transitory=7,
        text_sha256="ca0571fb0619efbf482e62d7e1c2f7ba294afc52e1b95e3293e8a50bf71f22b1",
        folder="jcf",
    ),
)

STPS_ACUERDOS_BY_ID = {item.document.official_id: item for item in STPS_ACUERDOS}
