"""Contract tests: the Power Platform custom connector must match the real API."""
import json
from pathlib import Path

from openapi_spec_validator import validate

CONNECTOR = Path(__file__).resolve().parent.parent / "connector" / "eventflow.swagger.json"
METHODS = {"get", "post", "put", "patch", "delete"}


def load_connector():
    return json.loads(CONNECTOR.read_text(encoding="utf-8"))


def test_connector_is_valid_swagger_2():
    spec = load_connector()
    assert spec["swagger"] == "2.0"
    validate(spec)


def test_every_connector_operation_exists_in_the_api(tmp_path, monkeypatch):
    monkeypatch.setenv("EVENTFLOW_DB", str(tmp_path / "contract.db"))
    from app.main import app

    api_ops = {(p, m) for p, v in app.openapi()["paths"].items() for m in v}
    connector_ops = {(p, m) for p, v in load_connector()["paths"].items() for m in v if m in METHODS}
    missing = sorted(connector_ops - api_ops)
    assert not missing, f"Connector lists operations the API does not have: {missing}"


def test_connector_operations_have_ids_and_summaries():
    for path, item in load_connector()["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                assert op.get("operationId"), f"{method.upper()} {path} has no operationId"
                assert op.get("summary"), f"{method.upper()} {path} has no summary"
