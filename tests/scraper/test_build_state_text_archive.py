"""People's identifiers in the state texts. Every identifier here is invented."""

import json
import zipfile

import pytest

from scripts.scraping import build_state_text_archive as archive


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("con RFC PEGJ800101AB1, vecino", "con RFC [RFC omitido], vecino"),
        ("RFC: PEGJ-800101-AB1.", "RFC: [RFC omitido]."),
        ("PEGJ 800101 AB1", "[RFC omitido]"),
        ("pegj800101ab1", "[RFC omitido]"),
        ("PEGJ800101", "[RFC omitido]"),
        ("CURP PEGJ800101HMCRRN09;", "CURP [CURP omitida];"),
        ("PRGRJN80010115H400", "[clave de elector omitida]"),
        ("NSS 12345678901", "NSS [NSS omitido]"),
        ("Seguro Social 12-34-56-7890-1", "Seguro Social [NSS omitido]"),
        ("Cartilla Militar C-1234567", "Cartilla Militar [cartilla militar omitida]"),
    ],
)
def test_a_persons_identifier_becomes_a_note(before, after):
    assert archive.hide_identifiers(before)[0] == after
    assert archive.only_identifiers_changed(before, after)


@pytest.mark.parametrize(
    "text",
    [
        "la empresa ABC800101AB1",  # a company: three letters
        "XAXX010101000 y XEXX010101000",  # the SAT's generic ones
        "expediente 12345678901",  # eleven digits without the label
        "Decreto 800101 del 1 de enero de 1980",
        "Artículo 27-Bis, fracción XIV",
    ],
)
def test_everything_else_stays(text):
    assert archive.hide_identifiers(text) == (text, {})


def test_a_text_that_lost_more_is_refused():
    before = "Se nombra a la persona con RFC PEGJ800101AB1 como titular."
    assert not archive.only_identifiers_changed(before, "Se nombra [RFC omitido].")


def test_build(tmp_path):
    texts = {"17_nl_1": "RFC PEGJ800101AB1\r\n", "17_nl_2": "Decreto.\n"}
    lines = [{"id": i, "status": "ok"} for i in texts]
    lines += [{"id": "17_nl_3", "status": "title_only"}]
    for law_id, text in texts.items():
        (tmp_path / f"{law_id}.txt").write_bytes(text.encode())
    (tmp_path / "manifest.jsonl").write_text("\n".join(map(json.dumps, lines)))

    target = tmp_path / "texts.zip"
    law_ids, hidden = archive.build({"17_nl_1", "17_nl_3"}, tmp_path, target)

    assert law_ids == ["17_nl_1"]
    assert hidden == {"17_nl_1": {"[RFC omitido]": 1}}
    with zipfile.ZipFile(target) as result:
        assert result.read("17_nl_1.txt") == b"RFC [RFC omitido]\r\n"
