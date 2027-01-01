"""``load_law_texts`` gives a text to laws that serve a name and no articles."""

import importlib
import io
import re
import sys
import zipfile
from datetime import date
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management import commands
from apps.api.models import CrossReference, Law, LawVersion
from apps.api.storage import LocalStorageBackend

pytestmark = pytest.mark.django_db

ARCHIVE = "ops-staging/state-texts.zip"
DECREE = (
    "DECRETO\n\n"
    + "Considerando que es de interés público. " * 50
    + "\n\nARTÍCULO PRIMERO.- Se crea el Instituto.\n\nTRANSITORIOS\n\n"
    "PRIMERO.- Entrará en vigor al día siguiente."
)
REGULATION = "REGLAMENTO ESCOLAR\n\n" + "\n\n".join(
    f"Artículo {n}.- {'Según el artículo 5 de la Ley de Amparo. ' * 4}"
    for n in range(1, 6)
)
TEXTS = {
    "17_nl_1": DECREE,
    "23_nl_2": REGULATION,
    "22_nl_3": "ACUERDO DEL CONSEJO, PUBLICADO EL 6 DE SEPTIEMBRE DE 2018. " * 3,
    "15_4": DECREE,
    "99_nl_5": DECREE,
}


class FakeES:
    """The index as ``{_id: source}``, with the queries the two commands make."""

    def __init__(self):
        self.docs, self.fail = {}, False

    def _matching(self, query):
        query = query.get("bool", {"filter": [query]})
        return [
            key
            for key, doc in self.docs.items()
            if all(self._is(key, doc, condition) for condition in query["filter"])
            and not any(
                self._is(key, doc, condition) for condition in query.get("must_not", [])
            )
        ]

    @staticmethod
    def _is(key, doc, condition):
        if "ids" in condition:
            return key in condition["ids"]["values"]
        ((kind, test),) = condition.items()
        ((field, value),) = test.items()
        if kind == "regexp":
            return bool(re.fullmatch(value, doc.get(field, "")))
        return doc.get(field) == value

    def count(self, index, query):
        return {"count": len(self._matching(query))}

    def search(self, index, query, source, size):
        found = self._matching(query)[:size]
        return {"hits": {"hits": [{"_source": self.docs[key]} for key in found]}}

    def delete_by_query(self, index, query, **_):
        found = self._matching(query)
        for key in found:
            del self.docs[key]
        return {"deleted": len(found)}

    def bulk(self, _es, actions):
        if self.fail:
            raise ConnectionError("index is down")
        self.docs.update(
            {a["_id"]: a["_source"] for a in actions if a["_index"] == "articles"}
        )

    def articles(self, law_id):
        return {
            doc["article"]: doc["text"]
            for doc in self.docs.values()
            if doc["law_id"] == law_id
        }


@pytest.fixture
def storage(tmp_path):
    return LocalStorageBackend(tmp_path)


@pytest.fixture
def loader(monkeypatch):
    """The real command on the real ``index_laws``, for one test.

    ``tests/pipeline/test_index_laws.py`` imports ``index_laws`` under a mocked
    Django and leaves that module loaded. Importing either command at the top of
    this file would hand that test the real one, as it is collected later.
    """
    for name in ("index_laws", "load_law_texts"):
        path = f"{commands.__name__}.{name}"
        if path in sys.modules:
            monkeypatch.setattr(commands, name, sys.modules[path])
            monkeypatch.delitem(sys.modules, path)
    importlib.import_module(f"{commands.__name__}.index_laws")
    return importlib.import_module(f"{commands.__name__}.load_law_texts")


@pytest.fixture
def es(storage, monkeypatch, loader):
    fake = FakeES()
    fake.docs["15_4-7"] = {"law_id": "15_4", "article": "7", "text": "Séptimo"}

    def read(path):
        key = path.removeprefix("data/")
        return storage.get(key).decode() if storage.exists(key) else None

    monkeypatch.setattr(loader, "es_client", fake)
    monkeypatch.setattr(loader, "get_storage_backend", lambda: storage)
    monkeypatch.setattr(loader.index_laws, "read_data_content", read)
    with patch.object(loader.index_laws.helpers, "bulk", fake.bulk):
        yield fake


@pytest.fixture(autouse=True)
def corpus(storage):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for law_id, text in TEXTS.items():
            archive.writestr(f"{law_id}.txt", text)
        archive.writestr("manifest.jsonl", "{}")
    storage.put(ARCHIVE, buffer.getvalue())
    for law_id in list(TEXTS)[:4]:
        law = Law.objects.create(official_id=law_id, name=f"Ley {law_id}", tier="state")
        LawVersion.objects.create(
            law=law,
            publication_date=date(2023, 1, 1),
            xml_file_path=f"state_laws/x/akn/{law_id}-v2.xml",
        )


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setenv("LOCAL_LEGAL_DATA_OPS", "yes")


def run(**options):
    out = io.StringIO()
    call_command(
        "load_law_texts", archive=ARCHIVE, stdout=out, stderr=io.StringIO(), **options
    )
    return out.getvalue()


def path_of(law_id):
    return LawVersion.objects.get(law__official_id=law_id).xml_file_path


def state(storage, es):
    return (
        sorted(storage.list_keys()),
        sorted(es.docs),
        list(LawVersion.objects.values_list("xml_file_path", flat=True)),
        CrossReference.objects.count(),
    )


def test_dry_run_reports_and_writes_nothing(storage, es):
    before = state(storage, es)

    out = run()

    assert state(storage, es) == before
    assert "Dry run: nothing was written." in out
    assert "      1 whole text" in out and "      1 with articles" in out
    assert "22_nl_3: not a full text: The source holds only the title" in out
    assert "15_4: has articles, left as it is" in out
    assert "99_nl_5: not in the database" in out


