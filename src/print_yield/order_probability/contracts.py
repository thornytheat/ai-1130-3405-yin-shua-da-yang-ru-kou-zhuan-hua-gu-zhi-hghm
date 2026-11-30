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


POLICY = "以点击为条件估计支付概率，分别输出原始分母和两段联合概率。"
STAGE = "order_probability"


class ClickFunnelValueItem(TypedDict):
    ctr: float
    orders: StrictInt
    shown: StrictInt
    slot: StrictStr
    taps: StrictInt


class OrderProbability(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    click_funnel: list[ClickFunnelValueItem]
    prior: list[StrictInt]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            len(self.prior) == 2
            and min(self.prior) > 0
            and all(
                0 <= x["orders"] <= x["taps"] <= x["shown"] for x in self.click_funnel
            )
        ):
            raise ValueError("漏斗必须逐级守恒")
        if not (all(0 <= x["ctr"] <= 1 for x in self.click_funnel)):
            raise ValueError("点击率须落在概率区间")
        if not (
            len({row["slot"] for row in self.click_funnel}) == len(self.click_funnel)
        ):
            raise ValueError("相同版位的点击数应预先归集")
        if not (all(value["slot"].strip() for value in self.click_funnel)):
            raise ValueError("条件成交率须绑定具体纸样入口")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> OrderProbability:
    try:
        return OrderProbability.model_validate(values)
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
    model = OrderProbability.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
