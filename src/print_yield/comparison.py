from .workflow import run


def compare(original: dict, amendment: dict) -> dict:
    baseline, revised = run(original), run(amendment)
    entries = []
    for prior, update in zip(baseline["stages"], revised["stages"], strict=True):
        if prior["output_sha256"] != update["output_sha256"]:
            entries.append(
                {
                    "stage": prior["stage"],
                    "before": prior["data"],
                    "after": update["data"],
                }
            )
    before, after = baseline["result"], revised["result"]
    return dict(
        before=before,
        after=after,
        changes=entries,
        first_changed_stage=entries[0]["stage"] if entries else None,
        decisions_differ=before["decision"] != after["decision"],
        action=business_action(before, after),
    )


def business_action(before, after):
    old, new = (record["handoff"] for record in (before, after))
    retired = (
        old["approved_slot"] if old["approved_slot"] != new["approved_slot"] else None
    )
    enabled = new["approved_slot"]
    forecast = next(
        (
            line["expected_total_cents"]
            for line in after["offers"]
            if line["slot"] == enabled
        ),
        None,
    )
    return {
        "close_slot": retired,
        "submit_slot": enabled,
        "impression_limit": new["exposure_cap"],
        "expected_contribution_cents": forecast,
        "require_operator_review": enabled is None,
    }
