from fractions import Fraction

from ..job_margin import service as job_margin
from ..order_probability import service as order_probability
from ..proof_clicks import service as proof_clicks
from ..receipt import digest
from .contracts import PlacementReview

EVENT_KEYS = ("clicked", "day", "id", "paid", "seen", "slot")


def mature_evidence(request: PlacementReview) -> tuple[list[dict], list[dict]]:
    """只并入复核日已到期且已回填的样本；未到期或未回填的不提前计入。"""
    counted, pending = [], []
    for event in sorted(request.events, key=lambda item: (item["day"], item["id"])):
        settles_on = event["day"] + request.settle_days
        reported = event.get("reported_on")
        window_closed = settles_on <= request.review_on
        reported_by_review = reported is not None and reported <= request.review_on
        if window_closed and reported_by_review:
            counted.append({key: event[key] for key in EVENT_KEYS})
            continue
        if not window_closed:
            reason, recheck = "awaiting-payment-window", settles_on
        elif reported is None:
            reason, recheck = "awaiting-backfill", None
        else:
            reason, recheck = "backfill-after-review", reported
        pending.append(
            {
                "id": event["id"],
                "slot": event["slot"],
                "reason": reason,
                "recheck_on": recheck,
            }
        )
    return counted, pending


def _scaled(gain_per_100: int, impressions: int) -> int:
    return int(Fraction(gain_per_100 * impressions, 100).__floor__())


def evaluate_slots(request: PlacementReview, counted: list[dict]) -> dict[str, dict]:
    """复用开放单同一套概率、毛利与门槛口径，只按成熟且已回填样本估值。

    是否达到开放阈值按开放单的整批预算判定（同一份证据不因已投多少而漂移）；
    真正能投多少另由剩余曝光决定。
    """
    if not counted:
        return {}
    funnel = proof_clicks.execute({"matured": counted, "prior": request.prior})[
        "click_funnel"
    ]
    predicted = order_probability.execute(
        {"click_funnel": funnel, "prior": request.prior}
    )["predicted"]
    valued = job_margin.execute(
        {
            "predicted": predicted,
            "margin_cents": request.margin_cents,
            "waste_cents": request.waste_cents,
        }
    )["valued"]
    by_slot = {row["slot"]: row for row in funnel}
    forecast = {row["slot"]: row for row in predicted}
    remaining = request.impression_budget - request.invested_impressions
    slots: dict[str, dict] = {}
    for charge in valued:
        slot = charge["slot"]
        batch_expected = _scaled(charge["gain_per_100"], request.impression_budget)
        slots[slot] = {
            "slot": slot,
            "shown": by_slot[slot]["shown"],
            "taps": by_slot[slot]["taps"],
            "orders": by_slot[slot]["orders"],
            "ctr": forecast[slot]["ctr"],
            "cvr": forecast[slot]["cvr"],
            "joint": forecast[slot]["joint"],
            "gain_per_100": charge["gain_per_100"],
            "click_support": charge["click_support"],
            "expected_batch_cents": batch_expected,
            "expected_remaining_cents": _scaled(charge["gain_per_100"], remaining),
            "clears_threshold": batch_expected >= request.min_gain,
        }
    return slots


def _rank(slots, exclude):
    return sorted(
        (row for slot, row in slots.items() if slot != exclude and row["clears_threshold"]),
        key=lambda row: (-row["gain_per_100"], -row["click_support"], row["slot"]),
    )


