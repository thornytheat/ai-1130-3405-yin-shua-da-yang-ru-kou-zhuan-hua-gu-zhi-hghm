from copy import deepcopy

import pytest

from print_yield.print_impressions.contracts import StageInputError
from print_yield.print_impressions.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "events": [
        {"id": "P1", "slot": "cream", "day": 9, "seen": 40, "clicked": 10, "paid": 3},
        {"id": "P2", "slot": "matte", "day": 10, "seen": 50, "clicked": 5, "paid": 1},
        {"id": "P3", "slot": "cream", "day": 19, "seen": 20, "clicked": 6, "paid": 0},
    ],
    "as_of": 20,
    "settle_days": 3,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_print_impressions_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "matured.1.id") == "P2"
    assert value_at(data, "pending.0.recheck_on") == 22
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_unfinished_checkout_stays_out_of_denominators(inputs):
    change = {"as_of": 12}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "matured.0.id") == "P1"
    assert value_at(data, "pending.0.id") == "P2"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_mature_on_exact_day(inputs):
    change = {"as_of": 22}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "pending") == []
    assert value_at(data, "matured.2.id") == "P3"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_empty_export_is_not_a_negative_cohort(inputs):
    change = {"events": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "matured") == []
    assert value_at(data, "pending") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_events_is_a_contract_failure(inputs):
    inputs.pop("events")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "print_impressions"
    assert invalid.value.fields == [{"field": "events", "kind": "missing"}]
    assert "events" in schema()["required"]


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
