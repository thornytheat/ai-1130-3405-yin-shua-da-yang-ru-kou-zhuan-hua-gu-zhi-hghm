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


POLICY = "按付款观察窗口划分已成熟与尚待付款的曝光批组。"
STAGE = "print_impressions"


class EventsValueItem(TypedDict):
    clicked: StrictInt
    day: StrictInt
    id: StrictStr
    paid: StrictInt
    seen: StrictInt
    slot: StrictStr


class PrintImpressions(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    events: list[EventsValueItem]
    as_of: StrictInt
    settle_days: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            self.settle_days >= 0
            and len({e["id"] for e in self.events}) == len(self.events)
            and all(0 <= e["paid"] <= e["clicked"] <= e["seen"] for e in self.events)
        ):
            raise ValueError("批组应唯一且订单点击曝光须逐级不增")
        if not (all(e["slot"].strip() and e["day"] >= 0 for e in self.events)):
            raise ValueError("曝光纸面和发生日期必须有效")
        if not (self.as_of >= 0):
            raise ValueError("付款成熟水位不能为负")
        if not (all(event["id"].strip() for event in self.events)):
            raise ValueError("曝光样本须可按打样批组号追溯")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> PrintImpressions:
    try:
        return PrintImpressions.model_validate(values)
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
    model = PrintImpressions.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
