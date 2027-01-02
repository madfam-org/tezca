"""The line every copy of a law carries when it leaves Tezca (ruling TZS-6)."""

import io
import json
import zipfile
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.api import export_views
from apps.api.export_notice import unofficial_notice
from apps.api.law_dates import UNKNOWN_PUBLICATION_DATE
from apps.api.models import Law, LawVersion

AUTH = "apps.api.middleware.combined_auth.CombinedAuthentication.authenticate"
PDF = "https://www.diputados.gob.mx/LeyesBiblio/pdf/L_1&2.pdf"
TODAY = "apps.api.export_notice.timezone.localdate"

pytestmark = pytest.mark.django_db


def make_law(version=None, **fields):
    law = Law.objects.create(
        **{
            "official_id": "l_1",
            "name": "Ley",
            "tier": "federal",
            "status": "vigente",
            **fields,
        }
    )
    if version:
        LawVersion.objects.create(law=law, **version)
    return law


REFORMED = {
    "publication_date": date(2024, 4, 1),
    "dof_url": PDF,
    "change_summary": "Texto consolidado. Última reforma DOF 01-04-2024.",
}


@patch(TODAY, return_value=date(2027, 1, 2))
class TestTheLine:
    def test_everything_known(self, _today):
        assert unofficial_notice(make_law(REFORMED)) == (
            f"Este no es el texto oficial. Fuente: {PDF}. "
            "Última reforma: 1 de abril de 2024. Estado: vigente. "
            "Descargado de tezca.mx el 2 de enero de 2027."
        )

    def test_nothing_known(self, _today):
        law = make_law({"publication_date": UNKNOWN_PUBLICATION_DATE}, status="unknown")
        assert unofficial_notice(law) == (
            "Este no es el texto oficial. Fuente: no registrada. Fecha: sin dato. "
            "Estado: sin dato. Descargado de tezca.mx el 2 de enero de 2027."
        )

    def test_a_law_with_no_version(self, _today):
        assert "Fuente: no registrada. Fecha: sin dato." in unofficial_notice(
            make_law()
        )

    def test_a_date_that_is_not_of_a_reform(self, _today):
        law = make_law({**REFORMED, "publication_date": date(1960, 1, 24)})
        assert "Publicación: 24 de enero de 1960." in unofficial_notice(law)

    def test_the_source_of_the_law_when_the_version_has_none(self, _today):
        law = make_law(
            {"publication_date": date(1960, 1, 24)}, source_url="https://example.mx/1"
        )
        assert "Fuente: https://example.mx/1." in unofficial_notice(law)


class TestEveryFormatCarriesIt:
    @pytest.fixture(autouse=True)
    def _as_a_member(self):
        from apps.api.middleware.janua_auth import JanuaUser

        user = JanuaUser({"sub": "u1", "tier": "madfam"})
        user.tier = "madfam"
        hits = {"hits": {"hits": [{"_source": {"article": "1", "text": "Uno."}}]}}
        with patch(AUTH, return_value=(user, "t")), patch.object(
            export_views, "es_client"
        ) as es:
            es.ping.return_value = True
            es.search.return_value = hits
            self.law = make_law(REFORMED)
            self.notice = unofficial_notice(self.law)
            yield

    def _get(self, fmt):
        response = APIClient().get(reverse(f"law-export-{fmt}", args=["l_1"]))
        assert response.status_code == 200, response.content[:200]
        return response.content

    def test_text(self):
        text = self._get("txt").decode()
        assert text.index(self.notice) < text.index("Uno.")
        # The line says both: a second date beside it would read as another fact.
        assert "Publicado:" not in text

    def test_json(self):
        assert json.loads(self._get("json"))["meta"]["notice"] == self.notice

    def test_pdf(self):
        with patch.object(export_views, "_has_weasyprint", True), patch.object(
            export_views, "WeasyHTML", create=True
        ) as weasy:
            weasy.return_value.write_pdf.return_value = b"%PDF"
            self._get("pdf")
        html = weasy.call_args.kwargs["string"]
        assert self.notice.replace("&", "&amp;") in html
        assert html.index("Este no es el texto oficial") < html.index("Uno.")

    def test_latex(self):
        pytest.importorskip("jinja2")
        tex = self._get("latex").decode()
        assert tex.index("Este no es el texto oficial") < tex.index("Uno.")
        assert r"L\_1\&2.pdf" in tex

    def test_word(self):
        docx = pytest.importorskip("docx")
        doc = docx.Document(io.BytesIO(self._get("docx")))
        assert self.notice in [p.text for p in doc.paragraphs]

    def test_epub(self):
        pytest.importorskip("ebooklib")
        with zipfile.ZipFile(io.BytesIO(self._get("epub"))) as book:
            cover = next(n for n in book.namelist() if n.endswith("cover.xhtml"))
            assert "Este no es el texto oficial" in book.read(cover).decode()


class TestTheStateOfALaw:
    """Ids like ``12_nl_51697`` start with a number, and the page said «12»."""

    @pytest.mark.parametrize(
        "official_id, state, shown",
        [
            ("12_nl_1", "Guerrero", "Guerrero"),
            ("12_nl_1", None, None),
            ("jalisco_1", None, "Jalisco"),
            ("nuevo_leon_1", "Nuevo León", "Nuevo León"),
        ],
    )
    def test_detail(self, official_id, state, shown):
        make_law(official_id=official_id, tier="state", state=state)
        with patch("apps.api.law_views.es_client", MagicMock()) as es:
            es.ping.return_value = False
            data = APIClient().get(reverse("law-detail", args=[official_id])).json()
        assert data["state"] == shown
