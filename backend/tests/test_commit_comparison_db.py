
from uuid import UUID

from sqlalchemy import delete

from app.database.session import SessionLocal
from app.models.agent_finding import AgentFinding
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.services.agent_memory_service import AgentMemoryService


REPOSITORY_ID = "1938938c-cb23-46e3-a539-2fa412f5ed58"

OLD_SNAPSHOT_ID = "9ab802c2-39ca-4e32-ae76-90b20c0bfb10"
NEW_SNAPSHOT_ID = "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"

TEST_AGENT_TYPE = "bug_comparison_test"


def build_analysis(findings):
    return {
        "summary": "Commit comparison integration test.",
        "findings": findings,
        "files_analyzed": [
            "farmerAgent.js",
            "marketAgent.js",
            "auth.js",
        ],
        "files_not_analyzed": [],
        "limitations": [],
        "overall_confidence": 0.95,
    }


def run_test():

    db = SessionLocal()
    saved_ids = []

    try:
        print("\nStarting PostgreSQL commit comparison test...\n")

        # 1. Verify repository and snapshots.

        repository = db.get(Repository, REPOSITORY_ID)
        old_snapshot = db.get(
            RepositorySnapshot, OLD_SNAPSHOT_ID
        )
        new_snapshot = db.get(
            RepositorySnapshot, NEW_SNAPSHOT_ID
        )

        assert repository is not None
        assert old_snapshot is not None
        assert new_snapshot is not None

        assert old_snapshot.repository_id == repository.id
        assert new_snapshot.repository_id == repository.id

        assert old_snapshot.commit_sha != new_snapshot.commit_sha

        print("PASS: Repository and both snapshots verified.")

        # 2. Define older commit findings.

        old_findings = [
            {
                "title": "Validation boundary issue",
                "description": "Zero is not handled correctly.",
                "severity": "medium",
                "category": "Logic error",
                "affected_files": ["farmerAgent.js"],
                "evidence": [],
                "suggested_fix": "Handle zero explicitly.",
                "confidence": 0.90,
            },
            {
                "title": "Missing null check",
                "description": "Null input may cause an exception.",
                "severity": "high",
                "category": "Validation",
                "affected_files": ["marketAgent.js"],
                "evidence": [],
                "suggested_fix": "Validate null input.",
                "confidence": 0.92,
            },
            {
                "title": "Unused authentication check",
                "description": "Authentication validation is missing.",
                "severity": "high",
                "category": "Security",
                "affected_files": ["auth.js"],
                "evidence": [],
                "suggested_fix": "Add authentication validation.",
                "confidence": 0.93,
            },
        ]

        # 3. Define newer commit findings.

        new_findings = [
            {
                "title": "Validation boundary issue",
                "description": "Zero is not handled correctly.",
                "severity": "medium",
                "category": "Logic error",
                "affected_files": ["farmerAgent.js"],
                "evidence": [],
                "suggested_fix": "Handle zero explicitly.",
                "confidence": 0.90,
            },
            {
                "title": "Missing null check",
                "description": "Null and undefined inputs are not handled.",
                "severity": "high",
                "category": "Validation",
                "affected_files": ["marketAgent.js"],
                "evidence": [],
                "suggested_fix": "Validate null and undefined inputs.",
                "confidence": 0.94,
            },
            {
                "title": "New authentication issue",
                "description": "Authentication token expiry is not validated.",
                "severity": "high",
                "category": "Security",
                "affected_files": ["auth.js"],
                "evidence": [],
                "suggested_fix": "Validate token expiry.",
                "confidence": 0.91,
            },
        ]

        memory_service = AgentMemoryService(db)

        # 4. Persist findings against the older snapshot.

        old_result = memory_service.save_findings(
            repository_id=repository.id,
            snapshot_id=old_snapshot.id,
            agent_type=TEST_AGENT_TYPE,
            analysis=build_analysis(old_findings),
        )

        saved_ids.append(UUID(old_result["finding_id"]))

        print("PASS: Older commit findings persisted.")

        # 5. Persist findings against the newer snapshot.

        new_result = memory_service.save_findings(
            repository_id=repository.id,
            snapshot_id=new_snapshot.id,
            agent_type=TEST_AGENT_TYPE,
            analysis=build_analysis(new_findings),
        )

        saved_ids.append(UUID(new_result["finding_id"]))

        print("PASS: Newer commit findings persisted.")

        # 6. Compare actual PostgreSQL records.

        comparison = memory_service.compare_commits(
            repository_id=repository.id,
            old_commit_sha=old_snapshot.commit_sha,
            new_commit_sha=new_snapshot.commit_sha,
            agent_type=TEST_AGENT_TYPE,
        )

        assert comparison["success"] is True

        summary = comparison["summary"]

        print("\nComparison results:")
        print("New:", summary["new"])
        print("Recurring:", summary["recurring"])
        print("Unchanged:", summary["unchanged"])
        print(
            "Potentially resolved:",
            summary["potentially_resolved"],
        )

        # 7. Verify all four classifications.

        assert summary["new"] == 1
        assert summary["recurring"] == 1
        assert summary["unchanged"] == 1
        assert summary["potentially_resolved"] == 1

        print("\nPASS: New finding identified.")
        print("PASS: Recurring finding identified.")
        print("PASS: Unchanged finding identified.")
        print("PASS: Potentially resolved finding identified.")

        print(
            "\nPostgreSQL commit comparison integration test passed!"
        )

    finally:
        # 8. Delete only records created by this test.

        if saved_ids:
            db.execute(
                delete(AgentFinding).where(
                    AgentFinding.id.in_(saved_ids)
                )
            )
            db.commit()

            print("\nPASS: Temporary test findings cleaned up.")

        db.close()


if __name__ == "__main__":
    run_test()
