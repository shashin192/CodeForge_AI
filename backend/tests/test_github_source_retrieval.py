
import asyncio
import getpass
import logging
from uuid import UUID

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.github.client import GitHubClient
from app.services.repository_context_service import (
    RepositoryContextService,
)


logging.basicConfig(level=logging.INFO)

REPOSITORY_ID = UUID(
    "1938938c-cb23-46e3-a539-2fa412f5ed58"
)

SNAPSHOT_ID = UUID(
    "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"
)

EXPECTED_COMMIT = (
    "f405b8036f40b6fbaad5d089934a45e296ce8d95"
)

EXPECTED_FILES = {
    "database.js",
    "memory_test.js",
    "farmerAgent.js",
    "tempCodeRunnerFile.js",
    "weatherAgent.js",
    "marketAgent.js",
    "style.css",
    "indexs.html",
}


async def main():

    print("\nCODEFORGE AI - GITHUB SOURCE RETRIEVAL TEST")
    print("=" * 55)

    access_token = getpass.getpass(
        "Enter your GitHub access token: "
    )

    if not access_token.strip():
        raise ValueError("GitHub access token cannot be empty.")

    db = SessionLocal()

    try:
        # ---------------------------------------------
        # 1. Load repository
        # ---------------------------------------------

        repository = db.scalar(
            select(Repository).where(
                Repository.id == REPOSITORY_ID
            )
        )

        if repository is None:
            raise RuntimeError("Repository not found.")

        # ---------------------------------------------
        # 2. Load selected snapshot
        # ---------------------------------------------

        snapshot = db.scalar(
            select(RepositorySnapshot).where(
                RepositorySnapshot.id == SNAPSHOT_ID,
                RepositorySnapshot.repository_id == REPOSITORY_ID,
            )
        )

        if snapshot is None:
            raise RuntimeError("Snapshot not found.")

        if snapshot.commit_sha != EXPECTED_COMMIT:
            raise RuntimeError(
                "Snapshot commit SHA does not match "
                "the expected commit."
            )

        print(f"\nRepository : {repository.full_name}")
        print(f"Snapshot   : {snapshot.id}")
        print(f"Commit SHA : {snapshot.commit_sha}")

        # ---------------------------------------------
        # 3. Initialize GitHub client
        # ---------------------------------------------

        github = GitHubClient(
            access_token=access_token
        )

        # Verify token before retrieving files.
        github_user = await github.get_authenticated_user()

        print(
            f"GitHub user: {github_user['username']}"
        )

        # ---------------------------------------------
        # 4. Build complete repository context
        # ---------------------------------------------

        context_service = RepositoryContextService(
            db=db,
            github_client=github,
        )

        result = await context_service.build_context(
            repository=repository,
            snapshot=snapshot,
            query=(
                "Find bugs, logic errors, runtime issues, "
                "incorrect conditions, and potential "
                "implementation problems across the repository."
            ),
            agent_type="bug",
            top_k=20,
            max_context_chars=20000,
        )

        # ---------------------------------------------
        # 5. Validate context result
        # ---------------------------------------------

        if not result.get("success"):
            raise RuntimeError(
                "Repository context construction failed."
            )

        retrieval = result["retrieval"]
        source_files = result["source_files"]

        print("\nRETRIEVAL SUMMARY")
        print("-" * 55)

        print(
            "Knowledge records:",
            retrieval["knowledge_records"],
        )

        print(
            "Identified paths:",
            retrieval["identified_source_paths"],
        )

        print(
            "Requested files:",
            retrieval["requested_files"],
        )

        print(
            "Retrieved files:",
            retrieval["retrieved_files"],
        )

        print(
            "Failed files:",
            retrieval["failed_files"],
        )

        print(
            "Retrieval mode:",
            retrieval["github_retrieval_mode"],
        )

        # ---------------------------------------------
        # 6. Validate commit consistency
        # ---------------------------------------------

        assert result["commit_sha"] == EXPECTED_COMMIT

        for source_file in source_files:
            assert source_file["commit_sha"] == EXPECTED_COMMIT

        # ---------------------------------------------
        # 7. Validate retrieved source files
        # ---------------------------------------------

        retrieved_paths = {
            item["file_path"]
            for item in source_files
        }

        print("\nRETRIEVED SOURCE FILES")
        print("-" * 55)

        for item in source_files:
            content = item["content"]

            assert isinstance(content, str)
            assert content.strip(), (
                f"Empty source content: {item['file_path']}"
            )

            print(
                f"[OK] {item['file_path']} "
                f"({item['size_bytes']} bytes)"
            )

        # ---------------------------------------------
        # 8. Final assertions
        # ---------------------------------------------

        missing_files = EXPECTED_FILES - retrieved_paths
        unexpected_files = retrieved_paths - EXPECTED_FILES

        print("\nFINAL VALIDATION")
        print("-" * 55)

        print("Expected files :", len(EXPECTED_FILES))
        print("Retrieved files:", len(retrieved_paths))
        print("Missing files  :", sorted(missing_files))
        print("Unexpected     :", sorted(unexpected_files))

        assert not missing_files, (
            f"Missing source files: {missing_files}"
        )

        assert not unexpected_files, (
            f"Unexpected source files: {unexpected_files}"
        )

        assert retrieval["failed_files"] == 0

        assert (
            retrieval["github_retrieval_mode"] == "rapmm"
        )

        print("\nSUCCESS")
        print(
            "All 8 expected source files were retrieved "
            "from the exact snapshot commit."
        )

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
