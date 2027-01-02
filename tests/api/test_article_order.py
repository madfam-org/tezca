"""The order of a law's articles, from their public ids.

The lists are runs of ids as the laws print them, taken from production on
2027-01-01; each test shuffles one and expects it back.
"""

import random

import pytest

from apps.api.article_order import article_sort_key

PRINTED = {
    "LIE: Ter before Quáter": "30 30-BIS 30-TER 30-QUATER 30-QUINQUIES 30-SEXIES 31",
    "LPI: the article before its Bis": "6o|7o|7-BIS|7-Bis 1|7-BIS 2|8o",
    "LACP: one Bis without a number": "4o|4-Bis|4-Bis 1|4-Bis 2|4-Bis 3|5o",
    "LIVA: letters, each with its Bis": "1o 1-A 1-A-BIS 1-B 1-C 2o 2-A",
    "CCom: numbers after a suffix": "1390|1390-Bis|1390-Bis 1|1390-Bis 2|1390-Bis 10"
    "|1390-Ter|1390-Ter 1|1390-Ter 2|1391",
    "LGS: a letter after the number": "77-bis 16|77-bis 16 A|77-bis 17|77-bis 35"
    "|77-bis 35 A|77-bis 35 B",
    "LFPCA and LFD: numbers of their own": "58 58-1 58-2 58-10 58-A 59 195-K"
    " 195-K-1 195-K-2 195-K-12 195-L",
    "CPF: the other Latin series": "199 199-Bis 199-Ter 199-Quáter 199-Quintus"
    " 199-Sextus 199-Septies 199-Octies 199-Nonies 199-Decies",
    "LAC: beyond ten": "78-Decies 78-Undecies 78-Duodecies 78-Terdecies"
    " 78-Quaterdecies 78-Quinquiesdecies 78-Sexiesdecies 78-Septdecies"
    " 78-Octodecies 78-Novodecies 79",
    "LGV: an accent printed by mistake": "84-Quinquies 84-Sexíes 84-Septies",
    "LGAMVLV: letters after the Latin suffixes": "34-Quaterdecies 34-A 34-B 35",
    "RMF: rule numbers": "2.6.1.1 2.7.1.1 2.7.1.2 2.7.1.10 2.7.7.1.1 11.1.1",
    "ñ between n and o": "129-N 129-Ñ 129-O",
    "a second article with the same number": "1 1-dup1 1-dup2 1-dup10 2",
    "provisions numbered with a word": "PRIMERO SEGUNDO TERCERO SÉPTIMO DÉCIMO",
    "an agreement of one article": "ÚNICO T-1 T-2",
    "transitory articles last, by block": "2 10 100 T-1 T-2 T-10 T-10-dup1 T-R2-1"
    " T-R2-2 T-R10-1 full_text",
}


@pytest.mark.parametrize("printed", PRINTED.values(), ids=PRINTED.keys())
def test_ids_sort_as_the_law_prints_them(printed):
    ordered = printed.split("|") if "|" in printed else printed.split()
    for seed in range(5):
        shuffled = random.Random(seed).sample(ordered, len(ordered))
        assert sorted(shuffled, key=article_sort_key) == ordered


def test_case_and_accents_do_not_change_the_place():
    ids = ["5-QUÁTER", "5-ter", "5-Bis", "5-quinquies"]
    assert sorted(ids, key=article_sort_key) == [
        "5-Bis",
        "5-ter",
        "5-QUÁTER",
        "5-quinquies",
    ]


def test_every_kind_of_id_can_be_compared_with_every_other():
    ids = ["", None, "full_text", "Glosario", "PRIMERA", "15-Bis\t15", "T-", "T-x"]
    ids += ["9-a", "191-Bis4", "3.13.7", "1o-dup1", "T-R2-1", "art. 5", "10-XYZ"]
    assert len(sorted(ids, key=article_sort_key)) == len(ids)
