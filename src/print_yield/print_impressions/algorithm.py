from .contracts import PrintImpressions


def calculate(request: PrintImpressions) -> dict:
    events = request.events
    as_of = request.as_of
    settle_days = request.settle_days
    ready, pending = [], []
    for event in sorted(events, key=lambda e: (e["day"], e["id"])):
        deadline = event["day"] + settle_days
        if deadline <= as_of:
            ready.append(event)
        else:
            pending.append({"id": event["id"], "recheck_on": deadline})
    return {"matured": ready, "pending": pending}


def make_print_impressions_receipt(request: PrintImpressions, output: dict) -> dict:
    if not (len(output["matured"]) + len(output["pending"]) == len(request.events)):
        raise ValueError("print_impressions 结果无法与业务输入对账")
    return {
        "mature": len(output["matured"]),
        "expected_replay_at": min(
            (row["recheck_on"] for row in output["pending"]), default=None
        ),
        "shown_in_mature_cohorts": sum(row["seen"] for row in output["matured"]),
        "excluded_impressions": sum(
            row["seen"]
            for row in request.events
            if row["day"] + request.settle_days > request.as_of
        ),
        "checkout_grace_days": request.settle_days,
        "mature_orders": sum(row["paid"] for row in output["matured"]),
        "estimates_as_of": request.as_of,
    }
