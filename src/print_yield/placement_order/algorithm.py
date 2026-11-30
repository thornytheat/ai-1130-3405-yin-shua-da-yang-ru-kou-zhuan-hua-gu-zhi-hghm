from .contracts import PlacementOrder
from fractions import Fraction


def calculate(request: PlacementOrder) -> dict:
    valued = request.valued
    min_gain = request.min_gain
    impression_budget = request.impression_budget
    offers = []
    for charge in valued:
        total = int(
            Fraction(charge["gain_per_100"] * impression_budget, 100).__floor__()
        )
        offers.append(
            {
                "slot": charge["slot"],
                "expected_total_cents": total,
                "eligible": total >= min_gain and impression_budget > 0,
            }
        )
    best = next((row for row in offers if row["eligible"]), None)
    return {
        "decision": "open-placement" if best else "hold-placement",
        "reason": "positive-contribution" if best else "margin-gate",
        "offers": offers,
        "handoff": {
            "approved_slot": best["slot"] if best else None,
            "exposure_cap": impression_budget if best else 0,
        },
    }


def make_placement_order_receipt(request: PlacementOrder, output: dict) -> dict:
    if not (
        (output["decision"] == "open-placement")
        == (output["handoff"]["approved_slot"] is not None)
    ):
        raise ValueError("placement_order 结果无法与业务输入对账")
    return {
        "ranked": len(output["offers"]),
        "slot_clears_margin": [r["slot"] for r in output["offers"] if r["eligible"]],
        "trial_budget_for_batch": request.impression_budget,
        "approval_floor": request.min_gain,
        "per_slot_shortfall": {
            r["slot"]: max(0, request.min_gain - r["expected_total_cents"])
            for r in output["offers"]
        },
        "reserved_production_exposures": output["handoff"]["exposure_cap"],
        "alternate_eligible_slots": [
            r["slot"]
            for r in output["offers"]
            if r["eligible"] and r["slot"] != output["handoff"]["approved_slot"]
        ],
    }
