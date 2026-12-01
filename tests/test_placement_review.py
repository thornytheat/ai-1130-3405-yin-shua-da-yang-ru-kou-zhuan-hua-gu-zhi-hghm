from copy import deepcopy

import pytest

from print_yield.placement_review.contracts import StageInputError
from print_yield.placement_review.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "review_on": 22,
    "current_slot": "matte",
    "invested_impressions": 50,
    "impression_budget": 80,
    "settle_days": 3,
    "prior": [1, 4],
    "margin_cents": 800,
    "waste_cents": 15,
    "min_gain": 200,
    "events": [
        {"id": "P1", "slot": "cream", "day": 9, "seen": 40, "clicked": 10, "paid": 3, "reported_on": 12},
        {"id": "P2", "slot": "matte", "day": 10, "seen": 50, "clicked": 5, "paid": 1, "reported_on": 13},
        {"id": "P3", "slot": "cream", "day": 19, "seen": 20, "clicked": 6, "paid": 0, "reported_on": 22},
        {"id": "P4", "slot": "matte", "day": 21, "seen": 15, "clicked": 2, "paid": 0, "reported_on": 24},
        {"id": "P5", "slot": "cream", "day": 8, "seen": 10, "clicked": 4, "paid": 2, "reported_on": 30},
    ],
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_review_switches_away_from_a_slot_below_the_open_threshold(inputs):
    data = execute(inputs)
    assert data["decision"] == "switch"
    assert data["reason"] == "current-below-threshold"
    assert data["close_slot"] == "matte"
    assert data["open_slot"] == "cream"
    assert data["keep_current"] is False
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]["below_threshold_closed"] is True


def test_review_only_reissues_the_batch_remainder(inputs):
    data = execute(inputs)
    assert data["remaining_impressions"] == 30
    assert data["exposure_to_use"] == 30
    assert data["unallocated_impressions"] == 0
    assert data["invested_impressions"] == 50
    assert data["exposure_to_use"] + data["invested_impressions"] <= data["impression_budget"]


def test_late_backfill_is_excluded_until_the_review_day(inputs):
    data = execute(inputs)
    counted = data["evidence"]["counted_ids"]
    assert counted == ["P1", "P2", "P3"]
    pending = {row["id"]: row for row in data["evidence"]["pending"]}
    assert pending["P5"]["reason"] == "backfill-after-review"
    assert pending["P4"]["reason"] == "awaiting-payment-window"
    assert data["evidence"]["excluded_impressions"] == 25


def test_pending_samples_never_enter_the_denominators(inputs):
    data = execute(inputs)
    assert value_at(data, "slots.cream.shown") == 60
    assert value_at(data, "slots.matte.shown") == 50


def test_review_day_that_catches_up_on_backfill_counts_the_sample(inputs):
    inputs["review_on"] = 30
    inputs["events"] = [
        event for event in inputs["events"] if event["id"] in {"P1", "P2", "P3", "P5"}
    ]
    data = execute(inputs)
    assert "P5" in data["evidence"]["counted_ids"]
    assert value_at(data, "slots.cream.shown") == 70


def test_unreported_sample_is_never_counted_early(inputs):
    inputs["review_on"] = 30
    for event in inputs["events"]:
        if event["id"] == "P5":
            event.pop("reported_on")
    data = execute(inputs)
    pending = {row["id"]: row for row in data["evidence"]["pending"]}
    assert pending["P5"]["reason"] == "awaiting-backfill"
    assert "P5" not in data["evidence"]["counted_ids"]


def test_rerunning_the_same_batch_applies_the_result_once(inputs):
    first = execute(inputs)
    replay = deepcopy(inputs)
    replay["applied_batches"] = [first["batch_ref"]]
    second = execute(replay)
    assert second["decision"] == "already-applied"
    assert second["first_application"] is False
    assert second["replay_of_decision"] == "switch"
    assert second["exposure_to_use"] == 0
    assert second["unallocated_impressions"] == second["remaining_impressions"]


def test_a_later_review_that_adds_backfill_is_a_new_batch(inputs):
    first = execute(inputs)
    later = deepcopy(inputs)
    later["review_on"] = 30
    later["applied_batches"] = [first["batch_ref"]]
    second = execute(later)
    assert second["first_application"] is True
    assert second["batch_ref"] != first["batch_ref"]
    assert "P5" in second["evidence"]["counted_ids"]


