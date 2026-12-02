import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.graph.workflow import build_supervisor_workflow


class TestBugAgentWorkflow(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.repository = SimpleNamespace(
            id=uuid4(),
            full_name="shashin192/AI-farming",
        )

        self.snapshot = SimpleNamespace(
            id=uuid4(),
            commit_sha="f405b8036f40b6fbaad5d089934a45e296ce8d95",
        )

        self.agent_result = {
            "success": True,
            "repository_id": str(self.repository.id),
            "snapshot_id": str(self.snapshot.id),
            "commit_sha": self.snapshot.commit_sha,
            "agent_type": "bug",
            "source_file_count": 2,
            "source_failures": [],
            "analysis": {
                "summary": "One validated bug.",
                "findings": [
                    {
                        "title": "Test finding",
                        "confidence": 0.90,
                        "affected_files": ["app.js"],
                        "evidence": [
                            {
                                "file_path": "app.js",
                                "line_number": 1,
                                "code_snippet": "const value = 10;",
                            }
                        ],
                    }
                ],
                "files_analyzed": ["app.js"],
                "files_not_analyzed": [],
                "limitations": [],
                "overall_confidence": 0.90,
            },
            "evidence_validation": {
                "success": True,
                "total_findings": 1,
                "validated_findings": 1,
                "rejected_findings": 0,
            },
            "historical_records_used": 0,
        }

        self.fake_bug_agent = MagicMock()
        self.fake_bug_agent.analyze = AsyncMock(
            return_value=self.agent_result.copy()
        )

        self.fake_memory = MagicMock()

        self.fake_memory.save_findings.return_value = {
            "success": True,
            "finding_id": str(uuid4()),
        }

        self.fake_memory.get_previous_commit_sha.return_value = (
            "80c73f53250e44de53b446bc9532ad12980ce4c3"
        )

        self.fake_memory.compare_commits.return_value = {
            "success": True,
            "repository_id": str(self.repository.id),
            "summary": {
                "new": 1,
                "recurring": 0,
                "unchanged": 0,
                "not_detected": 0,
                "potentially_resolved": 0,
                "resolved": 0,
                "possible_matches": 0,
            },
            "comparison": {
                "new": [{"title": "Test finding"}],
                "recurring": [],
                "unchanged": [],
                "not_detected": [],
                "potentially_resolved": [],
                "resolved": [],
                "possible_matches": [],
            },
        }

    async def _build_and_run(self, previous_commit=True):

        if not previous_commit:
            self.fake_memory.get_previous_commit_sha.return_value = None

        async def fake_supervisor(state):
            return {
                "selected_agent": "bug",
                "needs_clarification": False,
                "status": "routed",
            }

        with (
            patch(
                "app.graph.workflow.SupervisorNode",
                return_value=fake_supervisor,
            ),
            patch(
                "app.graph.workflow.BugAgent",
                return_value=self.fake_bug_agent,
            ),
            patch(
                "app.graph.workflow.AgentMemoryService",
                return_value=self.fake_memory,
            ),
        ):
            workflow = build_supervisor_workflow(
                llm_service=MagicMock(),
                db=MagicMock(),
                github_client=MagicMock(),
                repository=self.repository,
                snapshot=self.snapshot,
            )

            return await workflow.ainvoke({
                "user_request": "Find bugs in this repository.",
                "selected_agent": "bug",
            })

    async def test_full_bug_agent_workflow(self):
        result = await self._build_and_run(
            previous_commit=True
        )

        self.assertEqual(result["status"], "completed")

        agent_result = result["agent_result"]

        self.assertTrue(agent_result["success"])
        self.assertTrue(agent_result["memory"]["success"])

        self.fake_bug_agent.analyze.assert_awaited_once()

        self.fake_memory.save_findings.assert_called_once()

        self.fake_memory.compare_commits.assert_called_once()

        self.assertEqual(
            agent_result["comparison"]["status"],
            "completed",
        )

        self.assertEqual(
            agent_result["comparison"]["summary"]["new"],
            1,
        )

    async def test_first_analysis_skips_comparison(self):
        result = await self._build_and_run(
            previous_commit=False
        )

        self.assertEqual(result["status"], "completed")

        self.fake_memory.save_findings.assert_called_once()

        self.fake_memory.compare_commits.assert_not_called()

        self.assertEqual(
            result["agent_result"]["comparison"]["status"],
            "no_previous_analysis",
        )

    async def test_memory_failure_does_not_discard_analysis(self):
        self.fake_memory.save_findings.side_effect = Exception(
            "Database unavailable"
        )

        result = await self._build_and_run(
            previous_commit=True
        )

        self.assertEqual(
            result["status"],
            "completed_memory_failed",
        )

        self.assertTrue(
            result["agent_result"]["success"]
        )

        self.assertFalse(
            result["agent_result"]["memory"]["success"]
        )

        self.fake_memory.compare_commits.assert_not_called()


if __name__ == "__main__":
    unittest.main()