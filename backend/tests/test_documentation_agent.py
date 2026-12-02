
import unittest

from app.agents.documentation_agent import (
    DocumentationAgent,
    DocumentationAgentError,
)

from app.schemas.documentation_findings import (
    DocumentationAnalysisResult,
    DocumentationEvidence,
    DocumentationFinding,
)


class TestDocumentationAgent(unittest.TestCase):

    def setUp(self):
        self.agent = DocumentationAgent.__new__(
            DocumentationAgent
        )

    def make_finding(
        self,
        snippet,
        line_number=2,
    ):

        return DocumentationFinding(
            title="Missing setup documentation",
            description=(
                "The project contains a configuration requirement "
                "that should be explained to developers."
            ),
            severity="medium",
            category="configuration_documentation",
            affected_files=["config.py"],
            evidence=[
                DocumentationEvidence(
                    file_path="config.py",
                    line_number=line_number,
                    code_snippet=snippet,
                    explanation=(
                        "This implementation detail should be documented."
                    ),
                )
            ],
            documentation_gap=(
                "The configuration requirement is not explained."
            ),
            suggested_documentation=(
                "Document the configuration option and its purpose."
            ),
            confidence=0.90,
        )

    def test_valid_json_response(self):

        response = (
            '{"summary": "Documentation review", "findings": []}'
        )

        result = self.agent._extract_json(response)

        self.assertEqual(
            result["summary"],
            "Documentation review",
        )

    def test_markdown_fenced_json_response(self):

        response = (
            '```json\n'
            '{"summary": "Documentation review", "findings": []}\n'
            '```'
        )

        result = self.agent._extract_json(response)

        self.assertEqual(
            result["summary"],
            "Documentation review",
        )

    def test_invalid_json_response(self):

        with self.assertRaises(DocumentationAgentError):
            self.agent._extract_json(
                "This is not JSON"
            )

    def test_valid_evidence_is_accepted(self):

        source = (
            "import os\n"
            "DATABASE_URL = os.getenv('DATABASE_URL')\n"
        )

        analysis = DocumentationAnalysisResult(
            summary="Configuration documentation review",
            findings=[
                self.make_finding(
                    "DATABASE_URL = os.getenv('DATABASE_URL')",
                    line_number=2,
                )
            ],
            files_analyzed=["config.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "config.py",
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
            "DATABASE_URL = os.getenv('DATABASE_URL')\n"
        )

        analysis = DocumentationAnalysisResult(
            summary="Configuration documentation review",
            findings=[
                self.make_finding(
                    "DATABASE_URL = os.getenv('SECRET_KEY')",
                    line_number=2,
                )
            ],
            files_analyzed=["config.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "config.py",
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

        analysis = DocumentationAnalysisResult(
            summary="Configuration documentation review",
            findings=[
                self.make_finding(
                    "DATABASE_URL = os.getenv('DATABASE_URL')",
                    line_number=2,
                )
            ],
            files_analyzed=["config.py"],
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
            "DATABASE_URL = os.getenv('DATABASE_URL')\n"
        )

        analysis = DocumentationAnalysisResult(
            summary="Configuration documentation review",
            findings=[
                self.make_finding(
                    "DATABASE_URL = os.getenv('DATABASE_URL')",
                    line_number=1,
                )
            ],
            files_analyzed=["config.py"],
            overall_confidence=0.90,
        )

        validated, report = (
            self.agent._validate_evidence(
                analysis,
                [
                    {
                        "path": "config.py",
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
