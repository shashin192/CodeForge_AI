
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.repository_scan import RepositoryScan
from app.models.repository_snapshot import RepositorySnapshot


class RepositoryKnowledgeService:

    def __init__(self, db: Session):
        self.db = db

    def get_repository_knowledge(self, repository_id) -> dict:

        # 1. Retrieve the repository
        repository = self.db.scalar(
            select(Repository).where(
                Repository.id == repository_id
            )
        )

        if not repository:
            return {
                "success": False,
                "message": "Repository not found."
            }

        # 2. Retrieve the latest snapshot
        snapshot = self.db.scalar(
            select(RepositorySnapshot)
            .where(
                RepositorySnapshot.repository_id == repository_id
            )
            .order_by(RepositorySnapshot.created_at.desc())
            .limit(1)
        )

        if not snapshot:
            return {
                "success": False,
                "message": "No repository snapshot found.",
                "repository_id": str(repository.id)
            }

        # 3. Retrieve the latest scan
        scan = self.db.scalar(
            select(RepositoryScan)
            .where(
                RepositoryScan.repository_id == repository_id
            )
            .order_by(RepositoryScan.created_at.desc())
            .limit(1)
        )

        # 4. Validate snapshot freshness against the latest
        # commit SHA already known to our database.
        latest_commit = repository.latest_commit_sha
        snapshot_commit = snapshot.commit_sha

        is_fresh = (
            latest_commit is not None
            and snapshot_commit == latest_commit
        )

        # 5. Return consolidated repository knowledge
        return {
            "success": True,
            "repository": {
                "id": str(repository.id),
                "name": repository.name,
                "full_name": repository.full_name,
                "default_branch": repository.default_branch,
                "latest_commit_sha": latest_commit
            },
            "snapshot": {
                "id": str(snapshot.id),
                "commit_sha": snapshot_commit,
                "branch_name": snapshot.branch_name,
                "total_files": snapshot.total_files,
                "total_directories": snapshot.total_directories,
                "structure": snapshot.structure_json,
                "manifests": snapshot.manifests_json,
                "summary": snapshot.snapshot_summary
            },
            "scan": {
                "id": str(scan.id) if scan else None,
                "status": scan.status if scan else None,
                "files_analyzed": (
                    scan.files_analyzed if scan else 0
                ),
                "files_skipped": (
                    scan.files_skipped if scan else 0
                ),
                "total_files": scan.total_files if scan else 0,
                "summary": scan.scan_summary if scan else None
            },
            "freshness": {
                "is_fresh": is_fresh,
                "snapshot_commit": snapshot_commit,
                "latest_known_commit": latest_commit,
                "requires_refresh": not is_fresh
            }
        }
