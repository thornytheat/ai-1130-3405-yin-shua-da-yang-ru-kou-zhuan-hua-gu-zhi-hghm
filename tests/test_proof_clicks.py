from copy import deepcopy

import pytest

from print_yield.proof_clicks.contracts import StageInputError
from print_yield.proof_clicks.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "matured": [
        {"clicked": 10, "day": 9, "id": "P1", "paid": 3, "seen": 40, "slot": "cream"},
        {"clicked": 5, "day": 10, "id": "P2", "paid": 1, "seen": 50, "slot": "matte"},
    ],
    "prior": [1, 4],
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_proof_clicks_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "click_funnel.0.shown") == 40
    assert value_at(data, "click_funnel.0.taps") == 10
    assert value_at(data, "click_funnel.1.orders") == 1
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_empty_seen_bucket_remains_prior(inputs):
    change = {
        "matured": [
            {"id": "Q", "slot": "cream", "day": 4, "seen": 0, "clicked": 0, "paid": 0}
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "click_funnel.0.ctr") == 0.2
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_pool_counts_before_calculating_ctr(inputs):
    change = {
        "matured": [
            {"id": "A", "slot": "cream", "day": 4, "seen": 5, "clicked": 5, "paid": 0},
            {"id": "B", "slot": "cream", "day": 6, "seen": 95, "clicked": 0, "paid": 0},
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "click_funnel.0.shown") == 100
    assert value_at(data, "click_funnel.0.taps") == 5
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_empty_slot_rollup_is_empty(inputs):
    change = {"matured": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "click_funnel") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_matured_is_a_contract_failure(inputs):
    inputs.pop("matured")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "proof_clicks"
    assert invalid.value.fields == [{"field": "matured", "kind": "missing"}]
    assert "matured" in schema()["required"]


def test_reinspection_preserves_the_original_document(inputs):
    original = deepcopy(inputs)
    first = inspect(inputs)
    reordered = dict(reversed(tuple(inputs.items())))
    second = inspect({**reordered, "unrelated_document_reference": "R-extern"})
    assert first == second
    assert inputs == original
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64


def test_result_edits_do_not_contaminate_a_second_review(inputs):
    prior = inspect(inputs)
    expected = deepcopy(prior)
    prior["data"].clear()
    prior["observations"].clear()
    assert inspect(inputs) == expected
    assert set(expected["inputs"]) == inputs.keys()
