from .contracts import OrderProbability


def calculate(request: OrderProbability) -> dict:
    click_funnel = request.click_funnel
    prior = request.prior
    a, b = prior
    calculated = []
    for cohort in click_funnel:
        taps = cohort["taps"]
        conversion = (cohort["orders"] + a) / (taps + a + b)
        joint = cohort["ctr"] * conversion
        calculated.append(
            cohort | {"cvr": conversion, "joint": joint, "cold_clicks": taps == 0}
        )
    return {"predicted": calculated}


def make_order_probability_receipt(request: OrderProbability, output: dict) -> dict:
    if not (all(0 <= x["joint"] <= x["ctr"] <= 1 for x in output["predicted"])):
        raise ValueError("order_probability 结果无法与业务输入对账")
    return {
        "conditionals": [r["cvr"] for r in output["predicted"]],
        "zero_click_slots": [
            r["slot"] for r in output["predicted"] if r["cold_clicks"]
        ],
        "conditional_payment_by_paper": {
            r["slot"]: r["cvr"] for r in output["predicted"]
        },
        "joint_paid_given_display": {
            r["slot"]: r["joint"] for r in output["predicted"]
        },
        "expected_payments_per_hundred": {
            row["slot"]: round(row["joint"] * 100, 3) for row in output["predicted"]
        },
        "net_clicks_in_support": sum(r["taps"] for r in output["predicted"]),
        "matured_paid": sum(r["orders"] for r in output["predicted"]),
    }
