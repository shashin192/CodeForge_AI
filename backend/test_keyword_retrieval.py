
import asyncio

from app.database.session import SessionLocal
from app.memory.semantic_retrieval import SemanticRetrievalService


REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"
SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"


async def main():
    db = SessionLocal()

    try:
        service = SemanticRetrievalService(db)

        questions = [
            "farmer agent",
            "weather information",
            "database storage",
        ]

        for question in questions:
            print("\n" + "=" * 65)
            print(f"KEYWORD QUERY: {question}")
            print("=" * 65)

            result = await service.search_keyword(
                repository_id=REPOSITORY_ID,
                snapshot_id=SNAPSHOT_ID,
                query=question,
                top_k=3,
            )

            for index, item in enumerate(
                result["results"], start=1
            ):
                print(f"\nResult {index}")
                print("Title:", item["title"])
                print("Files:", item["source_paths"])
                print("Keyword score:", item["keyword_score"])

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
