"""Pydantic models: the strict contract between the pipeline, the API and the UI."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Priority = Literal["High", "Medium", "Low"]
Dimension = Literal["Scope", "Users", "Tech", "Timeline", "Budget"]


class Requirement(BaseModel):
    id: str
    text: str
    quote: str = ""  # verbatim snippet from the client's text (request or reply)
    source: str = "Original request"
    dimension: str = "Scope"
    line: Optional[int] = None


class Assumption(BaseModel):
    id: str
    text: str
    reason: str = ""


class Ambiguity(BaseModel):
    id: str
    quote: str = ""
    term: str = ""
    issue: str
    line: Optional[int] = None
    source: str = "Original request"


class MissingItem(BaseModel):
    id: str
    item_id: str
    dimension: str
    label: str
    priority: Priority
    why: str = ""


class Question(BaseModel):
    id: str
    item_id: str = ""  # "" => a custom question added by the user
    priority: Priority = "Medium"
    text: str
    status: Literal["open", "answered"] = "open"
    answer: str = ""
    answer_source: str = ""
    selected: bool = True


class Deliverable(BaseModel):
    id: str
    text: str
    status: Literal["stated", "suggested"] = "suggested"
    quote: str = ""
    checked: bool = False


class CoverageItem(BaseModel):
    item_id: str
    dimension: str
    label: str
    priority: Priority
    covered: bool
    evidence: str = ""


class Clarity(BaseModel):
    score: int = 0
    label: str = ""
    dimensions: dict[str, int] = Field(default_factory=dict)
    items: list[CoverageItem] = Field(default_factory=list)


class Reply(BaseModel):
    n: int
    text: str


class CustomItem(BaseModel):
    id: str
    dimension: Dimension = "Scope"
    label: str = Field(min_length=1, max_length=120)
    priority: Priority = "Medium"
    keywords: str = Field(default="", max_length=300)  # comma-separated, match the start of words
    question: str = Field(default="", max_length=300)


class Brief(BaseModel):
    project_type: str = "Web App"
    detected_type: str = ""
    goal: str = ""
    original_request: str
    requirements: list[Requirement] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    ambiguities: list[Ambiguity] = Field(default_factory=list)
    missing: list[MissingItem] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    deliverables: list[Deliverable] = Field(default_factory=list)
    clarity: Clarity = Field(default_factory=Clarity)
    replies: list[Reply] = Field(default_factory=list)
    dismissed: list[str] = Field(default_factory=list)
    disabled_items: list[str] = Field(default_factory=list)  # checklist items the user switched off
    custom_items: list[CustomItem] = Field(default_factory=list)  # checklist items the user added
    stats: dict[str, int] = Field(default_factory=dict)  # e.g. ai_ungrounded_dropped
    engine: str = "rules"
    notes: list[str] = Field(default_factory=list)  # warnings (e.g. dropped claims)
    log: list[str] = Field(default_factory=list)  # activity history


# ---- API request bodies -------------------------------------------------

class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=10, max_length=20000)
    project_type: str = "auto"
    engine: Literal["auto", "rules", "gemini"] = "auto"


class ProjectCreate(BaseModel):
    brief: "Brief"
    title: str = Field(default="", max_length=200)


class ProjectSave(BaseModel):
    brief: "Brief"
    title: Optional[str] = Field(default=None, max_length=200)
    snapshot: Optional[str] = Field(default=None, max_length=200)  # None = no version; "" = unlabeled version


class ShareRequest(BaseModel):
    enabled: bool = True


class BenchRequest(BaseModel):
    engine: Literal["rules", "gemini"] = "rules"
    index: int = Field(ge=0, le=200)


class MergeRequest(BaseModel):
    brief: Brief
    reply_text: str = Field(min_length=3, max_length=20000)


ProjectCreate.model_rebuild()
ProjectSave.model_rebuild()


# ---- Shape the LLM must return (validated before anything reaches the UI) ----

class LLMRequirement(BaseModel):
    text: str
    quote: str
    dimension: Dimension = "Scope"


class LLMAmbiguity(BaseModel):
    quote: str
    issue: str


class LLMDeliverable(BaseModel):
    text: str
    quote: str


class LLMExtraction(BaseModel):
    goal: str = ""
    requirements: list[LLMRequirement] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    ambiguities: list[LLMAmbiguity] = Field(default_factory=list)
    deliverables: list[LLMDeliverable] = Field(default_factory=list)
