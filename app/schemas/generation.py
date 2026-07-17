from typing import Literal

from pydantic import BaseModel, Field


class QATestCase(BaseModel):
    question: str = Field(min_length=1)
    expected_answer: str = Field(min_length=1)
    source_node_ids: list[int] = Field(min_length=1)


class QATestCases(BaseModel):
    test_cases: list[QATestCase] = Field(min_length=3, max_length=5)


class GenerationCreate(BaseModel):
    selection_id: int


class GenerationRead(BaseModel):
    id: str
    selection_id: int
    version_id: int
    status: Literal["current", "modified", "outdated"]
    test_cases: list[QATestCase]


class StalenessRead(BaseModel):
    generation_id: str
    status: Literal["current", "modified", "outdated"]
    summary: dict[str, int]
