from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import TypedDict


POLICY = "仅在展示预算内收益达到最低要求时开放收益最高的入口。"
STAGE = "placement_order"


class ValuedValueItem(TypedDict):
    click_support: StrictInt
    gain_per_100: StrictInt
    joint: float
    slot: StrictStr


class PlacementOrder(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    valued: list[ValuedValueItem]
    min_gain: StrictInt
    impression_budget: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (self.min_gain >= 0 and self.impression_budget >= 0):
            raise ValueError("收益门槛和预算不得为负")
        if not (len({item["slot"] for item in self.valued}) == len(self.valued)):
            raise ValueError("打样空间须一位一价")
        if not (all(0 <= r["joint"] <= 1 for r in self.valued)):
            raise ValueError("投入排期的付款概率不在有效区间")
        if not (all(r["click_support"] >= 0 for r in self.valued)):
            raise ValueError("开放试印入口时点击支持量须为非负数")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> PlacementOrder:
    try:
        return PlacementOrder.model_validate(values)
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
    model = PlacementOrder.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
