
import asyncio

from app.database.session import SessionLocal
from app.memory.context_assembler import (
    RepositoryContextAssembler,
)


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
                "How does the farmer agent work "
                "and generate farming recommendations?"
            ),
            agent_type="bug",
            top_k=5,
            max_context_chars=12000,
        )

        print("\n" + "=" * 65)
        print("REPOSITORY CONTEXT ASSEMBLY")
        print("=" * 65)

        print("Success:", result["success"])
        print("Agent:", result["agent_type"])
        print("Commit:", result["commit_sha"])

        print(
            "Knowledge records:",
            result["total_knowledge_records"],
        )

        print("Source files:", result["source_paths"])

        print(
            "Context characters:",
            result["context_characters"],
        )

        print("\n" + "=" * 65)
        print("ASSEMBLED CONTEXT")
        print("=" * 65)

        print(result["context_text"])

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
