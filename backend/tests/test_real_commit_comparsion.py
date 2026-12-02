
from uuid import UUID

from app.database.session import SessionLocal
from app.services.agent_memory_service import AgentMemoryService


REPOSITORY_ID = UUID(
    "1938938c-cb23-46e3-a539-2fa412f5ed58"
)

OLD_COMMIT = "80c73f53250e44de53b446bc9532ad12980ce4c3"

NEW_COMMIT = "f405b8036f40b6fbaad5d089934a45e296ce8d95"


def main():
    db = SessionLocal()

    try:
        memory_service = AgentMemoryService(db)

        result = memory_service.compare_commits(
            repository_id=REPOSITORY_ID,
            old_commit_sha=OLD_COMMIT,
            new_commit_sha=NEW_COMMIT,
            agent_type="bug",
        )

        print("\n========== REAL COMMIT COMPARISON ==========")
        print("Success:", result.get("success"))
        print("Status:", result.get("status"))
        print("Summary:", result.get("summary"))

        comparison_data = result.get("comparison_data")

        if comparison_data:
            print("\nNew findings:")
            for item in comparison_data.get("new", []):
                print("-", item)

            print("\nRecurring findings:")
            for item in comparison_data.get("recurring", []):
                print("-", item)

            print("\nUnchanged findings:")
            for item in comparison_data.get("unchanged", []):
                print("-", item)

            print("\nPotentially resolved findings:")
            for item in comparison_data.get("potentially_resolved", []):
                print("-", item)

        print("\n============================================")

        comparison = result.get("comparison", {})

        for item in comparison.get("possible_matches", []):
            print("\n========== POSSIBLE MATCH ==========")
            print("OLD:", item["old"].get("title"))
            print("NEW:", item["new"].get("title"))
            print("Similarity:", item.get("similarity"))
            
    finally:
        db.close()


if __name__ == "__main__":
    main()
