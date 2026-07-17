from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Table(BaseModel):
    headers: list[str]
    rows: list[list[str]]


class ContentBlock(BaseModel):
    type: Literal["paragraph", "list", "table"]
    text: str | None = None
    items: list[str] | None = None
    table: Table | None = None


class Section(BaseModel):
    number: str | None = None
    title: str
    level: int = Field(ge=0)
    content: list[ContentBlock] = Field(default_factory=list)
    children: list["Section"] = Field(default_factory=list)


class VersionRead(BaseModel):
    id: int
    source_name: str
    version_label: str
    page_count: int
    document_hash: str
    previous_version_id: int | None
    diff_summary: dict
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NodeRead(BaseModel):
    id: int
    logical_id: str
    version_id: int
    parent_logical_id: str | None
    section_number: str | None
    title: str
    level: int
    position: int
    content: str
    tables: list
    content_hash: str
    model_config = ConfigDict(from_attributes=True)


class NodeDetail(NodeRead):
    children: list[NodeRead] = Field(default_factory=list)


class NodeChangeRead(BaseModel):
    node_id: int
    logical_id: str
    changed: bool
    previous_version_id: int | None
    summary: str
    diff_preview: list[str] = Field(default_factory=list)


class IngestionRead(BaseModel):
    version: VersionRead
    nodes_created: int
    persistence: Literal["mongodb", "sqlite"]


class SelectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    version_id: int
    node_ids: list[int] = Field(min_length=1)


class SelectionRead(SelectionCreate):
    id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
