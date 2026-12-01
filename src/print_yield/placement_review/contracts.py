from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)
from typing_extensions import NotRequired, TypedDict


POLICY = (
    "按到期回填复核已开放入口：只采信复核日已到期且已回填的样本，"
    "据此决定保留或撤下、改投哪个入口，并且只分配本批尚未投出的曝光。"
)
STAGE = "placement_review"

REQUIRED_FIELDS = (
    "current_slot",
    "events",
    "impression_budget",
    "invested_impressions",
    "margin_cents",
    "min_gain",
    "prior",
    "review_on",
    "settle_days",
    "waste_cents",
)
OPTIONAL_FIELDS = ("allow_early_switch", "applied_batches")


class ReviewEventItem(TypedDict):
    id: StrictStr
    slot: StrictStr
    day: StrictInt
    seen: StrictInt
    clicked: StrictInt
    paid: StrictInt
    reported_on: NotRequired[StrictInt | None]


class PlacementReview(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    events: list[ReviewEventItem]
    review_on: StrictInt
    current_slot: StrictStr
    invested_impressions: StrictInt
    impression_budget: StrictInt
    settle_days: StrictInt
    prior: list[StrictInt]
    margin_cents: StrictInt
    waste_cents: StrictInt
    min_gain: StrictInt
    allow_early_switch: StrictBool = False
    applied_batches: list[StrictStr] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (self.review_on >= 0 and self.settle_days >= 0):
            raise ValueError("复核日和付款观察窗口不得为负")
        if not (0 <= self.invested_impressions <= self.impression_budget):
            raise ValueError("已投曝光须落在本批曝光预算内")
        if not (len(self.prior) == 2 and min(self.prior) > 0):
            raise ValueError("Beta 先验两个参数都须大于零")
        if not (min(self.margin_cents, self.waste_cents, self.min_gain) >= 0):
            raise ValueError("试印毛利、履约支出和开放门槛不得为负")
        if not (
            len({e["id"] for e in self.events}) == len(self.events)
            and all(e["id"].strip() for e in self.events)
        ):
            raise ValueError("复核样本须可按打样批组号唯一追溯")
        if not (all(e["slot"].strip() for e in self.events)):
            raise ValueError("复核样本须绑定具体纸样入口")
        if not (
            all(
                0 <= e["paid"] <= e["clicked"] <= e["seen"] and e["day"] >= 0
                for e in self.events
            )
        ):
            raise ValueError("订单点击曝光须逐级不增且发生日期有效")
        if not (
            all(
                e.get("reported_on") is None
                or (e["reported_on"] >= e["day"] and e["reported_on"] >= 0)
                for e in self.events
            )
        ):
            raise ValueError("回填日期不得早于曝光发生日期")
        if not self.current_slot.strip():
            raise ValueError("复核须带上当前打样入口")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> PlacementReview:
    try:
        return PlacementReview.model_validate(values)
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
    model = PlacementReview.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
