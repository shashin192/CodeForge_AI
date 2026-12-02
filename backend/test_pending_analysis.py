
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.models.repository_knowledge import RepositoryKnowledge


def main():
    db = SessionLocal()

    try:
        repository_id = "1938938c-cb23-46e3-a539-2fa412f5ed58"

        repository = db.get(Repository, repository_id)

        if repository is None:
            print("Repository not found")
            return

        snapshot = db.scalar(
            select(RepositorySnapshot)
            .where(
                RepositorySnapshot.repository_id == repository.id
            )
            .order_by(RepositorySnapshot.created_at.desc())
            .limit(1)
        )

        if snapshot is None:
            print("Snapshot not found")
            return

        records = db.scalars(
            select(RepositoryKnowledge)
            .where(
                RepositoryKnowledge.repository_id == repository.id,
                RepositoryKnowledge.snapshot_id == snapshot.id,
                RepositoryKnowledge.knowledge_type == "pending_analysis",
            )
        ).all()

        print("Repository:", repository.full_name)
        print("Snapshot:", snapshot.id)
        print("Commit SHA:", snapshot.commit_sha)
        print("Pending records:", len(records))

        for record in records:
            print("\n" + "=" * 60)
            print("TITLE:", record.title)
            print("CONTENT:", record.content)
            print("SOURCE PATHS:", record.source_paths)
            print("EVIDENCE:", record.evidence_json)
            print("METADATA:", record.metadata_json)

    finally:
        db.close()


if __name__ == "__main__":
    main()
