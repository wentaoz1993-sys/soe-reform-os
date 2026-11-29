from datetime import date
from math import isfinite
from decimal import Decimal
from typing import Literal
from pydantic import Field, model_validator
from .schemas import Input, ShareholderInput, ProjectType

DISCLAIMER = '本模板仅为工作管理辅助，不构成法定程序意见，具体程序以适用法律法规和个案核实为准。'
class VersionInput(Input):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal['现状', '拟调整'] = '现状'
    baseline_date: date
    description: str = ''
class CopyInput(Input):
    name: str = Field(min_length=1, max_length=200)
class EntryInput(Input):
    company_id: int = Field(gt=0)
    company_name: str = Field(min_length=1)
    parent_id: int | None = None
    shareholders: list[ShareholderInput] = []
    @model_validator(mode='after')
    def total(self):
        if sum(s.ratio for s in self.shareholders) > 100:
            raise ValueError('股东持股比例合计不得超过100%')
        if len({s.name for s in self.shareholders}) != len(self.shareholders):
            raise ValueError('同一企业的股东名不能重复')
        return self
class EntriesInput(Input):
    entries: list[EntryInput]
    @model_validator(mode='after')
    def tree(self):
        parents = {e.company_id: e.parent_id for e in self.entries}
        if len(parents) != len(self.entries):
            raise ValueError('企业不能重复')
        for entity in self.entries:
            seen = {entity.company_id}
            parent = entity.parent_id
            while parent is not None:
                if parent not in parents:
                    raise ValueError('父级企业必须在本版本内')
                if parent in seen:
                    raise ValueError('禁止循环父子关系')
                seen.add(parent)
                parent = parents[parent]
        return self
class TemplateNodeInput(Input):
    name: str = Field(min_length=1, max_length=200)
    position: int = Field(ge=1)
    description: str = ''
    prerequisites: str = ''
    materials: str = ''
    suggested_days: int = Field(default=7, ge=0, le=3650)
class TemplateInput(Input):
    name: str = Field(min_length=1, max_length=200)
    project_type: ProjectType
    description: str = ''
    nodes: list[TemplateNodeInput] = Field(min_length=1)
    @model_validator(mode='after')
    def positions(self):
        if len({n.position for n in self.nodes}) != len(self.nodes):
            raise ValueError('节点顺序不能重复')
        if DISCLAIMER not in self.description:
            self.description = self.description + '\n' + DISCLAIMER
        return self
class ApplyInput(Input):
    template_id: int
    start_date: date
class NodeInput(Input):
    status: Literal['未开始', '办理中', '已完成']
    planned_end_date: date | None = None
    actual_end_date: date | None = None
    notes: str = ''
    @model_validator(mode='after')
    def completion(self):
        if self.status == '已完成':
            self.actual_end_date = self.actual_end_date or date.today()
            if self.actual_end_date > date.today():
                raise ValueError('实际完成日期不能晚于今天')
        elif self.actual_end_date is not None:
            raise ValueError('未完成节点不能填写实际完成日期')
        return self
class SchemeInput(Input):
    year: int = Field(ge=1900, le=9999)
    name: str = Field(min_length=1, max_length=200)
    version_note: str = ''
class IndicatorInput(Input):
    scheme_id: int
    name: str = Field(min_length=1, max_length=200)
    definition: str = ''
    category: Literal['定量', '定性']
    company_id: int
    target: float | None = None
    actual: float | None = None
    unit: str = ''
    weight: Decimal = Field(ge=0, le=100, decimal_places=4)
    data_scope: str = ''
    calculation_rule: str = ''
    warning_threshold: float | None = Field(default=None, ge=0)
    updated_date: date | None = None
    rating: Literal['优', '良', '中', '差'] | None = None
    rating_notes: str = ''
    @model_validator(mode='after')
    def qualitative(self):
        if self.category == '定性' and any(v is not None for v in [self.target, self.actual, self.warning_threshold]):
            raise ValueError('定性指标只记录人工等级与说明，不能填写数值或阈值')
        if self.category == '定量' and (self.rating is not None or self.rating_notes):
            raise ValueError('定量指标不能填写定性评定')
        if self.category == '定量' and self.target is not None and self.actual is not None:
            if not isfinite(self.actual - self.target) or (self.target != 0 and not isfinite(self.actual / self.target * 100)):
                raise ValueError('数值超出可计算范围，请调整计量单位')
        if self.updated_date and self.updated_date > date.today():
            raise ValueError('数据更新日期不能晚于今天')
        return self
REPORT_TYPES = ['改革工作周报', '改革工作月报', '专项改革进展报告', '目标责任考核进展表', '领导汇报摘要']
class ReportInput(Input):
    report_type: Literal['改革工作周报', '改革工作月报', '专项改革进展报告', '目标责任考核进展表', '领导汇报摘要']
    period_start: date
    period_end: date
    project_ids: list[int] = Field(min_length=1)
    title: str = Field(default='', max_length=200)
    scheme_id: int | None = None
    draft_text: str | None = Field(default=None,max_length=20000)
    @model_validator(mode='after')
    def dates(self):
        if self.period_end < self.period_start:
            raise ValueError('周期结束不得早于开始')
        self.project_ids = list(dict.fromkeys(self.project_ids))
        return self
