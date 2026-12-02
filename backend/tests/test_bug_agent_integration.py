import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.agents.bug_agent import BugAgent, BugAgentError


class TestBugAgentIntegration(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.repository = SimpleNamespace(
            id=uuid4(),
            full_name="shashin192/AI-farming",
        )

        self.snapshot = SimpleNamespace(
            id=uuid4(),
            commit_sha="f405b8036f40b6fbaad5d089934a45e296ce8d95",
        )

        self.source_files = [
            {
                "file_path": "app.js",
                "content": "const value = 10;\nconsole.log(value);\n",
            }
        ]

        self.analysis = {
            "summary": "One potential bug identified.",
            "findings": [
                {
                    "title": "Potential variable issue",
                    "description": "A variable is used in this source.",
                    "severity": "low",
                    "category": "runtime",
                    "affected_files": ["app.js"],
                    "evidence": [
                        {
                            "file_path": "app.js",
                            "line_number": 1,
                            "code_snippet": "const value = 10;",
                            "explanation": "Source evidence.",
                        }
                    ],
                    "suggested_fix": "Review variable usage.",
                    "confidence": 0.90,
                }
            ],
            "files_analyzed": ["app.js"],
            "files_not_analyzed": [],
            "limitations": [],
            "overall_confidence": 0.90,
        }

        self.agent = BugAgent(
            db=MagicMock(),
            github_client=MagicMock(),
            llm_service=MagicMock(),
        )

        self.agent.context_service.build_context = AsyncMock(
            return_value={
                "success": True,
                "repository_knowledge": {
                    "context_text": "Repository knowledge."
                },
                "source_files": self.source_files,
                "source_failures": [],
            }
        )

        self.agent.memory_service.get_historical_findings = MagicMock(
            return_value=[]
        )

        self.agent.llm.generate = AsyncMock(
            return_value=self.analysis
        )

    async def test_valid_analysis_and_evidence(self):
        with patch(
            "app.agents.bug_agent.get_prompt",
            side_effect=lambda name: (
                "Analyze bugs."
                if name == "bug_agent_system"
                else "{user_request}"
            ),
        ):
            result = await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Find bugs in this repository.",
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["agent_type"], "bug")
        self.assertEqual(result["source_file_count"], 1)
        self.assertEqual(
            result["evidence_validation"]["validated_findings"],
            1,
        )
        self.assertEqual(
            result["evidence_validation"]["rejected_findings"],
            0,
        )
        self.assertEqual(len(result["analysis"]["findings"]), 1)

        self.agent.llm.generate.assert_awaited_once()

    async def test_fabricated_evidence_is_rejected(self):
        invalid_analysis = {
            **self.analysis,
            "findings": [
                {
                    **self.analysis["findings"][0],
                    "evidence": [
                        {
                            "file_path": "app.js",
                            "line_number": 1,
                            "code_snippet": "database.deleteAllUsers()",
                            "explanation": "Fabricated source evidence.",
                        }
                    ],
                }
            ],
        }

        self.agent.llm.generate = AsyncMock(
            return_value=invalid_analysis
        )

        with patch(
            "app.agents.bug_agent.get_prompt",
            side_effect=lambda name: (
                "Analyze bugs."
                if name == "bug_agent_system"
                else "{user_request}"
            ),
        ):
            result = await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Find bugs in this repository.",
            )

        self.assertTrue(result["success"])

        self.assertEqual(
            result["evidence_validation"]["rejected_findings"],
            1,
        )

        self.assertEqual(
            result["evidence_validation"]["validated_findings"],
            0,
        )

        self.assertEqual(
            len(result["analysis"]["findings"]),
            0,
        )

        self.assertFalse(
            result["evidence_validation"]["success"]
        )

    async def test_invalid_llm_json_fails_safely(self):
        self.agent.llm.generate = AsyncMock(
            return_value="This is not valid JSON"
        )

        with patch(
            "app.agents.bug_agent.get_prompt",
            side_effect=lambda name: (
                "Analyze bugs."
                if name == "bug_agent_system"
                else "{user_request}"
            ),
        ):
            with self.assertRaises(BugAgentError):
                await self.agent.analyze(
                    repository=self.repository,
                    snapshot=self.snapshot,
                    user_request="Find bugs in this repository.",
                )

    async def test_missing_source_files_fails_safely(self):
        self.agent.context_service.build_context = AsyncMock(
            return_value={
                "success": True,
                "repository_knowledge": {},
                "source_files": [],
                "source_failures": [],
            }
        )

        with self.assertRaises(BugAgentError):
            await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Find bugs in this repository.",
            )

        self.agent.llm.generate.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()