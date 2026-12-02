
import unittest
from types import SimpleNamespace
from unittest.mock import patch


from app.graph.workflow import build_supervisor_workflow


class FakeSupervisor:
    """Deterministically routes the request to the Test Agent."""

    def __init__(self, llm_service):
        self.llm_service = llm_service

    async def __call__(self, state):
        return {
            "selected_agent": "test",
            "routing_reason": "The request concerns test coverage.",
            "routing_confidence": 0.99,
            "needs_clarification": False,
            "status": "routed",
            "error": "",
        }


class FakeMemoryService:
    """Records persistence and commit-comparison operations."""

    def __init__(self):
        self.saved_findings = []
        self.comparison_calls = []

    def get_previous_commit_sha(
        self,
        repository_id,
        current_snapshot_id,
        agent_type,
    ):
        return "a" * 40

    def save_findings(
        self,
        repository_id,
        snapshot_id,
        agent_type,
        analysis,
    ):
        self.saved_findings.append({
            "repository_id": repository_id,
            "snapshot_id": snapshot_id,
            "agent_type": agent_type,
            "analysis": analysis,
        })

        return {
            "success": True,
            "status": "persisted",
            "records_saved": len(analysis.get("findings", [])),
        }

    def compare_commits(
        self,
        repository_id,
        old_commit_sha,
        new_commit_sha,
        agent_type,
    ):
        self.comparison_calls.append({
            "repository_id": repository_id,
            "old_commit_sha": old_commit_sha,
            "new_commit_sha": new_commit_sha,
            "agent_type": agent_type,
        })

        return {
            "summary": {
                "new": 1,
                "recurring": 0,
                "unchanged": 0,
                "not_detected": 0,
                "possible_matches": 0,
            },
            "comparison": {
                "new": [
                    {
                        "title": "Missing test coverage",
                        "category": "test_coverage",
                    }
                ],
                "recurring": [],
                "unchanged": [],
                "not_detected": [],
                "possible_matches": [],
            },
        }


class FakeUnusedAgent:
    """Prevents unrelated specialist agents from executing."""

    def __init__(self, *args, **kwargs):
        pass


class FakeTestAgent:
    """Simulates a successful Test Agent analysis."""

    def __init__(self, *args, **kwargs):
        self.memory_service = memory_service

    async def analyze(self, user_request):
        self.user_request = user_request

        return {
            "success": True,
            "agent": "test",
            "analysis": {
                "summary": "Test coverage analysis completed.",
                "findings": [
                    {
                        "title": "Missing test coverage",
                        "description": (
                            "A source component requires additional tests."
                        ),
                        "severity": "medium",
                        "category": "test_coverage",
                        "affected_files": ["src/auth.ts"],
                        "evidence": [],
                        "suggested_fix": (
                            "Add tests for the uncovered behavior."
                        ),
                        "confidence": 0.95,
                    }
                ],
                "files_analyzed": ["src/auth.ts"],
                "files_not_analyzed": [],
                "limitations": [],
                "overall_confidence": 0.95,
            },
        }


memory_service = FakeMemoryService()


class TestSupervisorWorkflowIntegration(
    unittest.IsolatedAsyncioTestCase
):

    async def test_test_agent_executes_and_persists_findings(self):

        repository = SimpleNamespace(
            id="repo-123",
        )

        snapshot = SimpleNamespace(
            id="snapshot-456",
            repository_id="repo-123",
            commit_sha="b" * 40,
        )

        request = (
            "Analyze the repository test coverage "
            "and identify missing tests."
        )

        memory_service.saved_findings.clear()
        memory_service.comparison_calls.clear()

        with (
            patch(
                "app.graph.workflow.SupervisorNode",
                FakeSupervisor,
            ),
            patch(
                "app.graph.workflow.BugAgent",
                FakeUnusedAgent,
            ),
            patch(
                "app.graph.workflow.ReviewAgent",
                FakeUnusedAgent,
            ),
            patch(
                "app.graph.workflow.SQLAgent",
                FakeUnusedAgent,
            ),
            patch(
                "app.graph.workflow.SecurityAgent",
                FakeUnusedAgent,
            ),
            patch(
                "app.graph.workflow.DocumentationAgent",
                FakeUnusedAgent,
            ),
            patch(
                "app.graph.workflow.TestAgent",
                FakeTestAgent,
            ),
        ):

            workflow = build_supervisor_workflow(
                llm_service=object(),
                db=object(),
                github_client=object(),
                repository=repository,
                snapshot=snapshot,
            )

            result = await workflow.ainvoke({
                "user_request": request,
            })

        # -------------------------------------------------
        # 1. SUPERVISOR ROUTING
        # -------------------------------------------------

        self.assertEqual(
            result["selected_agent"],
            "test",
        )

        # -------------------------------------------------
        # 2. TEST AGENT EXECUTION
        # -------------------------------------------------

        self.assertEqual(
            result["status"],
            "completed",
        )

        self.assertTrue(
            result["agent_result"]["success"],
        )

        self.assertEqual(
            result["agent_result"]["agent"],
            "test",
        )

        # -------------------------------------------------
        # 3. PERSISTENT AGENT MEMORY
        # -------------------------------------------------

        self.assertTrue(
            result["agent_result"]["memory"]["success"],
        )

        self.assertEqual(
            len(memory_service.saved_findings),
            1,
        )

        saved = memory_service.saved_findings[0]

        self.assertEqual(
            saved["agent_type"],
            "test",
        )

        self.assertEqual(
            saved["repository_id"],
            repository.id,
        )

        self.assertEqual(
            saved["snapshot_id"],
            snapshot.id,
        )

        # -------------------------------------------------
        # 4. COMMIT COMPARISON
        # -------------------------------------------------

        self.assertEqual(
            len(memory_service.comparison_calls),
            1,
        )

        comparison = memory_service.comparison_calls[0]

        self.assertEqual(
            comparison["agent_type"],
            "test",
        )

        self.assertEqual(
            comparison["old_commit_sha"],
            "a" * 40,
        )

        self.assertEqual(
            comparison["new_commit_sha"],
            snapshot.commit_sha,
        )

        self.assertEqual(
            result["agent_result"]["comparison"]["status"],
            "completed",
        )

        self.assertEqual(
            result["agent_result"]["comparison"]["summary"]["new"],
            1,
        )


if __name__ == "__main__":
    unittest.main()
