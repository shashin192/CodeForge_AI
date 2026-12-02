from sqlalchemy import select, func
from app.database.session import SessionLocal
from app.models.repository_knowledge import RepositoryKnowledge

REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"
SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"

db = SessionLocal()

try:
    counts = db.execute(
        select(
            RepositoryKnowledge.knowledge_type,
            func.count(RepositoryKnowledge.id)
        )
        .where(
            RepositoryKnowledge.repository_id == REPOSITORY_ID,
            RepositoryKnowledge.snapshot_id == SNAPSHOT_ID
        )
        .group_by(RepositoryKnowledge.knowledge_type)
    ).all()

    print("\nKNOWLEDGE CATEGORY COUNTS")

    for category, count in counts:
        print(f"{category}: {count}")

    records = db.execute(
        select(RepositoryKnowledge)
        .where(
            RepositoryKnowledge.repository_id == REPOSITORY_ID,
            RepositoryKnowledge.snapshot_id == SNAPSHOT_ID,
            RepositoryKnowledge.knowledge_type == "file_semantic_analysis"
        )
        .order_by(RepositoryKnowledge.title)
    ).scalars().all()

    print("\nSEMANTIC ANALYSIS RECORDS")

    for record in records:
        print(f"\nFile: {record.source_paths}")
        print(f"Title: {record.title}")
        print(f"Confidence: {record.confidence}")
        print(f"Status: {record.metadata_json.get('status')}")
        print(f"Commit SHA: {record.commit_sha}")

finally:
    db.close()