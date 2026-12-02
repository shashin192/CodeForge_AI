
from typing import Literal

from pydantic import BaseModel, Field


class SQLEvidence(BaseModel):
    file_path: str
    line_number: int | None = None
    code_snippet: str
    explanation: str


class SQLFinding(BaseModel):
    title: str
    description: str
    severity: Literal["critical", "high", "medium", "low"]
    category: Literal[
        "query_correctness",
        "sql_injection",
        "query_performance",
        "indexing",
        "schema_design",
        "transaction_safety",
        "connection_management",
        "database_practice",
    ]
    affected_files: list[str] = Field(default_factory=list)
    evidence: list[SQLEvidence] = Field(default_factory=list)
    suggested_fix: str
    confidence: float = Field(ge=0.0, le=1.0)


class SQLAnalysisResult(BaseModel):
    summary: str
    findings: list[SQLFinding] = Field(default_factory=list)
    files_analyzed: list[str] = Field(default_factory=list)
    files_not_analyzed: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    overall_confidence: float = Field(ge=0.0, le=1.0)