def test_apply_needs_the_guard_variable(storage, es, monkeypatch):
    monkeypatch.delenv("LOCAL_LEGAL_DATA_OPS", raising=False)
    before = state(storage, es)

    with pytest.raises(CommandError, match="LOCAL_LEGAL_DATA_OPS"):
        run(apply=True)

    assert state(storage, es) == before


def test_apply_serves_the_whole_text_or_the_articles(storage, es, allowed):
    es.docs["17_nl_1-T-1"] = {
        "law_id": "17_nl_1",
        "article": "T-1",
        "is_transitorio": True,
        "text": "Entrará en vigor",
    }

    run(apply=True)

    served = es.articles("17_nl_1")
    assert (
        list(served) == ["full_text"] and "Se crea el Instituto" in served["full_text"]
    )
    assert list(es.articles("23_nl_2")) == ["1", "2", "3", "4", "5"]
    assert path_of("17_nl_1") == "data/state_laws/full_text/17_nl_1.txt"
    assert path_of("23_nl_2") == "data/state_laws/full_text/23_nl_2.xml"
    assert CrossReference.objects.filter(source_law_slug="23_nl_2").exists()


def test_apply_leaves_the_other_laws_alone(storage, es, allowed):
    run(apply=True)

    assert es.articles("15_4") == {"7": "Séptimo"}
    assert es.articles("22_nl_3") == {}
    for law_id in ("15_4", "22_nl_3"):
        assert path_of(law_id) == f"state_laws/x/akn/{law_id}-v2.xml"


def test_no_webhook_is_sent(storage, es, allowed):
    with patch("apps.api.webhooks.dispatch_webhook_event") as dispatched:
        run(apply=True)

    assert path_of("17_nl_1").endswith("17_nl_1.txt")
    dispatched.assert_not_called()


def test_a_second_run_goes_on_and_keeps_the_way_back(storage, es, allowed):
    run(apply=True, limit=2)  # 15_4 and 17_nl_1
    out = run(apply=True)

    assert "      1 already loaded" in out and "      1 with articles" in out
    previous = storage.get("state_laws/full_text/17_nl_1.previous").decode()
    assert previous == "state_laws/x/akn/17_nl_1-v2.xml"


def test_a_law_the_index_refuses_is_loaded_by_the_next_run(storage, es, allowed):
    es.fail = True
    with pytest.raises(CommandError, match="2 laws failed"):
        run(apply=True)
    assert path_of("17_nl_1") == "state_laws/x/akn/17_nl_1-v2.xml"
    assert not CrossReference.objects.exists()

    es.fail = False
    run(apply=True)

    assert list(es.articles("17_nl_1")) == ["full_text"]


def test_undo_puts_back_what_was_there(storage, es, allowed):
    run(apply=True)
    paths = {i: path_of(i) for i in ("17_nl_1", "23_nl_2")}

    assert "      2 to put back" in run(undo=True)
    assert {i: path_of(i) for i in paths} == paths

    run(undo=True, apply=True)

    for law_id in paths:
        assert path_of(law_id) == f"state_laws/x/akn/{law_id}-v2.xml"
        assert es.articles(law_id) == {}
    assert es.articles("15_4") == {"7": "Séptimo"}


def test_one_law(storage, es, allowed):
    run(apply=True, law_id="17_nl_1")

    assert es.articles("23_nl_2") == {}
    with pytest.raises(CommandError, match="no text for that"):
        run(law_id="nope")


def show(es, law_id, **entries):
    """What the index of February 2026 has: no ``is_transitorio`` on anything."""
    for article, text in entries.items():
        es.docs[f"{law_id}-{article}"] = {
            "law_id": law_id,
            "article": article,
            "text": text,
        }


def test_the_whole_text_takes_the_place_of_unmarked_transitorios(es, allowed):
    show(es, "17_nl_1", PRIMERO="Entrará en vigor al día siguiente.")

    run(apply=True)

    assert list(es.articles("17_nl_1")) == ["full_text"]


@pytest.mark.parametrize("number", ["7", "27-Bis", "1o"])
def test_one_numbered_article_is_enough_to_leave_a_law_alone(es, allowed, number):
    """Nuevo León's Penal Code: 452 articles, and some of them are missing."""
    entries = {"PRIMERO": "Entrará en vigor al día siguiente.", number: "Se crea"}
    show(es, "17_nl_1", **entries)

    out = run(apply=True)

    assert es.articles("17_nl_1") == entries
    assert "17_nl_1: has articles, left as it is" in out


def test_a_text_that_lacks_what_the_law_shows_does_not_replace_it(es, allowed):
    entries = {
        "PRIMERO": "Entrará en vigor al día siguiente.",
        "SEGUNDO": "Se abroga el decreto número veinte de la Legislatura anterior.",
    }
    show(es, "17_nl_1", **entries)

    out = run(apply=True)

    assert es.articles("17_nl_1") == entries
    assert "17_nl_1: shows another text, left as it is" in out
    assert path_of("17_nl_1") == "state_laws/x/akn/17_nl_1-v2.xml"


def test_articles_are_replaced_only_when_asked(storage, es, allowed):
    show(es, "23_nl_2", **{"1": "Uno", "2": "Dos"})

    run(apply=True, law_id="23_nl_2")
    assert list(es.articles("23_nl_2")) == ["1", "2"]

    run(apply=True, law_id="23_nl_2", replace_articles=True)
    assert list(es.articles("23_nl_2")) == ["1", "2", "3", "4", "5"]