def calculate(request: PlacementReview) -> dict:
    counted, pending = mature_evidence(request)
    slots = evaluate_slots(request, counted)
    remaining = request.impression_budget - request.invested_impressions
    current = slots.get(request.current_slot)
    has_evidence = current is not None
    clears = bool(current and current["clears_threshold"])
    alternatives = _rank(slots, request.current_slot)
    can_switch = bool(alternatives) and remaining > 0
    early_switch_possible = not has_evidence and can_switch

    if remaining == 0:
        # 本批曝光已全部投出，无可改投的余量；下发撤下/改投会误导生产端。
        decision, reason = "retain", "batch-exhausted"
    elif has_evidence and not clears:
        decision = "switch" if can_switch else "retire"
        reason = (
            "current-below-threshold"
            if decision == "switch"
            else "no-eligible-alternative"
        )
    elif early_switch_possible and request.allow_early_switch:
        decision, reason = "switch", "early-switch-requested"
    elif not has_evidence and alternatives:
        decision, reason = "retain", "awaiting-current-maturity"
    elif not has_evidence:
        decision, reason = "retain", "no-matured-evidence"
    else:
        decision, reason = "retain", "current-clears-threshold"

    early = decision == "switch" and not has_evidence
    # 保留（含本批已投完）时当前入口仍是那个入口；撤下才清空。
    target = (
        alternatives[0]["slot"]
        if decision == "switch"
        else request.current_slot
        if decision == "retain"
        else None
    )
    # 撤下、证据未成熟或本批已投完时不动用余量；保留且达标或改投才动用剩余曝光。
    holds_remaining = decision == "retire" or reason in (
        "awaiting-current-maturity",
        "no-matured-evidence",
        "batch-exhausted",
    )
    exposure_to_use = 0 if holds_remaining else remaining
    expected_contribution = (
        _scaled(slots[target]["gain_per_100"], exposure_to_use)
        if target in slots and exposure_to_use
        else None
    )

    # 同一批样本只生效一次：批次身份取本次实际采信的成熟样本明细。
    # 若按全部 events 取摘要，第二天并入回填样本后身份会变，同一批会被重复生效。
    batch_ref = digest({"counted": sorted(counted, key=lambda item: item["id"])})
    order_ref = digest(
        {
            "batch_ref": batch_ref,
            "current_slot": request.current_slot,
            "review_on": request.review_on,
            "impression_budget": request.impression_budget,
            "invested_impressions": request.invested_impressions,
        }
    )
    first_application = batch_ref not in request.applied_batches

    counted_ids = {event["id"] for event in counted}
    result = {
        "order_type": "print-placement-change",
        "order_ref": order_ref,
        "batch_ref": batch_ref,
        "review_on": request.review_on,
        "current_slot": request.current_slot,
        "invested_impressions": request.invested_impressions,
        "impression_budget": request.impression_budget,
        "remaining_impressions": remaining,
        "decision": decision,
        "reason": reason,
        "keep_current": decision == "retain",
        "close_slot": request.current_slot if decision in ("switch", "retire") else None,
        "open_slot": target,
        "exposure_to_use": exposure_to_use,
        "unallocated_impressions": remaining - exposure_to_use,
        "expected_contribution_cents": expected_contribution,
        "current_clears_threshold": clears,
        "current_has_evidence": has_evidence,
        "first_application": first_application,
        "early_switch_available": early_switch_possible,
        "early_switch_risk": (
            "partial-evidence-production-reversion" if early_switch_possible else None
        ),
        "replay_of_decision": None if first_application else decision,
        "instruction": _instruction(
            decision,
            request,
            remaining,
            target,
            early,
            first_application,
            reason,
        ),
        "evidence": {
            "counted_ids": sorted(counted_ids),
            "counted_impressions": sum(event["seen"] for event in counted),
            "counted_orders": sum(event["paid"] for event in counted),
            "pending": pending,
            "excluded_impressions": sum(
                event["seen"]
                for event in request.events
                if event["id"] not in counted_ids
            ),
        },
        "slots": slots,
        "eligible_alternatives": [row["slot"] for row in alternatives],
        "notes": _notes(request, pending, early_switch_possible, decision, remaining, first_application),
    }
    if not first_application:
        result.update(
            decision="already-applied",
            reason="review-already-applied",
            keep_current=decision == "retain",
            close_slot=None,
            open_slot=None,
            exposure_to_use=0,
            unallocated_impressions=remaining,
            expected_contribution_cents=0,
            replay_of_decision=decision,
        )
    return result


