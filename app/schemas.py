from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


#модели входных и выходных данных
Name = Annotated[str, Field(min_length=1, max_length=200)]
Program = Annotated[str, Field(min_length=1, max_length=150)]
Document = Annotated[str, Field(min_length=1, max_length=100)]
Score = Annotated[int, Field(ge=0, le=300)]


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: Name
    email: Name
    program: Program
    education_document: Document
    score: Score


class ActionData(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    comment: str | None = None
    full_name: Name | None = None
    email: Name | None = None
    program: Program | None = None
    education_document: Document | None = None
    score: Score | None = None
    documents_ok: bool | None = None


class ApplicationOut(ApplicationCreate):
    id: UUID
    number: str
    status: str
    created_at: datetime
    updated_at: datetime
    documents_ok: bool | None
    scores_ok: bool | None


class ApplicationList(BaseModel):
    items: list[ApplicationOut]
    total: int


class HistoryOut(BaseModel):
    id: int
    application_id: UUID
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime


class HealthOut(BaseModel):
    status: str
    db: str


class ErrorOut(BaseModel):
    error: str
    detail: str
