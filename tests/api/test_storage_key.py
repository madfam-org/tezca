"""Storage keys for data paths, however the path was recorded.

Found on 2026-12-11 while re-indexing LIVA, CFF and LGSM: the ingestion
pipeline records a freshly written version's XML as ``/app/data/federal/...``.
From any pod other than the one that wrote it, that path was turned into the
key ``app/data/federal/...``, which does not exist, so ``index_laws`` reported
«File not found» and indexed nothing.
"""

from unittest.mock import MagicMock, patch

import pytest

from apps.api.utils.paths import _storage_key, data_exists, read_data_content

KEY = "federal/mx-fed-liva-v2.xml"


@pytest.mark.parametrize(
    "recorded",
    [
        "federal/mx-fed-liva-v2.xml",
        "data/federal/mx-fed-liva-v2.xml",
        "/app/data/federal/mx-fed-liva-v2.xml",
        "/Users/someone/labspace/tezca/data/federal/mx-fed-liva-v2.xml",
    ],
)
def test_every_recorded_shape_maps_to_the_same_key(recorded):
    assert _storage_key(recorded) == KEY


def test_a_key_that_merely_starts_with_app_is_left_alone():
    assert _storage_key("application_forms/a.xml") == "application_forms/a.xml"


def test_container_absolute_path_is_read_from_storage(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    storage = MagicMock()
    storage.get.return_value = "<akomaNtoso/>".encode("utf-8")
    with patch(
        "apps.api.utils.paths.resolve_data_path_or_none", return_value=None
    ), patch("apps.api.storage.get_storage_backend", return_value=storage):
        text = read_data_content("/app/data/federal/mx-fed-liva-v2.xml")
    storage.get.assert_called_once_with(KEY)
    assert text == "<akomaNtoso/>"


def test_container_absolute_path_exists_in_storage(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    storage = MagicMock()
    storage.exists.return_value = True
    with patch(
        "apps.api.utils.paths.resolve_data_path_or_none", return_value=None
    ), patch("apps.api.storage.get_storage_backend", return_value=storage):
        assert data_exists("/app/data/federal/mx-fed-liva-v2.xml") is True
    storage.exists.assert_called_once_with(KEY)