def _instruction(decision, request, remaining, target, early, first, reason):
    if not first:
        return "本批样本的复核已生效一次，本次不重复执行，剩余曝光不变。"
    if decision == "switch":
        if early:
            return (
                f"改投 {target}：当前入口 {request.current_slot} 证据尚未到期，"
                f"改投可提前追收益，但只有半截证据，可能让生产端白换一版；"
                f"仅用本批剩余 {remaining} 次曝光，已投 {request.invested_impressions} 次不再重领。"
            )
        return (
            f"撤下 {request.current_slot}，改投 {target}：到期证据已跌破开放阈值；"
            f"仅用本批剩余 {remaining} 次曝光，已投 {request.invested_impressions} 次不再重领。"
        )
    if decision == "retire":
        return (
            f"撤下 {request.current_slot}：到期证据已跌破开放阈值且无可改投入口；"
            f"本批剩余 {remaining} 次曝光不再投放。"
        )
    if reason == "awaiting-current-maturity":
        return (
            f"保留 {request.current_slot}：当前入口证据尚未到期，别的入口已先到证据；"
            f"提前改投可能让生产端白换一版，暂保留并等 {request.current_slot} 到期复核，"
            f"本批剩余 {remaining} 次曝光暂不重领。"
        )
    if reason == "no-matured-evidence":
        return (
            f"保留 {request.current_slot}：复核日尚无已成熟且已回填的证据，不做判断；"
            f"本批剩余 {remaining} 次曝光暂不重领，等回填后复核。"
        )
    if reason == "batch-exhausted":
        return (
            f"保留 {request.current_slot} 的复核结论仅作记录：本批 {request.impression_budget} 次曝光已全部投出，"
            f"没有可改投的余量，不再下发撤下或改投动作。"
        )
    return (
        f"保留 {request.current_slot}：到期证据未跌破开放阈值，"
        f"继续投入本批剩余 {remaining} 次曝光。"
    )


def _notes(request, pending, early_possible, decision, remaining, first):
    notes = []
    if not first:
        notes.append("同一批样本重跑，仅记录复核结论，不再改动投放。")
        return notes
    if pending:
        notes.append(
            f"{len(pending)} 批曝光未在复核日成熟并回填，本次不计入估计："
            + "、".join(row["id"] for row in pending)
        )
    if early_possible and not request.allow_early_switch:
        notes.append(
            "当前入口证据未到期，别的入口已先到证据；提前改投能早点追收益，"
            "但半截证据可能让生产端白换一版，默认保留当前入口。"
        )
    if decision == "retire" and remaining:
        notes.append("本批剩余曝光没有可承接入口，保持未投放。")
    return notes


def make_placement_review_receipt(request: PlacementReview, output: dict) -> dict:
    if not (
        output["exposure_to_use"] + output["unallocated_impressions"]
        == output["remaining_impressions"]
    ):
        raise ValueError("placement_review 结果无法与业务输入对账")
    if not (
        output["remaining_impressions"]
        == request.impression_budget - request.invested_impressions
    ):
        raise ValueError("placement_review 余量无法与已投曝光对账")
    if output["decision"] == "switch" and output["open_slot"] is None:
        raise ValueError("改投单缺少承接入口")
    return {
        "reviewed_slot": output["current_slot"],
        "decision": output["decision"],
        "invested_not_reissued": request.invested_impressions,
        "remaining_for_batch": output["remaining_impressions"],
        "exposure_reassigned": output["exposure_to_use"]
        if output["decision"] in ("switch", "retain")
        else 0,
        "slot_after_review": output["open_slot"],
        "mature_samples_used": len(output["evidence"]["counted_ids"]),
        "pending_samples_excluded": len(output["evidence"]["pending"]),
        "below_threshold_closed": output["decision"] in ("switch", "retire"),
        "applied_once": output["first_application"],
    }
