"""find_sibling_faults: which article's text does a number really show?"""

from apps.parsers.article_siblings import find_sibling_faults, is_suffixed

EXPECTED = {
    "7": "Todo proveedor está obligado a informar y respetar los precios, tarifas "
    "y garantías conforme a los cuales se hubiera ofrecido el bien.",
    "7-BIS": "El proveedor deberá informar de forma notoria y visible el monto "
    "total a pagar por los bienes, productos o servicios que ofrezca.",
    "76": "La Procuraduría promoverá ante la autoridad judicial, cuando vea "
    "amenazado el interés jurídico de los consumidores.",
    "76-BIS": "Las disposiciones del presente Capítulo aplican a las relaciones y "
    "transacciones entre proveedores y consumidores por medios electrónicos.",
    "76-BIS 1": "El proveedor que ofrezca, comercialice o venda bienes, productos "
    "o servicios utilizando medios electrónicos se guiará por la norma.",
    "143": "(Se deroga).",
}


def test_names_the_article_each_wrong_number_shows():
    """Production's LFPC of 2027-01-01, reduced."""
    served = {
        "7": "SÉPTIMO.- El monto de la multa a que se refiere el artículo 128 BIS.",
        "76": "- " + EXPECTED["76-BIS 1"],
        "143": "(Se deroga).\n\nTRANSITORIOS",
        "Séptimo": "Las erogaciones que se generen con motivo del Decreto.",
    }
    report = find_sibling_faults("lfpc", EXPECTED, served)

    assert report.sibling == [("76", "76-BIS 1")]
    assert report.foreign == [("7", "transitorio")]
    assert report.wrong_numbers == ["76", "7"]
    assert report.missing_suffixed == ["7-BIS", "76-BIS", "76-BIS 1"]
    assert report.no_suffix_served is True
    assert report.word_ids == ["Séptimo"]
    assert report.missing_plain == [] and report.unknown == []
    assert report.ok is False


def test_clean_law_is_ok_despite_notes_and_page_furniture():
    served = dict(EXPECTED)
    served["76"] += (
        "\nArtículo reformado DOF 04-02-2004\n31 de 119\n"
        "LEY FEDERAL DE PROTECCIÓN AL CONSUMIDOR\n"
        "CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN Última Reforma DOF "
        "12-12-2025\nSecretaría General\nSecretaría de Servicios Parlamentarios"
    )
    report = find_sibling_faults("lfpc", EXPECTED, served)
    assert report.ok is True
    assert report.no_suffix_served is False


def test_transitorio_under_a_number_the_law_prints_as_an_ordinal():
    """«Artículo 1o.» is served as ``1o``; the «Primero» transitorio took ``1``."""
    expected = {"1o": "Esta Ley es de orden público.", "2o": "Para los efectos."}
    served = dict(expected, **{"1": "Primero.- El presente Decreto entrará en vigor."})
    report = find_sibling_faults("x", expected, served)
    assert report.foreign == [("1", "transitorio")]


def test_text_of_no_known_article_is_reported_as_unknown():
    served = dict(EXPECTED, **{"76": "Un texto que no está en ninguna parte." * 4})
    report = find_sibling_faults("lfpc", EXPECTED, served)
    assert [aid for aid, _ in report.unknown] == ["76"]
    assert report.sibling == []


def test_ordinal_numbered_rules_are_not_stale_ids():
    """In Reglas de Operación «PRIMERA» is the numbering itself."""
    rules = {"PRIMERA": "Objeto.", "SEGUNDA": "Definiciones."}
    report = find_sibling_faults("jcf", rules, rules)
    assert report.ok is True and report.word_ids == []


def test_repealed_article_is_its_own_text_whatever_note_follows():
    """LIVA 37 and CFF 145-A, correct in the index, scored 0.08."""
    expected = {
        "37": "(Se deroga).\nÚltima Reforma DOF 12-11-2021\n47 de 128",
        "37-BIS": "El impuesto se pagará en la aduana correspondiente.",
    }
    served = dict(expected, **{"37": "(Se deroga)."})
    assert find_sibling_faults("liva", expected, served).ok is True
    # A repeal served for an article in force is still a fault.
    served = dict(expected, **{"37-BIS": "(Se deroga)."})
    assert find_sibling_faults("liva", expected, served).sibling == [("37-BIS", "37")]


def test_suffixed_ids():
    assert [is_suffixed(a) for a in ("27-A", "76-BIS 1", "228-b")] == [True] * 3
    assert [is_suffixed(a) for a in ("76", "1o", "T-3", "Primero")] == [False] * 4
