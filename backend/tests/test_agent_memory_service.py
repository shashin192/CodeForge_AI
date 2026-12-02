
from uuid import UUID

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.agent_finding import AgentFinding
from app.services.agent_memory_service import AgentMemoryService


REPOSITORY_ID = UUID(
    "1938938c-cb23-46e3-a539-2fa412f5ed58"
)

SNAPSHOT_ID = UUID(
    "a8d173a5-906b-4f95-b81a-1bfc08b1e3b5"
)

COMMIT_SHA = "f405b8036f40b6fbaad5d089934a45e296ce8d95"


def run_test():

    db = SessionLocal()
    saved_finding_id = None

    try:
        memory = AgentMemoryService(db)

        # 1. Prepare sample analysis.
        analysis = {
            "summary": "Agent Memory integration test.",
            "findings": [
                {
                    "title": "Test finding",
                    "description": "Testing persistent finding storage.",
                    "severity": "low",
                    "category": "Test",
                    "affected_files": ["farmerAgent.js"],
                    "evidence": [
                        {
                            "file_path": "farmerAgent.js",
                            "line_number": 1,
                            "code_snippet": "function test() {}",
                            "explanation": "Sample test evidence."
                        }
                    ],
                    "suggested_fix": "No actual fix required.",
                    "confidence": 0.95
                }
            ],
            "files_analyzed": ["farmerAgent.js"],
            "files_not_analyzed": [],
            "limitations": [],
            "overall_confidence": 0.95
        }

        # 2. Save findings.
        saved = memory.save_findings(
            repository_id=REPOSITORY_ID,
            snapshot_id=SNAPSHOT_ID,
            agent_type="bug",
            analysis=analysis,
        )

        saved_finding_id = UUID(saved["finding_id"])

        assert saved["success"] is True
        assert saved["commit_sha"] == COMMIT_SHA

        print("PASS: Findings saved to PostgreSQL.")

        # 3. Retrieve repository findings.
        findings = memory.get_findings(
            repository_id=REPOSITORY_ID,
            agent_type="bug",
        )

        assert any(
            item["id"] == str(saved_finding_id)
            for item in findings
        )

        print("PASS: Repository findings retrieved.")

        # 4. Retrieve findings for the exact commit.
        commit_findings = memory.get_findings_by_commit(
            repository_id=REPOSITORY_ID,
            commit_sha=COMMIT_SHA,
            agent_type="bug",
        )

        assert any(
            item["id"] == str(saved_finding_id)
            for item in commit_findings
        )

        print("PASS: Commit-specific findings retrieved.")

        # 5. Verify the stored finding content.
        saved_record = next(
            item for item in commit_findings
            if item["id"] == str(saved_finding_id)
        )

        assert len(saved_record["findings"]["findings"]) == 1
        assert saved_record["source_paths"] == ["farmerAgent.js"]

        print("PASS: Finding content and source paths verified.")

        print("\nAll Agent Memory integration tests passed!")

    finally:
        # Remove only the temporary test record.
        if saved_finding_id is not None:
            db.query(AgentFinding).filter(
                AgentFinding.id == saved_finding_id
            ).delete(synchronize_session=False)

            db.commit()

        db.close()


if __name__ == "__main__":
    run_test()
