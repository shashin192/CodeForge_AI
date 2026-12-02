import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.agents.review_agent import ReviewAgent, ReviewAgentError


class TestReviewAgent(unittest.IsolatedAsyncioTestCase):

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
                "content": (
                    "function calculateTotal(items) {\n"
                    "return items.reduce((a, b) => a + b, 0);\n"
                    "}\n"
                ),
            }
        ]

        self.analysis = {
            "summary": "A maintainability improvement was identified.",
            "findings": [
                {
                    "title": "Missing function documentation",
                    "description": (
                        "The function does not explain its purpose "
                        "or expected input."
                    ),
                    "severity": "low",
                    "category": "documentation",
                    "affected_files": ["app.js"],
                    "evidence": [
                        {
                            "file_path": "app.js",
                            "line_number": 1,
                            "code_snippet": (
                                "function calculateTotal(items) {"
                            ),
                            "explanation": (
                                "The function has no accompanying documentation."
                            ),
                        }
                    ],
                    "suggested_improvement": (
                        "Add a short function description and parameter details."
                    ),
                    "confidence": 0.90,
                }
            ],
            "files_analyzed": ["app.js"],
            "files_not_analyzed": [],
            "limitations": [],
            "overall_confidence": 0.90,
        }

        self.agent = ReviewAgent(
            db=MagicMock(),
            github_client=MagicMock(),
            llm_service=MagicMock(),
        )

        self.agent.context_service.build_context = AsyncMock(
            return_value={
                "success": True,
                "repository_knowledge": {
                    "context_text": "Repository context."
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

    async def test_valid_review_analysis(self):

        with patch(
            "app.agents.review_agent.get_prompt",
            side_effect=lambda name: (
                "Review system prompt."
                if name == "review_agent_system"
                else "{user_request}"
            ),
        ):
            result = await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Review code quality.",
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["agent_type"], "review")
        self.assertEqual(
            result["evidence_validation"]["validated_findings"],
            1,
        )
        self.assertEqual(
            len(result["analysis"]["findings"]),
            1,
        )

        self.agent.llm.generate.assert_awaited_once()

    async def test_fabricated_evidence_rejected(self):

        invalid = {
            **self.analysis,
            "findings": [
                {
                    **self.analysis["findings"][0],
                    "evidence": [
                        {
                            "file_path": "app.js",
                            "line_number": 1,
                            "code_snippet": "deleteAllProductionData()",
                            "explanation": "Fabricated evidence.",
                        }
                    ],
                }
            ],
        }

        self.agent.llm.generate = AsyncMock(
            return_value=invalid
        )

        with patch(
            "app.agents.review_agent.get_prompt",
            side_effect=lambda name: (
                "Review system prompt."
                if name == "review_agent_system"
                else "{user_request}"
            ),
        ):
            result = await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Review code quality.",
            )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["evidence_validation"]["rejected_findings"],
            1,
        )
        self.assertEqual(
            result["analysis"]["findings"],
            [],
        )

    async def test_missing_source_fails_safely(self):

        self.agent.context_service.build_context = AsyncMock(
            return_value={
                "success": True,
                "repository_knowledge": {},
                "source_files": [],
                "source_failures": [],
            }
        )

        with self.assertRaises(ReviewAgentError):
            await self.agent.analyze(
                repository=self.repository,
                snapshot=self.snapshot,
                user_request="Review code quality.",
            )

        self.agent.llm.generate.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()