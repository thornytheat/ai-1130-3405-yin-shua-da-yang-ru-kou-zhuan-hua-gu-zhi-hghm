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


POLICY = "按展位汇总成熟曝光和点击，使用 Beta 先验计算点击概率。"
STAGE = "proof_clicks"


class MaturedValueItem(TypedDict):
    clicked: StrictInt
    day: StrictInt
    id: StrictStr
    paid: StrictInt
    seen: StrictInt
    slot: StrictStr


class ProofClicks(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    matured: list[MaturedValueItem]
    prior: list[StrictInt]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (len(self.prior) == 2 and min(self.prior) > 0):
            raise ValueError("Beta 先验两个参数都须大于零")
        if not (all(0 <= x["paid"] <= x["clicked"] <= x["seen"] for x in self.matured)):
            raise ValueError("试印记录漏斗出现逆序")
        if not (len({x["id"] for x in self.matured}) == len(self.matured)):
            raise ValueError("成熟纸面曝光批次不能重复汇总")
        if not (all(cohort["slot"].strip() for cohort in self.matured)):
            raise ValueError("渠道汇总不可用空试印版位")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> ProofClicks:
    try:
        return ProofClicks.model_validate(values)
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
    model = ProofClicks.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
