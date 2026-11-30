from copy import deepcopy

import pytest

from print_yield.job_margin.contracts import StageInputError
from print_yield.job_margin.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "predicted": [
        {
            "ctr": 0.24444444444444444,
            "orders": 3,
            "shown": 40,
            "slot": "cream",
            "taps": 10,
            "cvr": 0.26666666666666666,
            "joint": 0.06518518518518518,
            "cold_clicks": False,
        },
        {
            "ctr": 0.10909090909090909,
            "orders": 1,
            "shown": 50,
            "slot": "matte",
            "taps": 5,
            "cvr": 0.2,
            "joint": 0.02181818181818182,
            "cold_clicks": False,
        },
    ],
    "margin_cents": 800,
    "waste_cents": 15,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_job_margin_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "valued.0.slot") == "cream"
    assert value_at(data, "valued.1.slot") == "matte"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_negative_margin_is_floored_without_optimism(inputs):
    change = {"waste_cents": 100}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "valued.0.gain_per_100") == -4786
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_zero_margin_exposes_spend(inputs):
    change = {"margin_cents": 0}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "valued.0.gain_per_100") == -1500
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_predictions_produce_no_valuations(inputs):
    change = {"predicted": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "valued") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_predicted_is_a_contract_failure(inputs):
    inputs.pop("predicted")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "job_margin"
    assert invalid.value.fields == [{"field": "predicted", "kind": "missing"}]
    assert "predicted" in schema()["required"]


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
