
import asyncio
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.scanner import RepositoryScanner
from app.analyzers.registry import analyzer_registry
from app.models.repository_snapshot import RepositorySnapshot


class IncrementalRepositoryScanner:
    """
    Re-analyzes only changed repository files and merges their
    knowledge with the previous repository snapshot.
    """

    MAX_CHANGED_FILES = 200
    MAX_FILE_SIZE = 1_000_000
    MAX_CONCURRENT_REQUESTS = 5

    def __init__(self, db: Session):
        self.db = db
        self.scanner = RepositoryScanner()

    @staticmethod
    def _remove_path(data: dict, path: str):
        """Remove a file from all stored knowledge categories."""

        for key in (
            "structural_analysis",
            "documentation",
            "ai_candidates",
            "errors",
        ):
            data[key] = [
                item for item in data.get(key, [])
                if item.get("file_path", item.get("file")) != path
            ]

        data["manifests"] = [
            item for item in data.get("manifests", [])
            if item.get("file_path") != path
        ]

    async def scan_changes(
        self,
        repository,
        github,
        change_result: dict[str, Any],
    ) -> dict[str, Any]:

        if change_result.get("requires_full_scan"):
            return {
                "success": False,
                "requires_full_scan": True,
                "reason": change_result.get("reason"),
            }

        if not change_result.get("has_changes"):
            return {
                "success": True,
                "requires_full_scan": False,
                "has_changes": False,
                "reason": "repository_unchanged",
            }

        # 1. Retrieve the previous snapshot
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
                "success": False,
                "requires_full_scan": True,
                "reason": "previous_snapshot_missing",
            }

        head_sha = change_result["head_commit"]
        owner, repo_name = repository.full_name.split("/", 1)
        branch = repository.default_branch or "main"

        changes = change_result["changes"]

        # 2. Collect all changed paths
        changed_paths = set()

        for category in ("added", "modified", "deleted", "renamed"):
            for item in changes.get(category, []):
                changed_paths.add(item["file_path"])

                if category == "renamed":
                    changed_paths.add(item["previous_filename"])

        if len(changed_paths) > self.MAX_CHANGED_FILES:
            return {
                "success": False,
                "requires_full_scan": True,
                "reason": "incremental_file_limit_exceeded",
            }

        # 3. Retrieve the tree at the exact target commit
        tree_response = await github.get_repository_tree(
            owner,
            repo_name,
            head_sha,
        )

        if tree_response.get("truncated"):
            return {
                "success": False,
                "requires_full_scan": True,
                "reason": "repository_tree_truncated",
            }

        tree_entries = tree_response.get("tree", [])

        current_blobs = {
            item["path"]: item
            for item in tree_entries
            if item.get("type") == "blob"
        }

        # 4. Copy previous knowledge before modifying it
        previous_structure = snapshot.structure_json or {}

        updated = {
            "structural_analysis": list(
                previous_structure.get("structural_analysis", [])
            ),
            "documentation": list(
                previous_structure.get("documentation", [])
            ),
            "ai_candidates": list(
                previous_structure.get("ai_candidates", [])
            ),
            "errors": list(
                previous_structure.get("errors", [])
            ),
            "manifests": list(snapshot.manifests_json or []),
        }

        # 5. Remove old paths for deleted and renamed files
        for item in changes.get("deleted", []):
            self._remove_path(updated, item["file_path"])

        for item in changes.get("renamed", []):
            self._remove_path(
                updated,
                item["previous_filename"],
            )
            self._remove_path(
                updated,
                item["file_path"],
            )
        files_analyzed = 0
        files_skipped = 0
        source_files_analyzed = 0
        
        # 6. Identify files that need fetching
        files_to_process = []

        for category in ("added", "modified", "renamed"):
            for item in changes.get(category, []):
                path = item["file_path"]
                tree_item = current_blobs.get(path)

                # A changed file missing from the new tree
                # cannot safely be analyzed.
                if tree_item is None:
                    return {
                        "success": False,
                        "requires_full_scan": True,
                        "reason": "changed_file_missing_from_target_tree",
                        "file_path": path,
                    }

                self._remove_path(updated, path)

                size = tree_item.get("size", 0)

                if size and size > self.MAX_FILE_SIZE:
                    files_skipped += 1
                    updated["errors"].append({
                        "file": path,
                        "stage": "file_filtering",
                        "error": "File exceeds the 1 MB scanning limit",
                    })
                    continue

                classification = self.scanner.classify_file(path)

                if classification["category"] == "other":
                    continue

                files_to_process.append({
                    "path": path,
                    "classification": classification,
                })

        if len(files_to_process) > self.MAX_CHANGED_FILES:
            return {
                "success": False,
                "requires_full_scan": True,
                "reason": "incremental_file_limit_exceeded",
            }

        # 7. Fetch changed files concurrently
        semaphore = asyncio.Semaphore(
            self.MAX_CONCURRENT_REQUESTS
        )

        async def fetch_file(file_info):
            async with semaphore:
                try:
                    content = await github.get_file_content(
                        owner,
                        repo_name,
                        file_info["path"],
                        head_sha,
                    )

                    return {
                        "file_info": file_info,
                        "content": content,
                        "error": None,
                    }

                except Exception as exc:
                    return {
                        "file_info": file_info,
                        "content": None,
                        "error": str(exc),
                    }

        fetched = await asyncio.gather(
            *(fetch_file(item) for item in files_to_process)
        )

        # 8. Analyze changed files
       
        for result in fetched:
            file_info = result["file_info"]
            path = file_info["path"]
            classification = file_info["classification"]
            content = result["content"]

            if result["error"] or not isinstance(content, str):
                files_skipped += 1
                updated["errors"].append({
                    "file": path,
                    "stage": "file_retrieval",
                    "error": result["error"] or "Invalid file content",
                })
                continue

            category = classification["category"]

            if category == "documentation":
                updated["documentation"].append({
                    "file_path": path,
                    "content_length": len(content),
                    "status": "retrieved",
                })
                files_analyzed += 1
                continue

            if category == "manifest":
                updated["manifests"].append({
                    "file_path": path,
                    "content_length": len(content),
                    "status": "retrieved",
                })
                files_analyzed += 1
                continue

            language = classification["language"]

            if classification["parser_available"]:
                try:
                    analysis = analyzer_registry.analyze(
                        language,
                        content,
                    )

                    updated["structural_analysis"].append({
                        "file_path": path,
                        "language": language,
                        "analysis": analysis,
                    })

                    files_analyzed += 1
                    source_files_analyzed += 1

                except Exception as exc:
                    files_skipped += 1
                    updated["errors"].append({
                        "file": path,
                        "stage": "structural_analysis",
                        "error": str(exc),
                    })

            else:
                updated["ai_candidates"].append({
                    "file_path": path,
                    "language": language,
                    "content_length": len(content),
                    "status": classification["status"],
                })


        total_files = len(current_blobs)
        total_directories = sum(
            1 for item in tree_entries
            if item.get("type") == "tree"
        )

        total_analyzed_knowledge = sum(
            len(updated[key])
            for key in (
                "structural_analysis",
                "documentation",
                "ai_candidates",
            )
        ) + len(updated["manifests"])

        report = {
            "repository": repository.full_name,
            "branch": branch,
            "status": (
                "completed_with_errors"
                if updated["errors"]
                else "completed"
            ),
            "total_files_discovered": total_files,
            "total_directories": total_directories,
            "files_selected": len(files_to_process),
            "files_ignored": 0,
            "files_analyzed": files_analyzed,
            "files_skipped": files_skipped,
            "source_files_analyzed": source_files_analyzed,
            "ai_candidate_count": len(updated["ai_candidates"]),
            "documentation_count": len(updated["documentation"]),
            "manifest_count": len(updated["manifests"]),
            "incremental": True,
            "changed_files": len(changed_paths),
            "knowledge_entries": total_analyzed_knowledge,
            "structural_analysis": updated["structural_analysis"],
            "documentation": updated["documentation"],
            "ai_candidates": updated["ai_candidates"],
            "manifests": updated["manifests"],
            "errors": updated["errors"],
            "previous_snapshot_commit": snapshot.commit_sha,
            "commit_sha": head_sha,
        }

        return {
            "success": True,
            "requires_full_scan": False,
            "has_changes": True,
            "report": report,
            "updated_knowledge": updated,
        }
