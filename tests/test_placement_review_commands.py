import io
import json

import pytest

from print_yield.cli import main
from print_yield.documents import read_file
from print_yield.placement_review.service import execute
from print_yield.workflow import WorkflowError, review
from conftest import value_at
from pathlib import Path


SAMPLE = Path(__file__).resolve().parents[1] / "sample_data" / "print_yield_review.json"


@pytest.fixture
def document():
    return read_file(SAMPLE)


def test_review_endpoint_returns_the_change_order(client, document):
    response = client.post("/api/review", json=document)
    assert response.status_code == 200
    body = response.json()
    assert body["completed"] is True
    assert value_at(body["result"], "decision") == "switch"
    assert value_at(body["result"], "close_slot") == "matte"
    assert value_at(body["result"], "open_slot") == "cream"
    assert value_at(body["result"], "exposure_to_use") == 30


def test_review_summary_matches_the_sealed_result(client, document):
    full = client.post("/api/review", json=document).json()
    summary = client.post("/api/review", json=document, params={"summary": True}).json()
    assert set(summary) == {"completed", "result", "receipt_sha256"}
    assert summary["result"] == full["result"]


def test_review_receipt_can_be_verified_against_its_source(client, document):
    receipt = client.post("/api/review", json=document).json()
    confirm = client.post("/api/verify", json={"receipt": receipt, "source": document})
    assert confirm.status_code == 200
    assert confirm.json()["valid"] is True


def test_review_rejects_an_undeclared_field(client, document):
    document["decision"] = "signed-off"
    response = client.post("/api/review", json=document)
    assert response.status_code == 422
    assert response.json()["detail"]["fields"] == [
        {"field": "decision", "kind": "unexpected"}
    ]


def test_review_rejects_a_document_missing_its_current_slot(client, document):
    document.pop("current_slot")
    response = client.post("/api/review", json=document)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_DOCUMENT"


def test_review_stage_routes_are_registered(client, document):
    assert client.get("/api/placement_review/schema").status_code == 200
    inspection = client.post("/api/placement_review/inspect", json={"values": document})
    assert inspection.status_code == 200
    assert inspection.json()["stage"] == "placement_review"
    assert inspection.json()["observations"]["decision"] == "switch"


def test_review_stage_inspect_reports_bad_input(client):
    response = client.post("/api/placement_review/inspect", json={"values": {}})
    assert response.status_code == 422
    assert response.json()["detail"]["stage"] == "placement_review"


def test_cli_review_reads_a_file_and_prints_the_order(document, capsys):
    status = main(["review-placement", "--input", str(SAMPLE)])
    assert status == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["result"] == execute(document)
    assert printed["completed"] is True


def test_cli_review_reads_stdin(document, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(document)))
    status = main(["review-placement", "--input", "-", "--summary"])
    assert status == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["result"]["decision"] == "switch"


def test_review_workflow_reports_missing_fields(document):
    document.pop("review_on")
    with pytest.raises(WorkflowError) as problem:
        review(document)
    assert problem.value.fields == [{"field": "review_on", "kind": "missing"}]
