from pydantic import BaseModel, Field


class SetupIn(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class CaseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    sensitivity: str


class CasePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    status: str | None = None
    due_at: str | None = None
    sensitivity: str | None = None
    sensitivity_reason: str | None = None
    clear_reason: bool = False
    facts: str | None = None
    judgment: str | None = None
    tags: list[str] | None = None


class ItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_at: str | None = None
    draft_id: str | None = None


class ItemPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    due_at: str | None = None
    status: str | None = None
    draft_id: str | None = None
    clear_draft: bool = False


class ImportIn(BaseModel):
    paths: list[str] = Field(min_length=1)
    kind: str = "other"


class MaterialPatch(BaseModel):
    kind: str | None = None
    sensitivity_override: str | None = None
    clear_override: bool = False


class ImportRootIn(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class DraftCreate(BaseModel):
    title: str = ""
    doc_kind: str = "other"


class DraftSave(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    doc_kind: str | None = None
    recipient: str | None = Field(default=None, max_length=200)
    signer: str | None = Field(default=None, max_length=200)
    sign_date: str | None = Field(default=None, max_length=40)
    body: str | None = None


class VersionIn(BaseModel):
    label: str = ""
    note: str = ""


class RestoreIn(BaseModel):
    version_id: str


class ExportIn(BaseModel):
    format: str


class AdoptIn(BaseModel):
    text: str = Field(min_length=1)


class TrainingIn(BaseModel):
    type: str
    input: str = ""
    output: str = ""
    takeaway: str = ""
    draft_id: str | None = None
    status: str = "open"


class TrainingPatch(BaseModel):
    input: str | None = None
    output: str | None = None
    takeaway: str | None = None
    status: str | None = None


class AiRunIn(BaseModel):
    purpose: str
    input: str = ""
    draft_id: str | None = None
    material_ids: list[str] = []
    use_cloud: bool = False
    cloud_confirmed: bool = False
    endpoint_id: str | None = None


class DraftAiIn(BaseModel):
    input: str = ""
    material_ids: list[str] = []
    use_cloud: bool = False
    cloud_confirmed: bool = False
    endpoint_id: str | None = None


class UsageIn(BaseModel):
    type: str
    case_id: str = ""
    draft_id: str = ""


class CloudIn(BaseModel):
    enabled: bool


class EndpointIn(BaseModel):
    kind: str | None = None
    base_url: str | None = None
    model: str | None = None
    billing: str | None = None
    enabled: bool | None = None


class ApproveIn(BaseModel):
    note: str = ""


class SecretIn(BaseModel):
    api_key: str = ""


class ProbeIn(BaseModel):
    endpoint_id: str | None = None
