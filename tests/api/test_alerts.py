"""Messages about the laws a person follows (ruling TZS-5, words F1 to F4)."""

from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from apps.api.alerts import MASS_LOAD, notify_changes, notify_corrections
from apps.api.law_dates import UNKNOWN_PUBLICATION_DATE
from apps.api.models import Law, LawVersion, Notification, UserAlert
from apps.api.tasks import notify_followers

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def switched_on(settings):
    settings.LAW_ALERTS_ENABLED = True


def make_law(law_id, name=None, new=False, **fields):
    law = Law.objects.create(official_id=law_id, name=name or law_id, **fields)
    LawVersion.objects.create(law=law, publication_date=date(2020, 1, 1))
    if not new:
        before = timezone.now() - timedelta(days=30)
        Law.objects.filter(pk=law.pk).update(created_at=before)
        law.versions.update(created_at=before)
    return law


def reform(law, day=date(2026, 11, 27)):
    return LawVersion.objects.create(law=law, publication_date=day)


def follow(person, law_id="", kind="law_updated", **fields):
    return UserAlert.objects.create(
        janua_user_id=person, law_id=law_id, alert_type=kind, **fields
    )


def titles(person="ana"):
    rows = Notification.objects.filter(janua_user_id=person).order_by("id")
    return list(rows.values_list("title", flat=True))


class TestOff:
    def test_the_default_is_off(self):
        source = (settings.BASE_DIR / "apps/indigo/settings.py").read_text()
        assert 'os.environ.get("LAW_ALERTS_ENABLED", "false")' in source

    def test_counts_and_writes_nothing(self, settings):
        settings.LAW_ALERTS_ENABLED = False
        law = make_law("lisr")
        follow("ana", "lisr")
        reform(law)
        assert notify_changes() == {"enabled": False, "laws": 1, "messages": 1}
        assert notify_corrections(["lisr"])["messages"] == 1
        assert notify_followers()["enabled"] is False
        assert not Notification.objects.exists()


class TestNewVersion:
    def test_in_both_languages_with_its_link(self):
        reform(make_law("lisr", "Ley del Impuesto sobre la Renta"))
        follow("ana", "lisr")
        follow("luis", "cpeum")
        assert notify_changes()["messages"] == 1
        row = Notification.objects.get()
        assert (row.janua_user_id, row.link, row.body) == ("ana", "/leyes/lisr", "")
        assert row.title == (
            "Ley del Impuesto sobre la Renta: hay una nueva versión, "
            "publicada el 27 de noviembre de 2026."
        )
        assert row.title_en == (
            "Ley del Impuesto sobre la Renta: there is a new version, "
            "published on November 27, 2026."
        )

    def test_once_per_person_and_law_even_if_it_runs_twice(self):
        reform(make_law("lisr"))
        follow("ana", "lisr")
        follow("ana", "lisr", kind="new_version")
        assert notify_changes()["messages"] == 1
        assert notify_changes()["messages"] == 0

    def test_an_old_text_that_arrives_late_is_not_a_new_version(self):
        reform(make_law("lisr"), day=date(1990, 1, 1))
        follow("ana", "lisr")
        assert notify_changes()["messages"] == 0

    def test_a_date_that_is_not_known_is_not_told(self):
        reform(make_law("x_1", "Ley"), day=UNKNOWN_PUBLICATION_DATE)
        follow("ana", "x_1")
        notify_changes()
        assert titles() == ["Ley: hay una nueva versión."]

    def test_a_long_name_does_not_cut_the_sentence(self):
        reform(make_law("x_1", "Ley " * 400))
        follow("ana", "x_1")
        notify_changes()
        assert titles()[0].endswith("publicada el 27 de noviembre de 2026.")
        assert len(titles()[0]) <= 200

    def test_an_alert_that_was_ended_gets_nothing(self):
        reform(make_law("lisr"))
        follow("ana", "lisr", is_active=False)
        assert notify_changes()["messages"] == 0


