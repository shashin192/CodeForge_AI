
import unittest

from app.agents.test_agent import (
    TestAgent,
    TestAgentError,
)
from app.schemas.test_findings import (
    TestAnalysisResult,
)


class TestTestAgent(unittest.TestCase):

    def setUp(self):

        self.agent = TestAgent.__new__(TestAgent)

    def test_valid_json_response(self):

        response = '{"summary": "Tests need improvement", "findings": [], "test_files_analyzed": [], "implementation_files_analyzed": [], "files_not_analyzed": [], "limitations": [], "overall_confidence": 0.8}'

        result = TestAgent._extract_json(response)

        self.assertEqual(
            result["summary"],
            "Tests need improvement",
        )

    def test_markdown_fenced_json_response(self):

        response = """
        ```json
        {
            "summary": "Analysis complete",
            "findings": []
        }
        ```
        """

        result = TestAgent._extract_json(response)

        self.assertEqual(
            result["summary"],
            "Analysis complete",
        )

    def test_invalid_json_response(self):

        with self.assertRaises(TestAgentError):
            TestAgent._extract_json(
                "This is not JSON"
            )

    def test_valid_evidence_is_accepted(self):

        source = """
def calculate_total(price, quantity):
    return price * quantity
"""

        self.assertTrue(
            TestAgent._verify_code_evidence(
                snippet="return price * quantity",
                source=source,
                expected_line=3,
            )
        )

    def test_fabricated_evidence_is_rejected(self):

        source = """
def calculate_total(price, quantity):
    return price * quantity
"""

        self.assertFalse(
            TestAgent._verify_code_evidence(
                snippet="return price + quantity",
                source=source,
            )
        )

    def test_wrong_line_number_is_rejected(self):

        source = """
def calculate_total(price, quantity):
    return price * quantity
"""

        self.assertFalse(
            TestAgent._verify_code_evidence(
                snippet="return price * quantity",
                source=source,
                expected_line=1,
            )
        )

    def test_missing_source_file_rejects_finding(self):

        result = TestAnalysisResult.model_validate({
            "summary": "A missing test was identified.",
            "findings": [
                {
                    "title": "Missing edge-case test",
                    "description": "The calculation has no boundary test.",
                    "severity": "medium",
                    "category": "missing_test",
                    "affected_files": ["app/calculator.py"],
                    "evidence": [
                        {
                            "file_path": "app/calculator.py",
                            "line_number": 2,
                            "code_snippet": "return price * quantity",
                            "explanation": "Calculation implementation."
                        }
                    ],
                    "testing_gap": "No boundary test was retrieved.",
                    "suggested_test": "Test zero and negative quantities.",
                    "confidence": 0.9
                }
            ],
            "test_files_analyzed": [],
            "implementation_files_analyzed": ["app/calculator.py"],
            "files_not_analyzed": [],
            "limitations": [],
            "overall_confidence": 0.9
        })

        validated, report = self.agent._validate_evidence(
            result,
            [],
        )

        self.assertEqual(len(validated.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)


if __name__ == "__main__":
    unittest.main()
