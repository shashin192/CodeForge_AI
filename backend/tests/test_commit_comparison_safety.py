import unittest
from unittest.mock import patch

from app.services.agent_memory_service import AgentMemoryService


class TestCommitComparisonSafety(unittest.TestCase):

    def setUp(self):
        self.service = AgentMemoryService(db=None)

    def test_duplicate_findings_are_removed(self):
        findings = [
            {
                "title": "Missing error handling",
                "description": "Database errors are not handled.",
                "category": "database",
                "affected_files": ["database.js"],
                "evidence": [],
                "confidence": 0.80,
            },
            {
                "title": "Missing error handling",
                "description": "Database errors are not handled.",
                "category": "database",
                "affected_files": ["database.js"],
                "evidence": [],
                "confidence": 0.95,
            },
        ]

        unique, duplicates = self.service._deduplicate_findings(
            findings
        )

        self.assertEqual(len(unique), 1)
        self.assertEqual(duplicates, 1)
        self.assertEqual(unique[0]["confidence"], 0.95)

    def test_different_findings_are_preserved(self):
        findings = [
            {
                "title": "Database connection failure",
                "description": "Connection errors are not handled.",
                "category": "database",
                "affected_files": ["database.js"],
            },
            {
                "title": "Missing input validation",
                "description": "User input is not validated.",
                "category": "validation",
                "affected_files": ["server.js"],
            },
        ]

        unique, duplicates = self.service._deduplicate_findings(
            findings
        )

        self.assertEqual(len(unique), 2)
        self.assertEqual(duplicates, 0)

    def test_confidence_assessment_is_transparent(self):
        result = self.service._confidence_assessment({
            "confidence": 0.95,
            "affected_files": ["database.js"],
            "evidence": [
                {
                    "file_path": "database.js",
                    "code_snippet": "db.connect()",
                }
            ],
        })

        self.assertEqual(result["model_confidence"], 0.95)
        self.assertEqual(result["confidence_level"], "high")
        self.assertEqual(
            result["calibration_status"],
            "uncalibrated_model_score",
        )

    def test_absent_finding_is_not_marked_resolved(self):
        old_finding = {
            "title": "Missing error handling in database",
            "description": "Database connection errors are not handled.",
            "category": "database",
            "affected_files": ["database.js"],
            "evidence": [],
            "confidence": 0.9,
        }

        new_finding = {
            "title": "Missing input validation",
            "description": "User input is not validated.",
            "category": "validation",
            "affected_files": ["server.js"],
            "evidence": [],
            "confidence": 0.9,
        }

        old_record = {
            "commit_sha": "old",
            "snapshot_id": "snapshot-old",
            "agent_type": "bug",
            "findings": {"findings": [old_finding]},
        }

        new_record = {
            "commit_sha": "new",
            "snapshot_id": "snapshot-new",
            "agent_type": "bug",
            "findings": {"findings": [new_finding]},
        }

        with (
            patch.object(
                self.service,
                "get_findings_by_commit",
                side_effect=[[old_record], [new_record]],
            )
        ):
            result = self.service.compare_commits(
                repository_id="repository-1",
                old_commit_sha="old",
                new_commit_sha="new",
            )

        comparison = result["comparison"]

        self.assertEqual(len(comparison["not_detected"]), 1)
        self.assertEqual(len(comparison["resolved"]), 0)

        item = comparison["not_detected"][0]

        self.assertEqual(item["resolution_status"], "unverified")
        self.assertFalse(item["resolution_confirmed"])

    def test_possible_matches_are_one_to_one(self):
        old = {
            "title": "localStorage error handling",
            "description": "localStorage operations can throw errors.",
            "category": "runtime",
            "affected_files": ["storage.js"],
            "evidence": [],
        }

        new_a = {
            "title": "localStorage exceptions",
            "description": "Storage operations may throw exceptions.",
            "category": "runtime",
            "affected_files": ["storage.js"],
            "evidence": [],
        }

        new_b = {
            "title": "localStorage failure handling",
            "description": "Storage errors may occur during writes.",
            "category": "runtime",
            "affected_files": ["storage.js"],
            "evidence": [],
        }

        old_record = {
            "commit_sha": "old",
            "snapshot_id": "snapshot-old",
            "agent_type": "bug",
            "findings": {"findings": [old]},
        }

        new_record = {
            "commit_sha": "new",
            "snapshot_id": "snapshot-new",
            "agent_type": "bug",
            "findings": {"findings": [new_a, new_b]},
        }

        with patch.object(
            self.service,
            "get_findings_by_commit",
            side_effect=[[old_record], [new_record]],
        ):
            result = self.service.compare_commits(
                repository_id="repository-1",
                old_commit_sha="old",
                new_commit_sha="new",
            )

        comparison = result["comparison"]

        old_titles = [
            item["old"]["title"]
            for item in comparison["possible_matches"]
        ]

        self.assertEqual(len(old_titles), len(set(old_titles)))


if __name__ == "__main__":
    unittest.main()