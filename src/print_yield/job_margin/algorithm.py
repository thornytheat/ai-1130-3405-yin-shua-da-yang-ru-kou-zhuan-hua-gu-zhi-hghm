from .contracts import JobMargin
from decimal import Decimal, ROUND_FLOOR


def calculate(request: JobMargin) -> dict:
    predicted = request.predicted
    margin_cents = request.margin_cents
    waste_cents = request.waste_cents
    valued = []
    for estimate in predicted:
        expected = Decimal(str(estimate["joint"])) * margin_cents - Decimal(waste_cents)
        contribution = int((expected * 100).to_integral_value(rounding=ROUND_FLOOR))
        valued.append(
            {
                "slot": estimate["slot"],
                "gain_per_100": contribution,
                "joint": estimate["joint"],
                "click_support": estimate["taps"],
            }
        )
    valued.sort(key=lambda e: (-e["gain_per_100"], -e["click_support"], e["slot"]))
    return {"valued": valued}


def make_job_margin_receipt(request: JobMargin, output: dict) -> dict:
    if not (len(output["valued"]) == len(request.predicted)):
        raise ValueError("job_margin 结果无法与业务输入对账")
    return {
        "positive": sum(row["gain_per_100"] > 0 for row in output["valued"]),
        "margin_per_settled_proof": request.margin_cents,
        "display_fulfillment_spend": request.waste_cents,
        "negative_paper_options": [
            r["slot"] for r in output["valued"] if r["gain_per_100"] < 0
        ],
        "contribution_by_print_slot": {
            r["slot"]: r["gain_per_100"] for r in output["valued"]
        },
        "no_payments_attributed": [
            r["slot"] for r in request.predicted if not r["orders"]
        ],
        "leader_expected_profit": max(
            (r["gain_per_100"] for r in output["valued"]), default=None
        ),
    }
