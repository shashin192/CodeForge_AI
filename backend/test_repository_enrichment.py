
import asyncio
from getpass import getpass

from sqlalchemy import select

from app.database.session import SessionLocal
from app.github.client import GitHubClient
from app.github.repository_service import RepositoryService
from app.models.repository import Repository


async def main():
    token = getpass("GitHub token: ")

    db = SessionLocal()

    try:
        repository = db.scalar(
            select(Repository).where(
                Repository.full_name == "shashin192/AI-farming"
            )
        )

        if repository is None:
            print("Repository not found in PostgreSQL.")
            return

        github = GitHubClient(access_token=token)

        service = RepositoryService(
            db=db,
            github=github,
        )

        result = await service.enrich_repository(repository)

        print("\nRepository enrichment successful!")

        for key, value in result.items():
            print(f"{key}: {value}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
