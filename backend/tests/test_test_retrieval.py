import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.agents.github_agent import GitHubAgent, GitHubAgentError


class TestTestRepositoryRetrieval(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.repository = SimpleNamespace(
            id="repo-123",
            full_name="shashin192/AI-farming",
        )
        self.snapshot = SimpleNamespace(
            id="snapshot-456",
            repository_id="repo-123",
            commit_sha="a" * 40,
        )
        self.tree = [
            {"path": "tests/test_auth.py", "type": "blob", "size": 4},
            {"path": "src/__tests__/auth.test.ts", "type": "blob", "size": 4},
            {"path": "src/auth.ts", "type": "blob", "size": 8},
            {"path": "package.json", "type": "blob", "size": 5},
            {"path": "README.md", "type": "blob", "size": 10},
        ]
        self.github = SimpleNamespace(
            get_repository_tree=AsyncMock(return_value={
                "truncated": False,
                "tree": self.tree,
            }),
            get_file_content=AsyncMock(
                side_effect=lambda owner, repo, path, ref: f"content for {path}"
            ),
        )
        self.agent = GitHubAgent(
            github_client=self.github,
            max_concurrency=3,
            max_file_size=1000,
        )
        self.context = {
            "repository_id": "repo-123",
            "snapshot_id": "snapshot-456",
            "commit_sha": self.snapshot.commit_sha,
            "source_paths": ["src/auth.ts"],
        }

    async def test_discovers_test_files_configuration_and_implementation(self):
        result = await self.agent.fetch_test_context_files(
            self.repository, self.snapshot, self.context
        )
        self.assertTrue(result["discovery_complete"])
        self.assertEqual(result["retrieval_mode"], "test_tree")
        self.assertEqual(set(result["test_paths"]), {
            "tests/test_auth.py",
            "src/__tests__/auth.test.ts",
        })
        self.assertIn("package.json", result["configuration_paths"])
        self.assertIn("src/auth.ts", result["implementation_paths"])
        self.assertEqual(
            set(result["retrieved_test_paths"]),
            set(result["test_paths"]),
        )

    async def test_every_file_is_fetched_at_selected_commit(self):
        await self.agent.fetch_test_context_files(
            self.repository, self.snapshot, self.context
        )
        self.github.get_repository_tree.assert_awaited_once_with(
            owner="shashin192",
            repo="AI-farming",
            branch=self.snapshot.commit_sha,
        )
        self.assertGreater(self.github.get_file_content.await_count, 0)
        for call in self.github.get_file_content.await_args_list:
            self.assertEqual(call.kwargs["ref"], self.snapshot.commit_sha)

    async def test_truncated_tree_is_rejected(self):
        self.github.get_repository_tree.return_value = {
            "truncated": True,
            "tree": [],
        }
        with self.assertRaisesRegex(GitHubAgentError, "truncated"):
            await self.agent.fetch_test_context_files(
                self.repository, self.snapshot, self.context
            )
        self.github.get_file_content.assert_not_awaited()

    async def test_file_count_limit_reports_skipped_test_files(self):
        result = await self.agent.fetch_test_context_files(
            self.repository,
            self.snapshot,
            self.context,
            max_files=1,
            max_total_bytes=100,
        )
        self.assertEqual(result["requested_files"], 1)
        self.assertEqual(len(result["skipped_test_paths"]), 1)
        skipped = {item["file_path"] for item in result["skipped_paths"]}
        self.assertTrue(set(result["skipped_test_paths"]).issubset(skipped))

    async def test_total_byte_budget_reports_skipped_files(self):
        result = await self.agent.fetch_test_context_files(
            self.repository,
            self.snapshot,
            self.context,
            max_files=20,
            max_total_bytes=5,
        )
        self.assertLessEqual(result["estimated_selected_bytes"], 5)
        self.assertTrue(result["skipped_paths"])
        self.assertTrue(result["skipped_test_paths"])

    async def test_failed_test_file_is_reported_without_losing_successful_files(self):
        async def fetch_content(owner, repo, path, ref):
            if path == "tests/test_auth.py":
                raise RuntimeError("Simulated GitHub file failure")
            return f"content for {path}"

        self.github.get_file_content.side_effect = fetch_content
        result = await self.agent.fetch_test_context_files(
            self.repository, self.snapshot, self.context
        )
        self.assertIn("tests/test_auth.py", result["failed_test_paths"])
        self.assertGreater(result["retrieved_files"], 0)
        self.assertIn(
            "src/__tests__/auth.test.ts",
            result["retrieved_test_paths"],
        )

    async def test_context_from_another_snapshot_is_rejected(self):
        invalid_context = {
            **self.context,
            "commit_sha": "b" * 40,
        }
        with self.assertRaisesRegex(GitHubAgentError, "commit"):
            await self.agent.fetch_test_context_files(
                self.repository, self.snapshot, invalid_context
            )
        self.github.get_repository_tree.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
