from typing import Literal

from pydantic import BaseModel, Field


class ReviewEvidence(BaseModel):
    file_path: str
    line_number: int | None = None
    code_snippet: str
    explanation: str


class ReviewFinding(BaseModel):
    title: str
    description: str
    severity: Literal["high", "medium", "low"]
    category: Literal[
        "maintainability",
        "readability",
        "performance",
        "code_duplication",
        "design",
        "coding_practice",
        "accessibility",
        "documentation",
    ]
    affected_files: list[str] = Field(default_factory=list)
    evidence: list[ReviewEvidence] = Field(default_factory=list)
    suggested_improvement: str
    confidence: float = Field(ge=0.0, le=1.0)


class ReviewAnalysisResult(BaseModel):
    summary: str
    findings: list[ReviewFinding] = Field(default_factory=list)
    files_analyzed: list[str] = Field(default_factory=list)
    files_not_analyzed: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    overall_confidence: float = Field(ge=0.0, le=1.0)