def test_early_switch_is_offered_but_held_by_default(inputs):
    inputs["events"] = [
        event for event in inputs["events"] if event["slot"] == "cream"
    ] + [{"id": "M1", "slot": "matte", "day": 21, "seen": 12, "clicked": 2, "paid": 0, "reported_on": 23}]
    data = execute(inputs)
    assert data["current_has_evidence"] is False
    assert data["decision"] == "retain"
    assert data["reason"] == "awaiting-current-maturity"
    assert data["early_switch_available"] is True
    assert data["early_switch_risk"] == "partial-evidence-production-reversion"
    assert data["exposure_to_use"] == 0


def test_early_switch_can_be_requested_explicitly(inputs):
    inputs["events"] = [
        event for event in inputs["events"] if event["slot"] == "cream"
    ] + [{"id": "M1", "slot": "matte", "day": 21, "seen": 12, "clicked": 2, "paid": 0, "reported_on": 23}]
    inputs["allow_early_switch"] = True
    data = execute(inputs)
    assert data["decision"] == "switch"
    assert data["reason"] == "early-switch-requested"
    assert data["open_slot"] == "cream"


def test_no_replaceable_exposure_retires_without_reissuing(inputs):
    inputs["margin_cents"] = 100
    data = execute(inputs)
    assert data["decision"] == "retire"
    assert data["close_slot"] == "matte"
    assert data["open_slot"] is None
    assert data["exposure_to_use"] == 0


def test_exhausted_batch_issues_no_change_instruction(inputs):
    inputs["invested_impressions"] = 80
    data = execute(inputs)
    assert data["remaining_impressions"] == 0
    assert data["reason"] == "batch-exhausted"
    assert data["close_slot"] is None
    assert data["open_slot"] == "matte"
    assert data["exposure_to_use"] == 0


def test_threshold_verdict_does_not_drift_as_more_is_invested(inputs):
    # 同一份到期证据：余量只剩 5 次时，matte 的整批预期仍是 196，判定依旧跌破 200。
    inputs["invested_impressions"] = 75
    data = execute(inputs)
    assert data["slots"]["matte"]["expected_batch_cents"] == 196
    assert data["current_clears_threshold"] is False
    assert data["decision"] == "switch"
    assert data["exposure_to_use"] == 5


def test_review_verdict_matches_the_open_order_on_the_same_evidence(inputs):
    # 用同一份成熟样本直接跑开放单，matte 不应被开放，cream 应被开放。
    from print_yield.placement_order.service import execute as place
    from print_yield.job_margin.service import execute as value
    from print_yield.order_probability.service import execute as predict
    from print_yield.proof_clicks.service import execute as click

    counted = [event for event in inputs["events"] if event["id"] in {"P1", "P2", "P3"}]
    counted = [
        {key: event[key] for key in ("id", "slot", "day", "seen", "clicked", "paid")}
        for event in counted
    ]
    funnel = click({"matured": counted, "prior": inputs["prior"]})["click_funnel"]
    predicted = predict({"click_funnel": funnel, "prior": inputs["prior"]})["predicted"]
    valued = value(
        {
            "predicted": predicted,
            "margin_cents": inputs["margin_cents"],
            "waste_cents": inputs["waste_cents"],
        }
    )["valued"]
    order = place(
        {
            "valued": valued,
            "min_gain": inputs["min_gain"],
            "impression_budget": inputs["impression_budget"],
        }
    )
    data = execute(inputs)
    assert order["handoff"]["approved_slot"] == "cream"
    assert data["decision"] == "switch"
    assert data["open_slot"] == order["handoff"]["approved_slot"]


def test_current_slot_above_threshold_is_retained(inputs):
    inputs["min_gain"] = 10
    data = execute(inputs)
    assert data["decision"] == "retain"
    assert data["keep_current"] is True
    assert data["close_slot"] is None
    assert data["exposure_to_use"] == 30


def test_missing_current_slot_is_a_contract_failure(inputs):
    inputs.pop("current_slot")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "placement_review"
    assert invalid.value.fields == [{"field": "current_slot", "kind": "missing"}]


def test_invested_from_another_batch_is_rejected(inputs):
    inputs["invested_impressions"] = 120
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "placement_review"


def test_backfill_before_exposure_day_is_rejected(inputs):
    inputs["events"][0]["reported_on"] = 1
    with pytest.raises(StageInputError):
        execute(inputs)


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
    assert set(expected["outputs"]) == set(expected["data"])


def test_schema_lists_the_review_contract():
    document = schema()
    assert document["stage"] == "placement_review"
    assert set(document["required"]) == {
        "current_slot",
        "events",
        "impression_budget",
        "invested_impressions",
        "margin_cents",
        "min_gain",
        "prior",
        "review_on",
        "settle_days",
        "waste_cents",
    }
