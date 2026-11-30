from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import TypedDict


POLICY = "将联合付款概率与每次展示消耗折算为每百次展示贡献。"
STAGE = "job_margin"


class PredictedValueItem(TypedDict):
    cold_clicks: StrictBool
    ctr: float
    cvr: float
    joint: float
    orders: StrictInt
    shown: StrictInt
    slot: StrictStr
    taps: StrictInt


class JobMargin(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    predicted: list[PredictedValueItem]
    margin_cents: StrictInt
    waste_cents: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (min(self.margin_cents, self.waste_cents) >= 0):
            raise ValueError("试印毛利和履约支出不得为负")
        if not (
            all(0 <= r["joint"] <= r["ctr"] and r["taps"] >= 0 for r in self.predicted)
        ):
            raise ValueError("纸样联合付款率与点击数非法")
        if not (len({row["slot"] for row in self.predicted}) == len(self.predicted)):
            raise ValueError("纸样入口只接受一次净收益估计")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> JobMargin:
    try:
        return JobMargin.model_validate(values)
    except ValidationError as error:
        issues = [
            dict(
                field=".".join(map(str, item["loc"])) or "business_data",
                kind=item["type"],
            )
            for item in error.errors(
                include_input=False, include_context=False, include_url=False
            )
        ]
        for item, issue in zip(error.errors(include_input=False), issues, strict=True):
            if not item["loc"]:
                issue["detail"] = item["msg"]
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = JobMargin.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
