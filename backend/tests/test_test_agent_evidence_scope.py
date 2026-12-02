"""Regression tests for Test Agent batch-scoped evidence validation.

Run from the backend directory:
    pytest -q tests/test_test_agent_evidence_scope.py
"""
import pytest

from app.agents.test_agent import TestAgent as CodeForgeTestAgent
from app.schemas.test_findings import (
    TestAnalysisResult as AnalysisResult,
    TestEvidence as Evidence,
    TestFinding as Finding,
)


def _finding(category, path, snippet, line=None, affected=None):
    return Finding(
        title="Evidence-backed test finding",
        description="A test behavior needs review.",
        severity="medium",
        category=category,
        affected_files=affected or [path],
        evidence=[
            Evidence(
                file_path=path,
                line_number=line,
                code_snippet=snippet,
                explanation="The quoted source supports this observation.",
            )
        ],
        testing_gap="The behavior is not adequately verified.",
        suggested_test="Add a focused regression test.",
        confidence=0.7,
    )


def _result(finding):
    return AnalysisResult(
        summary="Test analysis.",
        findings=[finding],
        overall_confidence=0.7,
    )


def test_prompt_sources_are_scoped_to_the_current_batch():
    batch = {
        "test_files": [
            {"path": "tests/test_alpha.py", "content": "def test_alpha():\n    assert 1 == 1\n"}
        ],
        "implementation_files": [
            {"path": "app/alpha.py", "content": "def alpha():\n    return 1\n"}
        ],
    }

    sources = CodeForgeTestAgent._get_batch_prompt_sources(batch)

    assert {item["path"] for item in sources} == {
        "tests/test_alpha.py",
        "app/alpha.py",
    }
    assert all(item["content"] for item in sources)


def test_prompt_sources_respect_compact_retry_implementation_budget():
    batch = {
        "test_files": [],
        "implementation_files": [
            {"path": "app/large.py", "content": "x" * 5000}
        ],
    }

    sources = CodeForgeTestAgent._get_batch_prompt_sources(batch, compact=True)

    assert len(sources) == 1
    assert len(sources[0]["content"]) <= 1200


def test_finding_cannot_cite_a_file_from_another_batch():
    agent = CodeForgeTestAgent.__new__(CodeForgeTestAgent)
    finding = _finding(
        "weak_assertion",
        "tests/test_beta.py",
        "assert result == expected",
    )
    result, report = agent._validate_evidence(
        _result(finding),
        [
            {
                "path": "tests/test_alpha.py",
                "content": "def test_alpha():\n    assert True\n",
            }
        ],
    )

    assert result.findings == []
    assert report["rejected_findings"] == 1
    assert "not retrieved" in " ".join(report["rejection_reasons"]).lower()


def test_exact_test_evidence_is_accepted():
    agent = CodeForgeTestAgent.__new__(CodeForgeTestAgent)
    source = "def test_value():\n    assert result == expected\n"
    finding = _finding(
        "weak_assertion",
        "tests/test_value.py",
        "assert result == expected",
        line=2,
    )

    result, report = agent._validate_evidence(
        _result(finding),
        [{"path": "tests/test_value.py", "content": source}],
    )

    assert len(result.findings) == 1
    assert report["accepted_findings"] == 1
    assert report["rejected_findings"] == 0


def test_incorrect_line_number_is_rejected():
    agent = CodeForgeTestAgent.__new__(CodeForgeTestAgent)
    source = "def test_value():\n    assert result == expected\n"
    finding = _finding(
        "weak_assertion",
        "tests/test_value.py",
        "assert result == expected",
        line=1,
    )

    result, report = agent._validate_evidence(
        _result(finding),
        [{"path": "tests/test_value.py", "content": source}],
    )

    assert result.findings == []
    assert report["rejected_findings"] == 1


def test_missing_test_requires_implementation_evidence():
    agent = CodeForgeTestAgent.__new__(CodeForgeTestAgent)
    finding = _finding(
        "missing_test",
        "tests/test_value.py",
        "assert result == expected",
    )

    result, report = agent._validate_evidence(
        _result(finding),
        [
            {
                "path": "tests/test_value.py",
                "content": "assert result == expected\n",
            }
        ],
    )

    assert result.findings == []
    assert report["rejected_findings"] == 1
    assert any(
        "implementation source evidence" in reason.lower()
        for reason in report["rejection_reasons"]
    )


def test_test_implementation_mismatch_requires_both_source_roles():
    agent = CodeForgeTestAgent.__new__(CodeForgeTestAgent)
    finding = Finding(
        title="Mismatch",
        description="Test and implementation differ.",
        severity="medium",
        category="test_implementation_mismatch",
        affected_files=["tests/test_value.py", "app/value.py"],
        evidence=[
            Evidence(
                file_path="tests/test_value.py",
                line_number=1,
                code_snippet="assert value == 1",
                explanation="Test expectation.",
            ),
            Evidence(
                file_path="app/value.py",
                line_number=1,
                code_snippet="return 2",
                explanation="Implementation result.",
            ),
        ],
        testing_gap="Mismatch needs investigation.",
        suggested_test="Add a behavior-focused test.",
        confidence=0.6,
    )

    result, report = agent._validate_evidence(
        _result(finding),
        [
            {"path": "tests/test_value.py", "content": "assert value == 1\n"},
            {"path": "app/value.py", "content": "return 2\n"},
        ],
    )

    assert len(result.findings) == 1
    assert report["accepted_findings"] == 1


def test_deployment_module_is_not_classified_as_application_implementation():
    assert not CodeForgeTestAgent._is_implementation_path(
        "backend/ignition/modules/Lock.js"
    )
    assert CodeForgeTestAgent._is_implementation_path(
        "backend/contracts/NewsRegistry.sol"
    )
