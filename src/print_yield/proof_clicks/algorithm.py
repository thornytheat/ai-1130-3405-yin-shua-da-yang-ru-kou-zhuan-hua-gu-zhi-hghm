from .contracts import ProofClicks
from collections import defaultdict


def calculate(request: ProofClicks) -> dict:
    matured = request.matured
    prior = request.prior
    by_slot = defaultdict(lambda: {"shown": 0, "taps": 0, "orders": 0})
    for batch in matured:
        entry = by_slot[batch["slot"]]
        entry["shown"] += batch["seen"]
        entry["taps"] += batch["clicked"]
        entry["orders"] += batch["paid"]
    a, b = prior
    funnel = [
        {"slot": key, **row, "ctr": (row["taps"] + a) / (row["shown"] + a + b)}
        for key, row in sorted(by_slot.items())
    ]
    return {"click_funnel": funnel}


def make_proof_clicks_receipt(request: ProofClicks, output: dict) -> dict:
    if not (
        sum(x["shown"] for x in output["click_funnel"])
        == sum(x["seen"] for x in request.matured)
    ):
        raise ValueError("proof_clicks 结果无法与业务输入对账")
    return {
        "exposures": sum(x["shown"] for x in output["click_funnel"]),
        "pooled_display_by_slot": {
            row["slot"]: row["shown"] for row in output["click_funnel"]
        },
        "mature_clicks": sum(r["taps"] for r in output["click_funnel"]),
        "observed_click_range": [
            min((r["ctr"] for r in output["click_funnel"]), default=None),
            max((r["ctr"] for r in output["click_funnel"]), default=None),
        ],
        "prior_click_success": request.prior[0],
        "prior_click_fail": request.prior[1],
        "no_display_slots": [
            r["slot"] for r in output["click_funnel"] if not r["shown"]
        ],
    }
