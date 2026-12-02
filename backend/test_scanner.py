
import asyncio
import os
import traceback

from dotenv import load_dotenv

from app.github.client import GitHubClient
from app.analyzers.scanner import RepositoryScanner
from app.database.session import SessionLocal
from app.models.repository import Repository
from app.services.repository_persistence import (
    RepositoryPersistenceService,
)


async def main():
    load_dotenv()

    token = os.getenv("GITHUB_TOKEN")

    if not token:
        raise RuntimeError(
            "GITHUB_TOKEN is missing from your environment."
        )

    github = GitHubClient(token)
    scanner = RepositoryScanner()

    try:
        # 1. Scan GitHub repository
        report = await scanner.scan_repository(
            github=github,
            owner="shashin192",
            repo="AI-farming",
            branch="main",
        )

        print("\nREPOSITORY SCAN REPORT")
        print("=" * 50)

        print("Repository:", report["repository"])
        print("Branch:", report["branch"])
        print("Status:", report["status"])

        print("\nFILE STATISTICS")
        print("-" * 30)

        for key in [
            "total_files_discovered",
            "files_selected",
            "files_ignored",
            "files_analyzed",
            "files_skipped",
            "source_files_analyzed",
            "ai_candidate_count",
            "documentation_count",
            "manifest_count",
        ]:
            print(f"{key}: {report.get(key)}")

        print("\nSTRUCTURAL ANALYSIS")
        print("-" * 30)

        for item in report.get("structural_analysis", []):
            print(
                item["file_path"],
                "->",
                item["language"],
            )

            structure = item["analysis"].get("structure", {})

            print(
                "Functions:",
                structure.get("statistics", {}).get(
                    "function_count", 0
                ),
            )

        print("\nAI CANDIDATES")
        print("-" * 30)

        for item in report.get("ai_candidates", []):
            print(
                item["file_path"],
                "->",
                item["language"],
            )

        print("\nERRORS")
        print("-" * 30)

        for error in report.get("errors", []):
            print(error)

        # 2. Validate scan
        if report["status"] not in {
            "completed",
            "completed_with_errors",
        }:
            raise RuntimeError(
                f"Repository scan failed: {report['status']}"
            )

        # 3. Open database session
        print("\nDATABASE PERSISTENCE")
        print("=" * 50)

        db = SessionLocal()

        try:
            repository = (
                db.query(Repository)
                .filter(
                    Repository.full_name
                    == "shashin192/AI-farming"
                )
                .first()
            )

            print("Repository found:", repository is not None)

            if repository is None:
                raise RuntimeError(
                    "Repository not found in PostgreSQL. "
                    "Run repository synchronization first."
                )

            print("Repository ID:", repository.id)
            print("Repository:", repository.full_name)

            commit_sha = repository.latest_commit_sha

            if not commit_sha:
                raise RuntimeError(
                    "Repository commit SHA is missing."
                )

            print("Commit SHA:", commit_sha)

            # 4. Persist scan and snapshot
            persistence = RepositoryPersistenceService(db)

            print("\nStarting persistence operation...")

            saved = persistence.persist_scan(
                repository=repository,
                report=report,
                commit_sha=commit_sha,
            )

            print("\nPERSISTENCE RESULT")
            print("=" * 50)
            print(saved)

        except Exception as exc:
            print("\nPERSISTENCE FAILED")
            print("Error:", repr(exc))
            traceback.print_exc()

            raise

        finally:
            db.close()

    except Exception:
        print("\nSCANNER EXECUTION FAILED")
        traceback.print_exc()
        raise


if __name__ == "__main__":
    asyncio.run(main())
