
import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.scanner import RepositoryScanner
from app.analyzers.incremental_scanner import (
    IncrementalRepositoryScanner,
)
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot

from app.services.repository_change_service import (
    RepositoryChangeService,
)
from app.services.repository_persistence import (
    RepositoryPersistenceService,
)


logger = logging.getLogger("codeforge.repository_refresh")

COMMIT_SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")


class RepositoryRefreshService:

    def __init__(self, db: Session):
        self.db = db
        self.scanner = RepositoryScanner()
        self.change_service = RepositoryChangeService(db)
        self.incremental_scanner = IncrementalRepositoryScanner(db)
        self.persistence = RepositoryPersistenceService(db)

    # ---------------------------------------------------------
    # REPOSITORY SNAPSHOT CHECK
    # ---------------------------------------------------------

    def _has_previous_snapshot(
        self,
        repository_id,
    ) -> bool:

        snapshot_id = self.db.execute(
            select(RepositorySnapshot.id)
            .where(
                RepositorySnapshot.repository_id == repository_id
            )
            .limit(1)
        ).scalar_one_or_none()

        return snapshot_id is not None

    # ---------------------------------------------------------
    # GITHUB COMMIT RESOLUTION
    # ---------------------------------------------------------

    async def _resolve_latest_commit(
        self,
        github,
        owner: str,
        repo_name: str,
        current_branch: str,
    ) -> tuple[str, str]:
        """
        Resolve the actual default branch and its latest commit.

        GitHub's commit endpoint returns a dictionary containing
        the commit SHA in its top-level 'sha' field.
        """

        branch = current_branch or "main"

        try:

            metadata = await github.get_repository_metadata(
                owner=owner,
                repo=repo_name,
            )

            if isinstance(metadata, dict):

                remote_default_branch = metadata.get(
                    "default_branch"
                )

                if (
                    isinstance(remote_default_branch, str)
                    and remote_default_branch.strip()
                ):
                    branch = remote_default_branch.strip()

        except Exception as exc:

            logger.warning(
                "Could not retrieve remote default branch for %s/%s: %s",
                owner,
                repo_name,
                exc,
            )

            # Continue with the locally stored default branch.
            # The commit request below will determine whether it
            # is actually usable.

        try:

            commit_data = await github.get_latest_commit(
                owner=owner,
                repo=repo_name,
                branch=branch,
            )

        except Exception as exc:

            raise RuntimeError(
                f"Unable to retrieve the latest GitHub commit "
                f"for {owner}/{repo_name} on branch {branch}: {exc}"
            ) from exc

        if not isinstance(commit_data, dict):

            raise RuntimeError(
                "GitHub returned an unexpected latest-commit response."
            )

        head_sha = commit_data.get("sha")

        if (
            not isinstance(head_sha, str)
            or not COMMIT_SHA_PATTERN.fullmatch(head_sha)
        ):

            raise RuntimeError(
                "GitHub latest-commit response did not contain "
                "a valid 40-character commit SHA."
            )

        return head_sha, branch

    # ---------------------------------------------------------
    # MAIN REFRESH OPERATION
    # ---------------------------------------------------------

    async def refresh_if_needed(
        self,
        repository: Repository,
        github,
    ) -> dict:

        if not repository.full_name or "/" not in repository.full_name:

            raise ValueError(
                "Repository full_name must have owner/repository format."
            )

        owner, repo_name = repository.full_name.split("/", 1)

        if not owner or not repo_name:

            raise ValueError(
                "Invalid repository owner or name."
            )

        branch = repository.default_branch or "main"

        logger.info(
            "Starting refresh for %s/%s",
            owner,
            repo_name,
        )

        # -----------------------------------------------------
        # 1. CHECK WHETHER A PREVIOUS SNAPSHOT EXISTS
        # -----------------------------------------------------

        has_previous_snapshot = self._has_previous_snapshot(
            repository.id
        )

        logger.info(
            "Previous snapshot exists: %s",
            has_previous_snapshot,
        )

        # -----------------------------------------------------
        # 2. DETECT REPOSITORY CHANGES
        # -----------------------------------------------------

        change_result = await self.change_service.detect_changes(
            repository=repository,
            github=github,
        )

        if not isinstance(change_result, dict):

            raise RuntimeError(
                "Repository change detection returned an invalid result."
            )

        logger.info(
            "Repository change detection: %s",
            change_result,
        )

        # -----------------------------------------------------
        # 3. REUSE SNAPSHOT IF NOTHING HAS CHANGED
        # -----------------------------------------------------

        if (
            has_previous_snapshot
            and not change_result.get("has_changes", False)
            and not change_result.get("requires_full_scan", False)
        ):

            head_sha = change_result.get("head_commit")

            if not head_sha:
                head_sha = repository.latest_commit_sha

            if (
                isinstance(head_sha, str)
                and COMMIT_SHA_PATTERN.fullmatch(head_sha)
            ):

                repository.latest_commit_sha = head_sha

                self.db.commit()

                logger.info(
                    "Repository is already up to date: %s",
                    head_sha,
                )

                return {
                    "success": True,
                    "refreshed": False,
                    "reason": "repository_already_up_to_date",
                    "commit_sha": head_sha,
                }

            logger.warning(
                "No valid commit SHA available for the "
                "up-to-date response. Resolving from GitHub."
            )

        # -----------------------------------------------------
        # 4. RESOLVE TARGET COMMIT SHA
        # -----------------------------------------------------

        head_sha = change_result.get("head_commit")

        if (
            not isinstance(head_sha, str)
            or not COMMIT_SHA_PATTERN.fullmatch(head_sha)
        ):

            logger.warning(
                "Change detection did not provide a valid commit SHA. "
                "Resolving the latest commit directly from GitHub."
            )

            head_sha, branch = await self._resolve_latest_commit(
                github=github,
                owner=owner,
                repo_name=repo_name,
                current_branch=branch,
            )

        logger.info(
            "Target repository commit: %s",
            head_sha,
        )

        # -----------------------------------------------------
        # 5. INITIAL SNAPSHOT ALWAYS REQUIRES FULL SCAN
        # -----------------------------------------------------

        if not has_previous_snapshot:

            use_full_scan = True

            logger.info(
                "No previous snapshot exists. "
                "Forcing initial full repository scan."
            )

        else:

            use_full_scan = change_result.get(
                "requires_full_scan",
                False,
            )

        # -----------------------------------------------------
        # 6. INCREMENTAL SCAN WHEN SAFE
        # -----------------------------------------------------

        incremental_result = None

        if not use_full_scan:

            incremental_result = (
                await self.incremental_scanner.scan_changes(
                    repository=repository,
                    github=github,
                    change_result=change_result,
                )
            )

            if not isinstance(incremental_result, dict):

                logger.warning(
                    "Incremental scanner returned an invalid result. "
                    "Falling back to full scan."
                )

                use_full_scan = True

            elif incremental_result.get("requires_full_scan"):

                use_full_scan = True

            elif not incremental_result.get("success"):

                use_full_scan = True

            elif incremental_result.get(
                "report",
                {},
            ).get("errors"):

                use_full_scan = True

            if use_full_scan:

                logger.warning(
                    "Incremental scan was unsafe or unsuccessful. "
                    "Falling back to full scan."
                )

        # -----------------------------------------------------
        # 7. FULL SCAN OR INCREMENTAL SCAN
        # -----------------------------------------------------

        if use_full_scan:

            report = await self.scanner.scan_repository(
                github=github,
                owner=owner,
                repo=repo_name,
                branch=branch,
                ref=head_sha,
            )

            if not isinstance(report, dict):

                raise RuntimeError(
                    "Repository scanner returned an invalid report."
                )

            if report.get("status") == "failed":

                raise RuntimeError(
                    f"Full repository scan failed: "
                    f"{report.get('errors')}"
                )

            scan_mode = "full"

        else:

            report = incremental_result.get("report")

            if not isinstance(report, dict):

                logger.warning(
                    "Incremental scan did not return a valid report. "
                    "Falling back to full scan."
                )

                report = await self.scanner.scan_repository(
                    github=github,
                    owner=owner,
                    repo=repo_name,
                    branch=branch,
                    ref=head_sha,
                )

                if (
                    not isinstance(report, dict)
                    or report.get("status") == "failed"
                ):

                    raise RuntimeError(
                        "Full repository scan failed after "
                        "incremental scan fallback."
                    )

                scan_mode = "full"

            else:

                scan_mode = "incremental"

        # -----------------------------------------------------
        # 8. PERSIST THE NEW SNAPSHOT
        # -----------------------------------------------------

        persistence_result = self.persistence.persist_scan(
            repository=repository,
            report=report,
            commit_sha=head_sha,
        )

        # Keep the repository's latest SHA synchronized.
        repository.latest_commit_sha = head_sha

        self.db.commit()

        logger.info(
            "Repository refresh completed: %s (%s)",
            head_sha,
            scan_mode,
        )

        # -----------------------------------------------------
        # 9. RETURN REFRESH RESULT
        # -----------------------------------------------------

        return {
            "success": True,
            "refreshed": True,
            "scan_mode": scan_mode,
            "reason": (
                "initial_full_scan_completed"
                if not has_previous_snapshot
                else (
                    "incremental_scan_completed"
                    if scan_mode == "incremental"
                    else "full_scan_completed"
                )
            ),
            "commit_sha": head_sha,
            "change_detection": change_result,
            "scan": {
                "files_analyzed": report.get(
                    "files_analyzed",
                    0,
                ),
                "files_skipped": report.get(
                    "files_skipped",
                    0,
                ),
                "total_files": report.get(
                    "total_files_discovered",
                    0,
                ),
                "status": report.get("status"),
            },
            "persistence": persistence_result,
        }
