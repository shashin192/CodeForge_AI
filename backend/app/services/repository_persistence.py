
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.repository_scan import RepositoryScan
from app.models.repository_snapshot import RepositorySnapshot
from app.services.repository_memory_service import (
    RepositoryMemoryService,
)

class RepositoryPersistenceService:

    def __init__(self, db: Session):
        self.db = db

    def persist_scan(
        self,
        repository: Repository,
        report: dict,
        commit_sha: str,
    ) -> dict:

        now = datetime.now(timezone.utc)

        structural_knowledge = report.get(
            "structural_analysis", []
        )

        snapshot_structure = {
            "structural_analysis": structural_knowledge,
            "documentation": report.get("documentation", []),
            "ai_candidates": report.get("ai_candidates", []),
            "errors": report.get("errors", []),
        }

        manifest_data = report.get("manifests", [])

        # 1. Create scan history using actual model fields.
        scan = RepositoryScan(
            repository_id=repository.id,
            commit_sha=commit_sha,
            status=report.get("status", "completed"),
            current_stage="completed",
            files_analyzed=report.get("files_analyzed", 0),
            files_skipped=report.get("files_skipped", 0),
            total_files=report.get("total_files_discovered", 0),
            scan_summary=(
                f"Analyzed {report.get('files_analyzed', 0)} files; "
                f"{report.get('ai_candidate_count', 0)} "
                "files require AI understanding."
            ),
            stage_details_json={
                "files_selected": report.get("files_selected", 0),
                "files_ignored": report.get("files_ignored", 0),
                "source_files_analyzed": report.get(
                    "source_files_analyzed", 0
                ),
                "ai_candidate_count": report.get(
                    "ai_candidate_count", 0
                ),
                "documentation_count": report.get(
                    "documentation_count", 0
                ),
                "manifest_count": report.get(
                    "manifest_count", 0
                ),
                "errors": report.get("errors", []),
            },
            started_at=now,
            completed_at=now,
        )

        # 2. Create repository snapshot using actual model fields.
        snapshot = RepositorySnapshot(
            repository_id=repository.id,
            commit_sha=commit_sha,
            branch_name=report.get(
                "branch",
                repository.default_branch or "main",
            ),
            total_files=report.get("total_files_discovered", 0),
            total_directories=report.get("total_directories_discovered", 0),
            structure_json=snapshot_structure,
            manifests_json=manifest_data,
            snapshot_summary=(
                f"Repository snapshot for {repository.full_name}. "
                f"Commit: {commit_sha}. "
                f"Files analyzed: {report.get('files_analyzed', 0)}."
            ),
            created_at=now,
        )

        try:
            # 3. Add both records to one transaction.
            self.db.add(scan)
            self.db.add(snapshot)
            self.db.flush()
            memory_service = RepositoryMemoryService(self.db)

            memory_result = memory_service.persist_snapshot_knowledge(
                repository=repository,
                snapshot=snapshot,
            )

            # 4. Update repository indexing information.
            repository.latest_commit_sha = commit_sha
            repository.is_indexed = True
            repository.updated_at = now

            self.db.commit()
        
            self.db.refresh(scan)
            self.db.refresh(snapshot)

            return {
                "success": True,
                "scan_id": str(scan.id),
                "snapshot_id": str(snapshot.id),
                "commit_sha": commit_sha,
                "files_analyzed": scan.files_analyzed,
                "snapshot_files": snapshot.total_files,
                "repository_memory": memory_result,
            }

        except Exception:
            self.db.rollback()
            raise
