"""The collector of state laws' source text, without the network."""

import pytest

from scripts.scraping import fetch_state_source_text as fetch

PAGE = """<TABLE><TR><TD class="td_titulo_gral">Decreto de <B>Creaci&oacute;n</B></TD></TR>
<TR><TD><TABLE><TR><TD>Estatus:</TD><TD>Abrogado</TD></TR></TABLE></TD></TR>
<TR><TD>Fecha de publicaci&oacute;n:</TD><TD>06/02/2019</TD></TR>
<TR><TD><A href="obtenerdoc.php?path=/Documentos/ESTADO/MORELOS/o86884.doc&amp;nombrearchivo=o 86884.doc">Ver</A></TD></TR></TABLE>"""
DECREE = "DECRETO\n\nARTÍCULO ÚNICO.- Se crea el Instituto.\n\n" + "Considerando. " * 20


def test_parse_page():
    assert fetch.parse_page(PAGE) == {
        "title": "Decreto de Creación",
        "law_status": "Abrogado",
        "publication_date": "06/02/2019",
        "download_url": fetch.BASE_URL
        + "obtenerdoc.php?path=/Documentos/ESTADO/MORELOS/o86884.doc"
        "&nombrearchivo=o%2086884.doc",
    }


def test_ids_give_the_archive_number():
    assert fetch.archive_number("17_nl_86884") == "86884"
    assert fetch.archive_number("27_22579") == "22579"
    assert fetch.archive_number("mun_cdmx_ley-ambiental") is None


@pytest.fixture
def site(monkeypatch):
    """The site as a dict of archive number to document; counts the requests."""
    documents, asked = {}, []

    def get(self, url):
        asked.append(url)
        if "fichaOrdenamiento2" in url:
            number = url.split("idArchivo=")[1].split("&")[0]
            return PAGE.replace("86884", number).encode("latin-1", "replace")
        number = url.rsplit("/o", 1)[1].split(".doc")[0]
        return documents[number]

    monkeypatch.setattr(fetch.Fetcher, "_get", get)
    monkeypatch.setenv("LOCAL_LEGAL_DATA_OPS", "yes")
    return documents, asked


def run(tmp_path, ids):
    wanted = tmp_path / "ids.txt"
    wanted.write_text("\n".join(ids))
    out = tmp_path / "out"
    code = fetch.main(
        ["--ids", str(wanted), "--out", str(out), "--min-free-mb", "0", "--delay", "0"]
    )
    return code, out, fetch.read_manifest(out / "manifest.jsonl")


def test_keeps_texts_and_says_what_is_missing(site, tmp_path):
    documents, _ = site
    documents.update(
        {
            "1": DECREE.encode(),
            "2": b"",
            "3": ("ACUERDO DEL CONSEJO " * 10).encode(),
            "4": None,
        }
    )

    code, out, manifest = run(tmp_path, ["17_nl_1", "17_nl_2", "22_nl_3", "22_nl_4"])

    assert code == 0
    assert {i: r["status"] for i, r in manifest.items()} == {
        "17_nl_1": "ok",
        "17_nl_2": "no_text",
        "22_nl_3": "title_only",
        "22_nl_4": "download_failed",
    }
    assert [p.name for p in out.glob("*.txt")] == ["17_nl_1.txt"]
    assert (out / "17_nl_1.txt").read_text(encoding="utf-8") == fetch.clean_text(DECREE)
    assert manifest["17_nl_1"]["law_status"] == "Abrogado"


def test_goes_on_where_it_stopped(site, tmp_path):
    documents, asked = site
    documents.update({"1": DECREE.encode(), "2": None})
    run(tmp_path, ["17_nl_1", "17_nl_2"])
    asked.clear()
    documents["2"] = DECREE.encode()

    _, out, manifest = run(tmp_path, ["17_nl_1", "17_nl_2"])

    assert len(asked) == 2  # only the one that failed
    assert manifest["17_nl_2"]["status"] == "ok"
    assert len((out / "manifest.jsonl").read_text().splitlines()) == 3


def test_needs_the_guard_variable(tmp_path, monkeypatch):
    monkeypatch.delenv("LOCAL_LEGAL_DATA_OPS", raising=False)
    with pytest.raises(SystemExit):
        run(tmp_path, ["17_nl_1"])


def test_refuses_many_connections(site, tmp_path):
    (tmp_path / "ids").write_text("17_nl_1")
    with pytest.raises(SystemExit):
        fetch.main(
            ["--ids", str(tmp_path / "ids"), "--out", str(tmp_path), "--workers", "8"]
        )
