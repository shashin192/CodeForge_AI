
from uuid import UUID

from sqlalchemy import delete, select

from app.database.session import SessionLocal
from app.models.agent_finding import AgentFinding


FINDING_ID = UUID(
    "c3eecd5a-5ff7-4f4d-b2e1-b04ab55d983f"
)

REPOSITORY_ID = UUID(
    "1938938c-cb23-46e3-a539-2fa412f5ed58"
)

SNAPSHOT_ID = UUID(
    "9ab802c2-39ca-4e32-ae76-90b20c0bfb10"
)

COMMIT_SHA = "80c73f53250e44de53b446bc9532ad12980ce4c3"


def main():
    db = SessionLocal()

    try:
        record = db.scalar(
            select(AgentFinding).where(
                AgentFinding.id == FINDING_ID,
                AgentFinding.repository_id == REPOSITORY_ID,
                AgentFinding.snapshot_id == SNAPSHOT_ID,
                AgentFinding.commit_sha == COMMIT_SHA,
                AgentFinding.agent_type == "bug",
            )
        )

        if record is None:
            print("No matching contaminated record found.")
            return

        result = db.execute(
            delete(AgentFinding).where(
                AgentFinding.id == FINDING_ID,
                AgentFinding.repository_id == REPOSITORY_ID,
                AgentFinding.snapshot_id == SNAPSHOT_ID,
                AgentFinding.commit_sha == COMMIT_SHA,
                AgentFinding.agent_type == "bug",
            )
        )

        if result.rowcount != 1:
            db.rollback()
            raise RuntimeError(
                f"Expected to delete exactly one record; "
                f"deleted {result.rowcount}."
            )

        db.commit()

        print("SUCCESS: Removed exactly one contaminated analysis.")
        print("Preserved the newer commit analysis.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
