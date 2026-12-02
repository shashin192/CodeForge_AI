
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.bug_agent import BugAgent


class MockLLMService:
    async def generate(self, **kwargs):
        return json.dumps({
            "summary": "One potential logic bug was identified.",
            "findings": [
                {
                    "title": "Incorrect comparison condition",
                    "description": "The condition may reject valid input values.",
                    "severity": "medium",
                    "category": "Logic error",
                    "affected_files": ["farmerAgent.js"],
                    "evidence": [
                        {
                            "file_path": "farmerAgent.js",
                            "line_number": 10,
                            "code_snippet": "if (value < 0)",
                            "explanation": "The boundary condition may not handle zero correctly."
                        }
                    ],
                    "suggested_fix": "Review the boundary condition and expected input range.",
                    "confidence": 0.90
                }
            ],
            "files_analyzed": ["farmerAgent.js"],
            "files_not_analyzed": [],
            "limitations": [],
            "overall_confidence": 0.90
        })


async def run_test():

    repository = SimpleNamespace(
        id="test-repository-id",
        full_name="shashin192/AI-farming"
    )

    snapshot = SimpleNamespace(
        id="test-snapshot-id",
        commit_sha="f405b8036f40b6fbaad5d089934a45e296ce8d95"
    )

    github_client = object()
    db = object()

    mock_context = {
        "success": True,
        "repository_knowledge": {
            "context_text": "Repository contains farmer management functionality."
        },
        "source_files": [
            {
                "file_path": "farmerAgent.js",
                "content": (
                    "function validate(value) {\n"
                    "    if (value < 0) return false;\n"
                    "    return true;\n"
                    "}"
                )
            }
        ],
        "source_failures": []
    }

    mock_memory = MagicMock()
    mock_memory.get_findings.return_value = []

    with patch(
        "app.agents.bug_agent.RepositoryContextService"
    ) as MockContextService, patch(
        "app.agents.bug_agent.AgentMemoryService",
        return_value=mock_memory
    ):

        mock_service = MockContextService.return_value
        mock_service.build_context = AsyncMock(
            return_value=mock_context
        )

        agent = BugAgent(
            db=db,
            github_client=github_client,
            llm_service=MockLLMService()
        )

        result = await agent.analyze(
            repository=repository,
            snapshot=snapshot,
            user_request="Find bugs in this repo."
        )

        assert result["success"] is True
        assert result["agent_type"] == "bug"
        assert result["source_file_count"] == 1

        analysis = result["analysis"]

        assert len(analysis["findings"]) == 1
        assert analysis["findings"][0]["severity"] == "medium"
        assert (
            analysis["findings"][0]["evidence"][0]["file_path"]
            == "farmerAgent.js"
        )

        mock_service.build_context.assert_awaited_once()
        mock_memory.get_findings.assert_called_once()

        print("PASS: Repository context retrieved.")
        print("PASS: Mock source files processed.")
        print("PASS: Historical memory retrieval mocked.")
        print("PASS: Bug findings validated.")
        print("PASS: Structured analysis returned.")

        print("\nBug Agent execution test passed!")


if __name__ == "__main__":
    asyncio.run(run_test())
