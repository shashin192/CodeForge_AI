
from app.database.session import SessionLocal
from app.services.agent_memory_service import AgentMemoryService

REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"

CURRENT_COMMIT = "f405b8036f40b6fbaad5d089934a45e296ce8d95"


def run_test():
    db = SessionLocal()

    try:
        memory_service = AgentMemoryService(db)

        previous_commit = memory_service.get_previous_commit_sha(
            repository_id=REPOSITORY_ID,
            current_commit_sha=CURRENT_COMMIT,
            agent_type="bug",
        )

        print("Current commit:", CURRENT_COMMIT)
        print("Previous analyzed commit:", previous_commit)

        if previous_commit:
            assert previous_commit != CURRENT_COMMIT
            print("PASS: Previous commit identified.")
        else:
            print("INFO: No earlier bug analysis found.")

    finally:
        db.close()


if __name__ == "__main__":
    run_test()
