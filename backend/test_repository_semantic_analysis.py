
import asyncio

from sqlalchemy import select

from app.database.session import SessionLocal
from app.github.client import GitHubClient
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.services.repository_semantic_analysis_service import (
    RepositorySemanticAnalysisService,
)

async def main():
    db = SessionLocal()

    try:
        repository_id = "1938938c-cb23-46e3-a539-2fa412f5ed58"

        repository = db.get(Repository, repository_id)

        if repository is None:
            raise ValueError("Repository not found.")

        snapshot = db.scalar(
            select(RepositorySnapshot)
            .where(
                RepositorySnapshot.repository_id == repository.id
            )
            .order_by(RepositorySnapshot.created_at.desc())
            .limit(1)
        )

        if snapshot is None:
            raise ValueError("Repository snapshot not found.")

        # Reuse the local test token configuration.
        # Never hardcode the token here.
        import os
        from dotenv import load_dotenv

        load_dotenv()

        token = os.getenv("GITHUB_TOKEN")

        if not token:
            raise ValueError("GITHUB_TOKEN is not configured.")

        github = GitHubClient(access_token=token)

        service = RepositorySemanticAnalysisService(db)

        result = await service.analyze_pending_files(
            repository=repository,
            snapshot=snapshot,
            github=github,
        )

        print("\nREPOSITORY SEMANTIC ANALYSIS RESULT")
        print(result)

    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(main())