class TestTheDailyTask:
    def run_at(self, moment):
        with patch("apps.api.tasks.timezone.now", return_value=moment):
            return notify_followers()["messages"]

    def test_two_runs_neither_overlap_nor_leave_seconds_out(self):
        law = make_law("lisr")
        follow("ana", "lisr")
        nine = timezone.now().replace(minute=0, second=0, microsecond=0)
        version = reform(law)
        late = nine + timedelta(seconds=2)
        LawVersion.objects.filter(pk=version.pk).update(
            created_at=nine + timedelta(seconds=1)
        )
        assert self.run_at(late) == 0
        assert self.run_at(late + timedelta(days=1)) == 1
        assert self.run_at(late + timedelta(days=2)) == 0


class TestSeveralInOneDay:
    def test_three_go_one_by_one_and_four_in_one_message(self):
        for n in range(4):
            reform(make_law(f"l{n}", f"Ley {n}"))
            follow("ana", f"l{n}")
            if n:
                follow("luis", f"l{n}")
        notify_changes()
        assert titles("ana") == ["4 leyes que sigues cambiaron hoy."]
        assert len(titles("luis")) == 3
        row = Notification.objects.get(janua_user_id="ana")
        assert row.title_en == "4 laws you follow changed today."
        assert row.body == "Ley 0 · Ley 1 · Ley 2 · Ley 3"


class TestNewLaw:
    def test_in_a_subject_or_a_state(self):
        make_law("j_1", "Ley de Aguas", new=True, state="Jalisco", category="ley")
        make_law("f_1", "Ley de Salarios", new=True, category="labor")
        follow("ana", kind="new_law", state="jalisco")
        follow("luis", kind="new_law", category="laboral")
        follow("eva", kind="new_law", category="laboral", state="Jalisco")
        # Not a subject and not a state: there are no words for it.
        follow("leo", kind="new_law")
        notify_changes()
        assert titles("ana") == ["Ley nueva en Jalisco: Ley de Aguas."]
        assert titles("luis") == ["Ley nueva en Laboral: Ley de Salarios."]
        assert titles("eva") == titles("leo") == []
        english = Notification.objects.get(janua_user_id="luis").title_en
        assert english == "New law in Labor: Ley de Salarios."

    def test_reads_the_subject_as_the_filter_of_the_site(self):
        make_law("f_2", "Ley Dos", new=True, category="fiscal")
        follow("ana", kind="new_law", category="fiscal")
        notify_changes()
        row = Notification.objects.get()
        assert row.title == "Ley nueva en Fiscal: Ley Dos."
        assert row.title_en == "New law in Tax: Ley Dos."

    def test_its_first_version_is_not_told_as_a_new_one(self):
        make_law("f_1", new=True)
        follow("ana", "f_1")
        assert notify_changes()["messages"] == 0


class TestCorrection:
    def test_only_when_somebody_says_so(self):
        law = make_law("lisr", "Ley del ISR")
        law.versions.get().save()
        follow("ana", "lisr")
        assert notify_changes()["messages"] == 0
        out = StringIO()
        call_command("notify_followers", "--corrected", "lisr", stdout=out)
        assert "'messages': 1" in out.getvalue()
        assert titles() == [
            "Ley del ISR: corregimos el texto que mostramos. La ley no cambió."
        ]


class TestMassLoad:
    def test_tells_nobody_unless_asked(self):
        for n in range(MASS_LOAD + 1):
            reform(make_law(f"l{n}"))
        follow("ana", "l0")
        result = notify_changes()
        assert (result["messages"], result["mass_load"]) == (0, True)
        call_command("notify_followers", "--even-if-many", stdout=StringIO())
        assert len(titles()) == 1

    def test_corrections_too(self):
        ids = [make_law(f"l{n}").official_id for n in range(MASS_LOAD + 1)]
        follow("ana", "l0")
        assert notify_corrections(ids)["messages"] == 0
        assert notify_corrections(ids, even_if_many=True)["messages"] == 1
