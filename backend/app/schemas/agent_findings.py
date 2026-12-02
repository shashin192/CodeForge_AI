
from typing import Literal

from pydantic import BaseModel, Field


class CodeEvidence(BaseModel):
    file_path: str
    line_number: int | None = None
    code_snippet: str
    explanation: str


class BugFinding(BaseModel):
    title: str
    description: str

    severity: Literal[
        "critical",
        "high",
        "medium",
        "low",
    ]

    category: str

    affected_files: list[str] = Field(default_factory=list)

    evidence: list[CodeEvidence] = Field(default_factory=list)

    suggested_fix: str

    confidence: float = Field(ge=0.0, le=1.0)


class BugAnalysisResult(BaseModel):
    summary: str

    findings: list[BugFinding] = Field(default_factory=list)

    files_analyzed: list[str] = Field(default_factory=list)

    files_not_analyzed: list[str] = Field(default_factory=list)

    limitations: list[str] = Field(default_factory=list)

    overall_confidence: float = Field(ge=0.0, le=1.0)
