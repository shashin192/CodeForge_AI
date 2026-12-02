
import unittest

from app.agents.bug_agent import BugAgent
from app.schemas.agent_findings import BugAnalysisResult


SOURCE_FILES = [
    {
        "file_path": "agents/farmerAgent.js",
        "content": (
            "const chatInput = document.getElementById('farmer-input');\n"
            "sendButton.addEventListener('click', sendMessage);\n"
            "chatContainer.appendChild(messageDiv);\n"
        ),
    },
    {
        "file_path": "database.js",
        "content": (
            "function saveData(data) {\n"
            "    localStorage.setItem('data', JSON.stringify(data));\n"
            "}\n"
        ),
    },
]


def make_analysis(findings):
    return BugAnalysisResult.model_validate({
        "summary": "Evidence validation test.",
        "findings": findings,
        "files_analyzed": [
            "agents/farmerAgent.js",
            "database.js",
        ],
        "files_not_analyzed": [],
        "limitations": [],
        "overall_confidence": 0.90,
    })


def make_finding(
    title,
    file_path,
    code_snippet,
    line_number=2,
):
    return {
        "title": title,
        "description": "Test finding description.",
        "severity": "high",
        "category": "Runtime error",
        "affected_files": [file_path],
        "evidence": [
            {
                "file_path": file_path,
                "line_number": line_number,
                "code_snippet": code_snippet,
                "explanation": "Test evidence explanation.",
            }
        ],
        "suggested_fix": "Correct the implementation.",
        "confidence": 0.90,
    }


class TestBugEvidenceValidation(unittest.TestCase):

    def test_valid_evidence_is_accepted(self):
        finding = make_finding(
            title="Undefined variable",
            file_path="agents/farmerAgent.js",
            code_snippet=(
                "sendButton.addEventListener('click', sendMessage);"
            ),
            line_number=2,
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 1)
        self.assertEqual(report["validated_findings"], 1)
        self.assertEqual(report["rejected_findings"], 0)

        print("PASS: Valid source evidence accepted.")

    def test_whitespace_variations_are_accepted(self):
        finding = make_finding(
            title="Undefined variable",
            file_path="./agents\\farmerAgent.js",
            code_snippet=(
                "sendButton.addEventListener(\n"
                "    'click', sendMessage\n"
                ");"
            ),
            line_number=2,
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 1)
        self.assertEqual(report["rejected_findings"], 0)

        print("PASS: Path and whitespace normalization works.")

    def test_nonexistent_file_is_rejected(self):
        finding = make_finding(
            title="Missing file",
            file_path="agents/missingAgent.js",
            code_snippet="someFunction();",
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)

        print("PASS: Nonexistent evidence file rejected.")

    def test_fabricated_code_snippet_is_rejected(self):
        finding = make_finding(
            title="Fabricated evidence",
            file_path="agents/farmerAgent.js",
            code_snippet="undefinedFunction.doesNotExist();",
            line_number=2,
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)

        print("PASS: Fabricated code snippet rejected.")

    def test_incorrect_line_number_is_rejected(self):
        finding = make_finding(
            title="Incorrect line",
            file_path="agents/farmerAgent.js",
            code_snippet="sendButton.addEventListener('click', sendMessage);",
            line_number=3,
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)

        print("PASS: Incorrect line number rejected.")

    def test_finding_without_evidence_is_rejected(self):
        finding = make_finding(
            title="Missing evidence",
            file_path="agents/farmerAgent.js",
            code_snippet="sendButton.addEventListener('click', sendMessage);",
        )

        finding["evidence"] = []

        result, report = BugAgent._validate_evidence(
            make_analysis([finding]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 0)
        self.assertEqual(report["rejected_findings"], 1)

        print("PASS: Finding without evidence rejected.")

    def test_valid_findings_are_preserved_when_others_fail(self):
        valid = make_finding(
            title="Valid finding",
            file_path="agents/farmerAgent.js",
            code_snippet="sendButton.addEventListener('click', sendMessage);",
        )

        invalid = make_finding(
            title="Invalid finding",
            file_path="agents/farmerAgent.js",
            code_snippet="fabricatedFunction();",
        )

        result, report = BugAgent._validate_evidence(
            make_analysis([valid, invalid]),
            SOURCE_FILES,
        )

        self.assertEqual(len(result.findings), 1)
        self.assertEqual(result.findings[0].title, "Valid finding")
        self.assertEqual(report["validated_findings"], 1)
        self.assertEqual(report["rejected_findings"], 1)

        self.assertTrue(result.limitations)

        print("PASS: Valid findings preserved; invalid findings rejected.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
