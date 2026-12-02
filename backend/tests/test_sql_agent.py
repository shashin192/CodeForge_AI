
import unittest

from app.agents.sql_agent import SQLAgent, SQLAgentError
from app.schemas.sql_findings import (
    SQLAnalysisResult,
    SQLFinding,
    SQLEvidence,
)


class TestSQLAgent(unittest.TestCase):

    def setUp(self):
        # Test validation logic without initializing database or GitHub clients.
        self.agent = SQLAgent.__new__(SQLAgent)

    def make_finding(self, snippet):
        return SQLFinding(
            title="Unsafe SQL query construction",
            description="SQL query is constructed using string concatenation.",
            severity="high",
            category="sql_injection",
            affected_files=["database.py"],
            evidence=[
                SQLEvidence(
                    file_path="database.py",
                    line_number=3,
                    code_snippet=snippet,
                    explanation="User input is inserted into the SQL query.",
                )
            ],
            suggested_fix="Use parameterized queries.",
            confidence=0.95,
        )

    def test_valid_json_response(self):
        response = '{"summary": "No issues", "findings": []}'
        result = self.agent._extract_json(response)
        self.assertEqual(result["summary"], "No issues")

    def test_markdown_fenced_json_response(self):
        response = '```json\n{"summary": "SQL review", "findings": []}\n```'
        result = self.agent._extract_json(response)
        self.assertEqual(result["summary"], "SQL review")

    def test_invalid_json_response(self):
        with self.assertRaises(SQLAgentError):
            self.agent._extract_json("This is not JSON")

    def test_valid_evidence_is_accepted(self):
        source = """
def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + user_id
    return db.execute(query)
"""
        analysis = SQLAnalysisResult(
            summary="Potential SQL injection",
            findings=[
                self.make_finding(
                    'query = "SELECT * FROM users WHERE id = " + user_id'
                )
            ],
            files_analyzed=["database.py"],
            overall_confidence=0.95,
        )

        validated, report = self.agent._validate_evidence(
            analysis,
            [{"path": "database.py", "content": source}],
        )

        self.assertEqual(len(validated.findings), 1)
        self.assertEqual(report["accepted_findings"], 1)
        self.assertEqual(report["rejected_findings"], 0)

    def test_fabricated_evidence_is_rejected(self):
        source = """
def get_user(user_id):
    return db.execute("SELECT * FROM users")
"""
        analysis = SQLAnalysisResult(
            summary="Potential SQL injection",
            findings=[
                self.make_finding(
                    'query = "SELECT * FROM users WHERE id = " + user_id'
                )
            ],
            files_analyzed=["database.py"],
            overall_confidence=0.90,
        )

        validated, report = self.agent._validate_evidence(
            analysis,
            [{"path": "database.py", "content": source}],
        )

        self.assertEqual(len(validated.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)

    def test_missing_source_file_rejects_finding(self):
        analysis = SQLAnalysisResult(
            summary="Potential SQL injection",
            findings=[
                self.make_finding(
                    'query = "SELECT * FROM users WHERE id = " + user_id'
                )
            ],
            files_analyzed=["database.py"],
            overall_confidence=0.90,
        )

        validated, report = self.agent._validate_evidence(
            analysis,
            [],
        )

        self.assertEqual(len(validated.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)


if __name__ == "__main__":
    unittest.main()
