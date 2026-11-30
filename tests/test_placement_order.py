from copy import deepcopy

import pytest

from print_yield.placement_order.contracts import StageInputError
from print_yield.placement_order.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "valued": [
        {
            "slot": "cream",
            "gain_per_100": 3714,
            "joint": 0.06518518518518518,
            "click_support": 10,
        },
        {
            "slot": "matte",
            "gain_per_100": 245,
            "joint": 0.02181818181818182,
            "click_support": 5,
        },
    ],
    "min_gain": 10,
    "impression_budget": 80,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_placement_order_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "decision") == "open-placement"
    assert value_at(data, "handoff.approved_slot") == "cream"
    assert value_at(data, "handoff.exposure_cap") == 80
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_zero_impressions_cannot_be_signed_even_at_zero_threshold(inputs):
    change = {"impression_budget": 0, "min_gain": 0}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "hold-placement"
    assert value_at(data, "handoff.exposure_cap") == 0
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_higher_required_profit_holds_launch(inputs):
    change = {"min_gain": 99999}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "hold-placement"
    assert value_at(data, "handoff.approved_slot") == None
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_offer_leaves_placement_blocked(inputs):
    change = {"valued": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "hold-placement"
    assert value_at(data, "offers") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_valued_is_a_contract_failure(inputs):
    inputs.pop("valued")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "placement_order"
    assert invalid.value.fields == [{"field": "valued", "kind": "missing"}]
    assert "valued" in schema()["required"]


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
