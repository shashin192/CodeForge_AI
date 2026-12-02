
import asyncio

from app.database.session import SessionLocal
from app.github.client import GitHubClient
from app.memory.context_assembler import RepositoryContextAssembler
from app.agents.github_agent import GitHubAgent

from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.config import settings


REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"
SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"


async def main():

    db = SessionLocal()

    try:
        # Load repository and snapshot from PostgreSQL.
        repository = db.get(Repository, REPOSITORY_ID)
        snapshot = db.get(RepositorySnapshot, SNAPSHOT_ID)

        if repository is None or snapshot is None:
            raise RuntimeError(
                "Repository or snapshot was not found."
            )

        # Use your existing GitHub token configuration.
        # Adapt this to your existing authentication flow.
        if not settings.GITHUB_ACCESS_TOKEN:
            raise RuntimeError(
                "Configure GITHUB_ACCESS_TOKEN for this test."
            )

        github_client = GitHubClient(
            settings.GITHUB_ACCESS_TOKEN
        )

        github_agent = GitHubAgent(
            github_client=github_client
        )

        # First retrieve relevant repository context.
        assembler = RepositoryContextAssembler(db)

        context = await assembler.assemble(
            repository_id=repository.id,
            snapshot_id=snapshot.id,
            query="farmer agent implementation",
            agent_type="bug",
            top_k=3,
        )

        # Then fetch actual source files.
        result = await github_agent.fetch_context_files(
            repository=repository,
            snapshot=snapshot,
            assembled_context=context,
        )

        print("\n" + "=" * 65)
        print("GITHUB AGENT TEST")
        print("=" * 65)

        print("Success:", result["success"])
        print("Repository:", result["repository"])
        print("Commit:", result["commit_sha"])
        print("Retrieved:", result["retrieved_files"])
        print("Failed:", result["failed_files"])

        for item in result["files"]:
            print("\nFile:", item["file_path"])
            print("Size:", item["size_bytes"], "bytes")
            print("Source:", item["source"])
            print("Preview:")
            print(item["content"][:500])

        if result["failures"]:
            print("\nFailures:", result["failures"])

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
