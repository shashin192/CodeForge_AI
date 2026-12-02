
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TestEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(
        min_length=1,
        description="Exact repository-relative path of a retrieved source file.",
    )

    line_number: int | None = Field(
        default=None,
        ge=1,
        description="Verified source line number, or null when unavailable.",
    )

    code_snippet: str = Field(
        min_length=1,
        description="Exact, contiguous source-code excerpt.",
    )

    explanation: str = Field(
        min_length=1,
        description="Explanation of how the source excerpt supports the finding.",
    )


class TestFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)

    description: str = Field(min_length=1)

    severity: Literal[
        "critical",
        "high",
        "medium",
        "low",
        "informational",
    ]

    category: Literal[
        "missing_test",
        "weak_assertion",
        "incorrect_test",
        "untested_edge_case",
        "untested_error_path",
        "test_implementation_mismatch",
        "mocking_issue",
        "fixture_issue",
        "test_isolation",
        "flaky_test_risk",
        "boundary_condition",
        "other",
    ]

    affected_files: list[str] = Field(
        min_length=1,
        description="Retrieved source files directly supporting the finding.",
    )

    evidence: list[TestEvidence] = Field(
        min_length=1,
        description="At least one source-verified evidence item.",
    )

    testing_gap: str = Field(min_length=1)

    suggested_test: str = Field(min_length=1)

    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Explicit model-estimated confidence for this finding.",
    )


class TestAnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1)

    findings: list[TestFinding] = Field(
        default_factory=list
    )

    test_files_analyzed: list[str] = Field(
        default_factory=list
    )

    implementation_files_analyzed: list[str] = Field(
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
        description="Explicit model-estimated confidence in the overall analysis.",
    )
