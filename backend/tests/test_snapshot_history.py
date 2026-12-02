
from uuid import UUID

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.repository_snapshot import RepositorySnapshot
from app.services.agent_memory_service import AgentMemoryService


REPOSITORY_ID = UUID(
    "1938938c-cb23-46e3-a539-2fa412f5ed58"
)

OLDER_SNAPSHOT_ID = UUID(
    "9ab802c2-39ca-4e32-ae76-90b20c0bfb10"
)

NEWER_SNAPSHOT_ID = UUID(
    "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"
)


def main():

    db = SessionLocal()

    try:
        memory = AgentMemoryService(db)

        older = db.get(
            RepositorySnapshot,
            OLDER_SNAPSHOT_ID,
        )

        newer = db.get(
            RepositorySnapshot,
            NEWER_SNAPSHOT_ID,
        )

        assert older is not None
        assert newer is not None

        print("OLDER SNAPSHOT")
        print(older.commit_sha)
        print("Created:", older.created_at)

        print("\nNEWER SNAPSHOT")
        print(newer.commit_sha)
        print("Created:", newer.created_at)

        assert older.created_at < newer.created_at, (
            "Snapshot chronology does not match the "
            "expected older/newer ordering."
        )

        previous_for_older = memory.get_previous_commit_sha(
            repository_id=REPOSITORY_ID,
            current_snapshot_id=OLDER_SNAPSHOT_ID,
            agent_type="bug",
        )

        previous_for_newer = memory.get_previous_commit_sha(
            repository_id=REPOSITORY_ID,
            current_snapshot_id=NEWER_SNAPSHOT_ID,
            agent_type="bug",
        )

        print("\nHISTORICAL LOOKUP")
        print("Previous for older:", previous_for_older)
        print("Previous for newer:", previous_for_newer)

        assert previous_for_older is None

        print("\nPASS: Older snapshot has no earlier analyzed snapshot.")

        print(
            "\nNOTE: The newer snapshot's previous analysis "
            "depends on whether an older analysis has been stored."
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()
