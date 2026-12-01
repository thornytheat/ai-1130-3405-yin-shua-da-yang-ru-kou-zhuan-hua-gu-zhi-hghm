from pydantic import JsonValue

from .placement_review import service as placement_review
from .placement_review.contracts import (
    OPTIONAL_FIELDS as REVIEW_OPTIONAL_FIELDS,
    REQUIRED_FIELDS as REVIEW_REQUIRED_FIELDS,
)
from .print_impressions import service as print_impressions
from .proof_clicks import service as proof_clicks
from .order_probability import service as order_probability
from .job_margin import service as job_margin
from .placement_order import service as placement_order
from .documents import read_scenario
from .receipt import seal

STAGES = {
    "print_impressions": print_impressions,
    "proof_clicks": proof_clicks,
    "order_probability": order_probability,
    "job_margin": job_margin,
    "placement_order": placement_order,
}
REVIEW_FIELDS = set(REVIEW_REQUIRED_FIELDS) | set(REVIEW_OPTIONAL_FIELDS)
CASE_FIELDS = set(
    [
        "as_of",
        "events",
        "impression_budget",
        "margin_cents",
        "min_gain",
        "prior",
        "settle_days",
        "waste_cents",
    ]
)


class WorkflowError(ValueError):
    def __init__(self, code, stage=None, fields=None):
        super().__init__(code)
        self.payload = dict(code=code, stage=stage, fields=fields or [])
        self.code = code
        self.fields = self.payload["fields"]


def known_fields():
    return sorted(CASE_FIELDS)


def run(
    values: dict[str, JsonValue], *, stop_at: str | None = None, summary: bool = False
):
    if difference := sorted(CASE_FIELDS ^ values.keys()):
        raise WorkflowError(
            "INVALID_DOCUMENT",
            fields=[
                dict(field=k, kind="missing" if k in CASE_FIELDS else "unexpected")
                for k in difference
            ],
        )
    if stop_at is not None and stop_at not in STAGES:
        raise WorkflowError("UNKNOWN_STAGE", stop_at)
    records, document = [], values.copy()
    for stage in STAGES:
        record = probe(stage, document)
        records.append(record)
        document.update(record["data"])
        if stage == stop_at:
            break
    receipt = seal(
        values, records, record["data"], completed=stage == "placement_order"
    )
    return (
        {key: receipt[key] for key in ("result", "receipt_sha256", "completed")}
        if summary
        else receipt
    )


def review(values: dict[str, JsonValue], *, summary: bool = False):
    missing = sorted(REVIEW_REQUIRED_FIELDS - values.keys())
    unexpected = sorted(values.keys() - REVIEW_FIELDS)
    if missing or unexpected:
        raise WorkflowError(
            "INVALID_DOCUMENT",
            fields=[
                dict(field=k, kind="missing") for k in missing
            ]
            + [dict(field=k, kind="unexpected") for k in unexpected],
        )
    try:
        record = placement_review.inspect(values)
    except ValueError as exc:
        raise WorkflowError(
            "STAGE_INPUT_REJECTED",
            placement_review.STAGE,
            getattr(exc, "fields", []),
        ) from exc
    receipt = seal(values, [record], record["data"], completed=True)
    return (
        {key: receipt[key] for key in ("result", "receipt_sha256", "completed")}
        if summary
        else receipt
    )


def probe(name, values=None):
    if name not in STAGES:
        raise WorkflowError("UNKNOWN_STAGE", name)
    if values is None:
        return run(read_scenario("regular"), stop_at=name)["stages"][-1]
    try:
        return STAGES[name].inspect(values)
    except ValueError as exc:
        raise WorkflowError(
            "STAGE_INPUT_REJECTED", name, getattr(exc, "fields", [])
        ) from exc
