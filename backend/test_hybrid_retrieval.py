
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
            "How does the farmer agent work?",
            "Which files contain weather information?",
            "How does the application store data?",
        ]

        for question in questions:

            print("\n" + "=" * 70)
            print("HYBRID QUERY:", question)
            print("=" * 70)

            result = await service.hybrid_search(
                repository_id=REPOSITORY_ID,
                snapshot_id=SNAPSHOT_ID,
                query=question,
                top_k=5,
            )

            print("Retrieval method:", result["retrieval_method"])
            print("Semantic candidates:", result["semantic_results"])
            print("Keyword candidates:", result["keyword_results"])
            print("Unique candidates:", result["total_unique_results"])

            for index, item in enumerate(
                result["results"], start=1
            ):
                print(f"\nResult {index}")
                print("Title:", item["title"])
                print("Files:", item["source_paths"])
                print("RRF score:", item["rrf_score"])
                print("Sources:", item["retrieval_sources"])

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
