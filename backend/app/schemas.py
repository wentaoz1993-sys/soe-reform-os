from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

PROJECT_TYPES = ["法人主体压减", "股权无偿划转", "企业吸收合并", "注册资本减资", "重组整合", "组织机构优化", "主责主业调整", "企业治理完善", "其他专项改革"]
PROJECT_STATUSES = ["未启动", "进行中", "已完成", "延期"]
ProjectType = Literal["法人主体压减", "股权无偿划转", "企业吸收合并", "注册资本减资", "重组整合", "组织机构优化", "主责主业调整", "企业治理完善", "其他专项改革"]
Status = Literal["未启动", "进行中", "已完成", "延期"]

class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", allow_inf_nan=False)

class ShareholderInput(Input):
    name: str = Field(min_length=1, max_length=200)
    ratio: Decimal = Field(ge=0, le=100, decimal_places=4)

class CompanyInput(Input):
    name: str = Field(min_length=1, max_length=200)
    short_name: str = Field(min_length=1, max_length=100)
    credit_code: str = Field(pattern=r"^[A-Z0-9]{18}$")
    level: int = Field(ge=1, le=20)
    company_type: str = Field(min_length=1, max_length=100)
    registered_capital: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    paid_capital: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    parent_id: int | None = None
    business: str = ""
    survival_status: str = Field(default="存续", min_length=1)
    business_status: str = Field(default="正常", min_length=1)
    property_status: str = Field(default="已登记", min_length=1)
    shareholders: list[ShareholderInput] = []

    @model_validator(mode="after")
    def ratios(self):
        if sum(s.ratio for s in self.shareholders) > 100:
            raise ValueError("股东持股比例合计不得超过100%")
        return self

class ProjectInput(Input):
    name: str = Field(min_length=1, max_length=200)
    company_id: int
    project_type: ProjectType
    goal: str = Field(min_length=1)
    department: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    start_date: date
    planned_end_date: date
    status: Status = "未启动"
    prerequisites: str = ""
    issues: str = ""
    next_steps: str = ""
    manual_progress: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def dates(self):
        if self.planned_end_date < self.start_date:
            raise ValueError("计划完成日期不能早于开始日期")
        return self

class MilestoneInput(Input):
    project_id: int
    name: str = Field(min_length=1, max_length=200)
    weight: float | None = Field(default=None, gt=0, le=1000000)
    owner: str = Field(min_length=1)
    planned_end_date: date
    actual_end_date: date | None = None
    status: Status = "未启动"

    @model_validator(mode="after")
    def completion(self):
        if self.status == "已完成":
            self.actual_end_date = self.actual_end_date or date.today()
            if self.actual_end_date > date.today():
                raise ValueError("实际完成日期不能晚于今天")
        elif self.actual_end_date is not None:
            raise ValueError("未完成节点不能设置实际完成日期")
        return self

class UpdateInput(Input):
    progress: str = Field(min_length=1)
    issues: str = ""
    next_steps: str = ""
    author: str = Field(min_length=1, max_length=100)

class RiskInput(Input):
    project_id: int
    description: str = Field(min_length=1)
    level: Literal["高", "中", "低"] = "中"
    mitigation: str = ""
    status: Literal["开放", "已关闭"] = "开放"
