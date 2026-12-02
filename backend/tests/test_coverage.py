
import asyncio

from app.database.session import SessionLocal
from app.memory.context_assembler import RepositoryContextAssembler


REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"

SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"


async def main():
    db = SessionLocal()

    try:
        assembler = RepositoryContextAssembler(db)

        result = await assembler.assemble(
            repository_id=REPOSITORY_ID,
            snapshot_id=SNAPSHOT_ID,
            query=(
                "Find bugs, logic errors, runtime issues, "
                "and incorrect conditions across the repository."
            ),
            agent_type="bug",
            top_k=20,
            max_context_chars=20000,
        )

        print("\n--- CONTEXT RETRIEVAL RESULTS ---")

        print(
            "Knowledge records:",
            result["total_knowledge_records"],
        )

        print(
            "Unique source paths:",
            len(result["source_paths"]),
        )

        print("\nRetrieved files:")

        for path in result["source_paths"]:
            print(" -", path)

        print("\nContext characters:", result["context_characters"])

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
