
from uuid import UUID

from app.database.session import SessionLocal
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
        service = AgentMemoryService(db)

        older_history = service.get_historical_findings(
            repository_id=REPOSITORY_ID,
            current_snapshot_id=OLDER_SNAPSHOT_ID,
            agent_type="bug",
            limit=20,
        )

        newer_history = service.get_historical_findings(
            repository_id=REPOSITORY_ID,
            current_snapshot_id=NEWER_SNAPSHOT_ID,
            agent_type="bug",
            limit=20,
        )

        print("HISTORICAL MEMORY VALIDATION")
        print("=" * 50)

        print(
            "Older snapshot historical records:",
            len(older_history),
        )

        print(
            "Newer snapshot historical records:",
            len(newer_history),
        )

        assert len(older_history) == 0, (
            "Older snapshot must not receive findings "
            "from a newer snapshot."
        )

        assert len(newer_history) >= 1, (
            "Newer snapshot should retrieve the stored "
            "older snapshot analysis."
        )

        assert all(
            record["snapshot_id"] != str(OLDER_SNAPSHOT_ID)
            for record in older_history
        )

        assert all(
            record["snapshot_id"] == str(OLDER_SNAPSHOT_ID)
            for record in newer_history
        )

        print("\nPASS: No future findings leaked into older context.")
        print("PASS: Newer snapshot retrieves older findings.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
