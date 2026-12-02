
from typing import Literal

from pydantic import BaseModel, Field


class DocumentationEvidence(BaseModel):
    file_path: str
    line_number: int | None = None
    code_snippet: str
    explanation: str


class DocumentationFinding(BaseModel):
    title: str
    description: str

    severity: Literal[
        "high",
        "medium",
        "low",
        "informational",
    ]

    category: Literal[
        "readme_completeness",
        "setup_documentation",
        "api_documentation",
        "code_documentation",
        "architecture_documentation",
        "configuration_documentation",
        "documentation_accuracy",
        "developer_onboarding",
        "usage_examples",
        "other",
    ]

    affected_files: list[str] = Field(
        default_factory=list
    )

    evidence: list[DocumentationEvidence] = Field(
        default_factory=list
    )

    documentation_gap: str
    suggested_documentation: str

    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )


class DocumentationAnalysisResult(BaseModel):
    summary: str

    findings: list[DocumentationFinding] = Field(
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
