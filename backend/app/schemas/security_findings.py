
from typing import Literal

from pydantic import BaseModel, Field


class SecurityEvidence(BaseModel):
    file_path: str
    line_number: int | None = None
    code_snippet: str
    explanation: str


class SecurityFinding(BaseModel):
    title: str
    description: str

    severity: Literal[
        "critical",
        "high",
        "medium",
        "low",
        "informational",
    ]

    category: Literal[
        "injection",
        "authentication",
        "authorization",
        "secrets_exposure",
        "cryptography",
        "insecure_configuration",
        "path_traversal",
        "unsafe_file_handling",
        "dependency_security",
        "data_exposure",
        "session_security",
        "other",
    ]

    affected_files: list[str] = Field(default_factory=list)
    evidence: list[SecurityEvidence] = Field(default_factory=list)

    attack_scenario: str
    suggested_fix: str

    confidence: float = Field(ge=0.0, le=1.0)


class SecurityAnalysisResult(BaseModel):
    summary: str

    findings: list[SecurityFinding] = Field(
        default_factory=list
    )

    files_analyzed: list[str] = Field(
        default_factory=list
    )

    files_not_analyzed: list[str] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )

    overall_confidence: float = Field(
        ge=0.0,
        le=1.0,
    )
