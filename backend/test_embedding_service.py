
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.repository_knowledge import RepositoryKnowledge
from app.services.embedding_service import EmbeddingService


REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"
SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"


def main():
    db = SessionLocal()

    try:
        service = EmbeddingService(db)

        print("\nGenerating repository knowledge embeddings...\n")

        result = service.embed_repository_knowledge(
            repository_id=REPOSITORY_ID,
            snapshot_id=SNAPSHOT_ID,
            batch_size=32,
        )

        print("EMBEDDING SERVICE RESULT")
        print(result)

        # Verify persisted embeddings
        records = db.scalars(
            select(RepositoryKnowledge).where(
                RepositoryKnowledge.repository_id == REPOSITORY_ID,
                RepositoryKnowledge.snapshot_id == SNAPSHOT_ID,
            )
        ).all()

        print("\nDATABASE VERIFICATION")

        valid_count = 0
        missing_count = 0

        for record in records:
            if record.embedding is None:
                missing_count += 1
                print(f"[MISSING] {record.title}")
                continue

            dimensions = len(record.embedding)

            if dimensions == 384:
                valid_count += 1
                print(
                    f"[OK] {record.title} "
                    f"| Dimensions: {dimensions}"
                )
            else:
                print(
                    f"[INVALID] {record.title} "
                    f"| Dimensions: {dimensions}"
                )

        print("\nFINAL SUMMARY")
        print(f"Total records: {len(records)}")
        print(f"Valid embeddings: {valid_count}")
        print(f"Missing embeddings: {missing_count}")

        if valid_count == len(records) and missing_count == 0:
            print("\nSUCCESS: All repository knowledge has embeddings.")
        else:
            print("\nWARNING: Some records need attention.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
