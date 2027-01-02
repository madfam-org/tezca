"""Guards for what production needs to honour a paid plan.

- Without ``TEZCA_DEPLOYMENT=managed`` the API gives an Institutional plan the
  Academic limits (``get_effective_tier``).
- Without ``DHANAM_WEBHOOK_SECRET`` it answers every purchase notice 500.

Pure YAML reads: no Django, no cluster.
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "k8s" / "production" / "tezca-api-deployment.yaml"
ENCLII = ROOT / "deployment" / "enclii" / "tezca-api.yaml"


def _api_env() -> dict[str, dict]:
    deployment = next(d for d in yaml.safe_load_all(MANIFEST.read_text()) if d)
    containers = deployment["spec"]["template"]["spec"]["containers"]
    api = next(c for c in containers if c["name"] == "api")
    return {e["name"]: e for e in api["env"]}


def test_production_is_the_managed_platform() -> None:
    assert _api_env()["TEZCA_DEPLOYMENT"]["value"] == "managed"


def test_the_notice_secret_comes_from_a_secret_and_never_stops_the_api() -> None:
    entry = _api_env()["DHANAM_WEBHOOK_SECRET"]
    assert "value" not in entry
    assert entry["valueFrom"]["secretKeyRef"] == {
        "name": "tezca-secrets",
        "key": "DHANAM_WEBHOOK_SECRET",
        "optional": True,
    }


def test_the_enclii_spec_mirrors_both() -> None:
    env = {e["name"]: e for e in yaml.safe_load(ENCLII.read_text())["env"]}
    assert env["TEZCA_DEPLOYMENT"]["value"] == "managed"
    assert env["DHANAM_WEBHOOK_SECRET"]["secretRef"].startswith("tezca-secrets/")
