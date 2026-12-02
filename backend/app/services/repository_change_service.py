
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot


class RepositoryChangeService:
    """
    Compares the latest saved repository snapshot with GitHub
    and classifies changed files for incremental scanning.
    """

    MAX_COMPARE_FILES = 300

    def __init__(self, db: Session):
        self.db = db

    async def detect_changes(
        self,
        repository: Repository,
        github,
    ) -> dict:

        # 1. Retrieve the latest saved snapshot
        snapshot = self.db.scalar(
            select(RepositorySnapshot)
            .where(
                RepositorySnapshot.repository_id == repository.id
            )
            .order_by(RepositorySnapshot.created_at.desc())
            .limit(1)
        )

        if snapshot is None:
            return {
                "success": True,
                "requires_full_scan": True,
                "reason": "no_previous_snapshot",
                "changes": None,
            }

        base_sha = snapshot.commit_sha

        # 2. Retrieve the current remote commit
        owner, repo_name = repository.full_name.split("/", 1)
        branch = repository.default_branch or "main"

        latest_commit = await github.get_latest_commit(
            owner=owner,
            repo=repo_name,
            branch=branch,
        )

        head_sha = latest_commit["sha"]

        # 3. Check whether the repository has changed
        if base_sha == head_sha:
            return {
                "success": True,
                "requires_full_scan": False,
                "has_changes": False,
                "reason": "repository_unchanged",
                "base_commit": base_sha,
                "head_commit": head_sha,
                "changes": {
                    "added": [],
                    "modified": [],
                    "deleted": [],
                    "renamed": [],
                },
            }

        # 4. Compare previous and latest commits
        comparison = await github.compare_commits(
            owner=owner,
            repo=repo_name,
            base=base_sha,
            head=head_sha,
        )

        comparison_status = comparison.get("status")
        changed_files = comparison.get("files")

        # 5. Validate comparison completeness
        if comparison_status != "ahead":
            return {
                "success": True,
                "requires_full_scan": True,
                "reason": "non_linear_commit_history",
                "comparison_status": comparison_status,
                "base_commit": base_sha,
                "head_commit": head_sha,
            }

        if not isinstance(changed_files, list):
            return {
                "success": True,
                "requires_full_scan": True,
                "reason": "missing_changed_file_data",
                "base_commit": base_sha,
                "head_commit": head_sha,
            }

        # GitHub's compare endpoint exposes at most 300 changed files.
        # At this limit, completeness cannot be guaranteed.
        if len(changed_files) >= self.MAX_COMPARE_FILES:
            return {
                "success": True,
                "requires_full_scan": True,
                "reason": "github_compare_file_limit_reached",
                "base_commit": base_sha,
                "head_commit": head_sha,
                "reported_files": len(changed_files),
            }

        if comparison.get("ahead_by", 0) > 0 and not changed_files:
            return {
                "success": True,
                "requires_full_scan": True,
                "reason": "comparison_has_no_file_details",
                "base_commit": base_sha,
                "head_commit": head_sha,
            }

        # 6. Classify changed files
        changes = {
            "added": [],
            "modified": [],
            "deleted": [],
            "renamed": [],
        }

        for file_info in changed_files:

            status = file_info.get("status")
            filename = file_info.get("filename")

            if not filename:
                return {
                    "success": True,
                    "requires_full_scan": True,
                    "reason": "invalid_changed_file_entry",
                    "base_commit": base_sha,
                    "head_commit": head_sha,
                }

            file_change = {
                "file_path": filename,
                "previous_filename": file_info.get(
                    "previous_filename"
                ),
                "additions": file_info.get("additions", 0),
                "deletions": file_info.get("deletions", 0),
                "changes": file_info.get("changes", 0),
            }

            if status == "added":
                changes["added"].append(file_change)

            elif status == "modified":
                changes["modified"].append(file_change)

            elif status == "removed":
                changes["deleted"].append(file_change)

            elif status == "renamed":
                if not file_change["previous_filename"]:
                    return {
                        "success": True,
                        "requires_full_scan": True,
                        "reason": "rename_source_path_missing",
                        "base_commit": base_sha,
                        "head_commit": head_sha,
                    }

                changes["renamed"].append(file_change)

            else:
                return {
                    "success": True,
                    "requires_full_scan": True,
                    "reason": "unsupported_change_status",
                    "unsupported_status": status,
                    "base_commit": base_sha,
                    "head_commit": head_sha,
                }

        # 7. Return the classified changes
        total_changed_files = sum(
            len(items) for items in changes.values()
        )

        return {
            "success": True,
            "requires_full_scan": False,
            "has_changes": total_changed_files > 0,
            "reason": "changes_classified",
            "base_commit": base_sha,
            "head_commit": head_sha,
            "total_commits": comparison.get("total_commits", 0),
            "ahead_by": comparison.get("ahead_by", 0),
            "total_changed_files": total_changed_files,
            "changes": changes,
        }
