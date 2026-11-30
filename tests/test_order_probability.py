from copy import deepcopy

import pytest

from print_yield.order_probability.contracts import StageInputError
from print_yield.order_probability.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "click_funnel": [
        {
            "slot": "cream",
            "shown": 40,
            "taps": 10,
            "orders": 3,
            "ctr": 0.24444444444444444,
        },
        {
            "slot": "matte",
            "shown": 50,
            "taps": 5,
            "orders": 1,
            "ctr": 0.10909090909090909,
        },
    ],
    "prior": [1, 4],
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_order_probability_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "predicted.1.cvr") == 0.2
    assert value_at(data, "predicted.0.cold_clicks") == False
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_no_click_uses_prior_without_mistaking_exposure_for_click(inputs):
    change = {
        "click_funnel": [
            {"slot": "Q", "shown": 10, "taps": 0, "orders": 0, "ctr": 0.125}
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "predicted.0.cvr") == 0.2
    assert value_at(data, "predicted.0.joint") == 0.025
    assert value_at(data, "predicted.0.cold_clicks") == True
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_high_ctr_is_not_guaranteed_payment(inputs):
    change = {
        "click_funnel": [{"slot": "Q", "shown": 5, "taps": 5, "orders": 0, "ctr": 0.5}]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "predicted.0.cvr") == 0.1
    assert value_at(data, "predicted.0.joint") == 0.05
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_unseen_slot_has_no_prediction_row(inputs):
    change = {"click_funnel": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "predicted") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_click_funnel_is_a_contract_failure(inputs):
    inputs.pop("click_funnel")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "order_probability"
    assert invalid.value.fields == [{"field": "click_funnel", "kind": "missing"}]
    assert "click_funnel" in schema()["required"]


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
