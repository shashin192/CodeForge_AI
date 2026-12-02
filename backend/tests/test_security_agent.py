
import unittest

from app.agents.security_agent import (
    SecurityAgent,
    SecurityAgentError,
)

from app.schemas.security_findings import (
    SecurityAnalysisResult,
    SecurityEvidence,
    SecurityFinding,
)


class TestSecurityAgent(unittest.TestCase):

    def setUp(self):
        self.agent = SecurityAgent.__new__(
            SecurityAgent
        )

    def make_finding(
        self,
        snippet,
        line_number=2,
    ):

        return SecurityFinding(
            title="Potential command injection",
            description=(
                "Untrusted input is passed into a shell command."
            ),
            severity="high",
            category="injection",
            affected_files=["app.py"],
            evidence=[
                SecurityEvidence(
                    file_path="app.py",
                    line_number=line_number,
                    code_snippet=snippet,
                    explanation=(
                        "User-controlled input reaches command execution."
                    ),
                )
            ],
            attack_scenario=(
                "An attacker may influence the command argument "
                "if the input is attacker-controlled."
            ),
            suggested_fix=(
                "Avoid shell execution and use safe argument handling."
            ),
            confidence=0.90,
        )

    def test_valid_json_response(self):

        response = (
            '{"summary": "Security review", "findings": []}'
        )

        result = self.agent._extract_json(
            response
        )

        self.assertEqual(
            result["summary"],
            "Security review",
        )

    def test_markdown_fenced_json_response(self):

        response = (
            '```json\n'
            '{"summary": "Security review", "findings": []}\n'
            '```'
        )

        result = self.agent._extract_json(
            response
        )

        self.assertEqual(
            result["summary"],
            "Security review",
        )

    def test_invalid_json_response(self):

        with self.assertRaises(SecurityAgentError):
            self.agent._extract_json(
                "This is not JSON"
            )

    def test_valid_evidence_is_accepted(self):

        source = (
            "import os\n"
            "os.system(user_input)\n"
        )

        analysis = SecurityAnalysisResult(
            summary="Potential command injection",
            findings=[
                self.make_finding(
                    "os.system(user_input)",
                    line_number=2,
                )
            ],
            files_analyzed=["app.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "app.py",
                        "content": source,
                    }
                ],
            )
        )

        self.assertEqual(
            len(validated.findings),
            1,
        )

        self.assertEqual(
            report["accepted_findings"],
            1,
        )

        self.assertEqual(
            report["rejected_findings"],
            0,
        )

    def test_fabricated_evidence_is_rejected(self):

        source = (
            "import os\n"
            "os.system('safe-command')\n"
        )

        analysis = SecurityAnalysisResult(
            summary="Potential command injection",
            findings=[
                self.make_finding(
                    "os.system(user_input)",
                    line_number=2,
                )
            ],
            files_analyzed=["app.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "app.py",
                        "content": source,
                    }
                ],
            )
        )

        self.assertEqual(
            len(validated.findings),
            0,
        )

        self.assertEqual(
            report["rejected_findings"],
            1,
        )

    def test_missing_source_file_rejects_finding(self):

        analysis = SecurityAnalysisResult(
            summary="Potential command injection",
            findings=[
                self.make_finding(
                    "os.system(user_input)",
                    line_number=2,
                )
            ],
            files_analyzed=["app.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [],
            )
        )

        self.assertEqual(
            len(validated.findings),
            0,
        )

        self.assertEqual(
            report["rejected_findings"],
            1,
        )

    def test_wrong_line_number_is_rejected(self):

        source = (
            "import os\n"
            "os.system(user_input)\n"
        )

        analysis = SecurityAnalysisResult(
            summary="Potential command injection",
            findings=[
                self.make_finding(
                    "os.system(user_input)",
                    line_number=1,
                )
            ],
            files_analyzed=["app.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "app.py",
                        "content": source,
                    }
                ],
            )
        )

        self.assertEqual(
            len(validated.findings),
            0,
        )

        self.assertEqual(
            report["rejected_findings"],
            1,
        )


if __name__ == "__main__":
    unittest.main()
