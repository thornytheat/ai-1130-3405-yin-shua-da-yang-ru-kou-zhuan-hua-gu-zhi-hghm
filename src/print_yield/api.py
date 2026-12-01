from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, JsonValue

from .comparison import compare
from .documents import DocumentError, read_scenario
from .placement_review import service as placement_review
from .receipt import verify
from .workflow import STAGES, WorkflowError, probe, review, run

app = FastAPI(title="印刷打样入口转化估值", version="1.0.0")


class Amendment(BaseModel):
    original: dict[str, JsonValue]
    amendment: dict[str, JsonValue]


@app.exception_handler(WorkflowError)
async def report_error(_, error):
    return JSONResponse(
        status_code=404 if error.code == "UNKNOWN_STAGE" else 422,
        content={"detail": error.payload},
    )


@app.get("/healthz")
def health():
    return {"status": "ready", "version": app.version}


@app.get("/api/scenarios/{name}")
def scenario(name: Literal["regular", "exception"]):
    return {"case": name, "values": read_scenario(name)}


@app.exception_handler(DocumentError)
async def unavailable_sample(_, error):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.get("/api/demo/{name}")
def demo(name: Literal["regular", "exception"]):
    return run(read_scenario(name), summary=True)


app.post("/api/run")(run)


@app.post("/api/review")
def review_placement(values: dict[str, JsonValue], summary: bool = False):
    return review(values, summary=summary)


@app.post("/api/compare")
def compare_documents(document: Amendment):
    return compare(document.original, document.amendment)


@app.post("/api/verify")
def check_receipt(document: dict[str, dict[str, JsonValue]]):
    try:
        return verify(document.get("receipt", {}), document.get("source"))
    except (KeyError, ValueError, TypeError) as error:
        raise HTTPException(422, "决策单格式错误") from error


def read_stage(name):
    def inspect(document: dict[str, dict[str, JsonValue] | None]):
        return probe(name, document.get("values"))

    return inspect


for stage, service in STAGES.items():
    app.add_api_route(
        f"/api/{stage}/schema", service.schema, methods=["GET"], tags=[stage]
    )
    app.add_api_route(
        f"/api/{stage}/inspect", read_stage(stage), methods=["POST"], tags=[stage]
    )

app.add_api_route(
    "/api/placement_review/schema",
    placement_review.schema,
    methods=["GET"],
    tags=["placement_review"],
)


@app.post("/api/placement_review/inspect", tags=["placement_review"])
def inspect_review(document: dict[str, dict[str, JsonValue] | None]):
    try:
        return placement_review.inspect(document.get("values") or {})
    except ValueError as error:
        fields = getattr(error, "fields", [])
        raise HTTPException(
            422,
            {"code": "STAGE_INPUT_REJECTED", "stage": placement_review.STAGE, "fields": fields},
        ) from error
