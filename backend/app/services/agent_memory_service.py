
import logging
import re
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent_finding import AgentFinding
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot


logger = logging.getLogger(__name__)


class AgentMemoryError(Exception):
    """Raised when Agent Memory operations fail."""


class AgentMemoryService:

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # ANALYSIS NORMALIZATION BEFORE PERSISTENCE
    # ---------------------------------------------------------

    @staticmethod
    def _prepare_analysis_for_persistence(
        agent_type: str,
        analysis: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Prepare an independent analysis copy for persistence.

        For Test Agent analyses, an empty accepted findings list
        must not be accompanied by a summary claiming confirmed
        testing weaknesses.

        This is a persistence safeguard, not source verification.
        Source evidence must already have been validated by the agent.
        """

        prepared = dict(analysis)

        if agent_type != "test":
            return prepared

        findings = prepared.get("findings", [])

        if not isinstance(findings, list):
            findings = []

        prepared["findings"] = findings

        if not findings:

            prepared["summary"] = (
                "No evidence-backed testing weaknesses were "
                "accepted for this analysis. This does not establish "
                "complete repository-wide test coverage. Refer to "
                "the analysis limitations for unavailable files "
                "and retrieval constraints."
            )

        # TestAnalysisResult uses these names rather than
        # the generic files_analyzed field.
        return prepared

    @staticmethod
    def _collect_source_paths(
        agent_type: str,
        analysis: dict[str, Any],
    ) -> list[str]:

        source_paths = set()

        candidate_fields = [
            "files_analyzed",
            "test_files_analyzed",
            "implementation_files_analyzed",
        ]

        for field in candidate_fields:

            values = analysis.get(field) or []

            if not isinstance(values, list):
                continue

            for path in values:

                if isinstance(path, str) and path.strip():
                    source_paths.add(path.strip())

        for finding in analysis.get("findings", []):

            if not isinstance(finding, dict):
                continue

            for path in finding.get("affected_files") or []:

                if isinstance(path, str) and path.strip():
                    source_paths.add(path.strip())

            for evidence in finding.get("evidence") or []:

                if not isinstance(evidence, dict):
                    continue

                path = evidence.get("file_path")

                if isinstance(path, str) and path.strip():
                    source_paths.add(path.strip())

        return sorted(source_paths)

    # ---------------------------------------------------------
    # 1. SAVE AGENT FINDINGS
    # ---------------------------------------------------------

    def save_findings(
        self,
        repository_id: UUID | str,
        snapshot_id: UUID | str,
        agent_type: str,
        analysis: dict[str, Any],
    ) -> dict:

        try:

            repository = self.db.get(
                Repository,
                repository_id,
            )

            if repository is None:
                raise AgentMemoryError(
                    "Repository not found."
                )

            snapshot = self.db.get(
                RepositorySnapshot,
                snapshot_id,
            )

            if snapshot is None:
                raise AgentMemoryError(
                    "Repository snapshot not found."
                )

            if snapshot.repository_id != repository.id:
                raise AgentMemoryError(
                    "Snapshot does not belong to this repository."
                )

            if not snapshot.commit_sha:
                raise AgentMemoryError(
                    "Snapshot does not contain a commit SHA."
                )

            if not isinstance(analysis, dict):
                raise AgentMemoryError(
                    "Analysis must be a dictionary."
                )

            if (
                not agent_type
                or not isinstance(agent_type, str)
            ):
                raise AgentMemoryError(
                    "A valid agent type is required."
                )

            # Do not mutate the caller's analysis object.
            prepared_analysis = (
                self._prepare_analysis_for_persistence(
                    agent_type,
                    analysis,
                )
            )

            confidence = prepared_analysis.get(
                "overall_confidence"
            )

            if confidence is not None:

                try:
                    confidence = float(confidence)
                except (TypeError, ValueError) as exc:
                    raise AgentMemoryError(
                        "Invalid analysis confidence."
                    ) from exc

                if not 0.0 <= confidence <= 1.0:
                    raise AgentMemoryError(
                        "Invalid analysis confidence."
                    )

            source_paths = self._collect_source_paths(
                agent_type,
                prepared_analysis,
            )

            record = AgentFinding(
                repository_id=repository.id,
                snapshot_id=snapshot.id,
                commit_sha=snapshot.commit_sha,
                agent_type=agent_type,
                summary=prepared_analysis.get(
                    "summary",
                    "Agent analysis completed.",
                ),
                findings_json=prepared_analysis,
                source_paths=source_paths,
                confidence=confidence,
            )

            self.db.add(record)
            self.db.commit()
            self.db.refresh(record)

            logger.info(
                "Saved %s analysis for repository %s at commit %s",
                agent_type,
                repository.id,
                snapshot.commit_sha,
            )

            return {
                "success": True,
                "finding_id": str(record.id),
                "repository_id": str(record.repository_id),
                "snapshot_id": str(record.snapshot_id),
                "commit_sha": record.commit_sha,
                "agent_type": record.agent_type,
                "summary": record.summary,
                "source_paths": record.source_paths,
                "confidence": record.confidence,
            }

        except Exception as exc:

            self.db.rollback()

            if isinstance(exc, AgentMemoryError):
                raise

            logger.exception(
                "Failed to save agent findings."
            )

            raise AgentMemoryError(
                "Could not persist agent findings."
            ) from exc

    # ---------------------------------------------------------
    # 2. SERIALIZE DATABASE RECORD
    # ---------------------------------------------------------

    @staticmethod
    def _serialize(record: AgentFinding) -> dict:

        return {
            "id": str(record.id),
            "repository_id": str(record.repository_id),
            "snapshot_id": str(record.snapshot_id),
            "commit_sha": record.commit_sha,
            "agent_type": record.agent_type,
            "summary": record.summary,
            "findings": record.findings_json,
            "source_paths": record.source_paths,
            "confidence": record.confidence,
            "created_at": (
                record.created_at.isoformat()
                if record.created_at else None
            ),
        }

    # ---------------------------------------------------------
    # 3. RETRIEVE REPOSITORY FINDINGS
    # ---------------------------------------------------------

    def get_findings(
        self,
        repository_id: UUID | str,
        agent_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:

        if not 1 <= limit <= 200:
            raise AgentMemoryError(
                "Limit must be between 1 and 200."
            )

        if offset < 0:
            raise AgentMemoryError(
                "Offset must be zero or a positive integer."
            )

        statement = select(AgentFinding).where(
            AgentFinding.repository_id == repository_id
        )

        if agent_type:
            statement = statement.where(
                AgentFinding.agent_type == agent_type
            )

        statement = (
            statement
            .order_by(
                AgentFinding.created_at.desc(),
                AgentFinding.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )

        records = self.db.scalars(statement).all()

        return [
            self._serialize(record)
            for record in records
        ]

    # ---------------------------------------------------------
    # 4. RETRIEVE FINDINGS FOR A SPECIFIC COMMIT
    # ---------------------------------------------------------

    def get_findings_by_commit(
        self,
        repository_id: UUID | str,
        commit_sha: str,
        agent_type: str | None = None,
    ) -> list[dict]:

        statement = select(AgentFinding).where(
            AgentFinding.repository_id == repository_id,
            AgentFinding.commit_sha == commit_sha,
        )

        if agent_type:
            statement = statement.where(
                AgentFinding.agent_type == agent_type
            )

        statement = statement.order_by(
            AgentFinding.created_at.desc(),
            AgentFinding.id.desc(),
        )

        records = self.db.scalars(statement).all()

        return [
            self._serialize(record)
            for record in records
        ]

    # ---------------------------------------------------------
    # 5. RETRIEVE HISTORICAL FINDINGS
    # ---------------------------------------------------------

    def get_historical_findings(
        self,
        repository_id: UUID | str,
        current_snapshot_id: UUID | str,
        agent_type: str = "bug",
        limit: int = 20,
    ) -> list[dict]:

        if not 1 <= limit <= 200:
            raise AgentMemoryError(
                "Limit must be between 1 and 200."
            )

        current_snapshot = self.db.get(
            RepositorySnapshot,
            current_snapshot_id,
        )

        if current_snapshot is None:
            raise AgentMemoryError(
                "Current repository snapshot not found."
            )

        if str(current_snapshot.repository_id) != str(repository_id):
            raise AgentMemoryError(
                "Snapshot does not belong to this repository."
            )

        if not current_snapshot.created_at:
            raise AgentMemoryError(
                "Current snapshot has no creation timestamp."
            )

        statement = (
            select(AgentFinding)
            .join(
                RepositorySnapshot,
                AgentFinding.snapshot_id == RepositorySnapshot.id,
            )
            .where(
                AgentFinding.repository_id == repository_id,
                AgentFinding.agent_type == agent_type,
                RepositorySnapshot.repository_id == repository_id,
                RepositorySnapshot.created_at
                < current_snapshot.created_at,
                AgentFinding.commit_sha
                != current_snapshot.commit_sha,
            )
            .order_by(
                RepositorySnapshot.created_at.desc(),
                AgentFinding.created_at.desc(),
                AgentFinding.id.desc(),
            )
            .limit(limit)
        )

        records = self.db.scalars(statement).all()

        return [
            self._serialize(record)
            for record in records
        ]

    # ---------------------------------------------------------
    # 6. FIND PREVIOUSLY ANALYZED COMMIT
    # ---------------------------------------------------------

    def get_previous_commit_sha(
        self,
        repository_id: UUID | str,
        current_snapshot_id: UUID | str,
        agent_type: str = "bug",
    ) -> str | None:

        if not current_snapshot_id:
            raise AgentMemoryError(
                "Current snapshot ID is required."
            )

        current_snapshot = self.db.get(
            RepositorySnapshot,
            current_snapshot_id,
        )

        if current_snapshot is None:
            raise AgentMemoryError(
                "Current repository snapshot not found."
            )

        if str(current_snapshot.repository_id) != str(repository_id):
            raise AgentMemoryError(
                "Snapshot does not belong to this repository."
            )

        if not current_snapshot.created_at:
            raise AgentMemoryError(
                "Current snapshot has no creation timestamp."
            )

        earlier_analysis_exists = (
            select(AgentFinding.id)
            .where(
                AgentFinding.repository_id == repository_id,
                AgentFinding.snapshot_id == RepositorySnapshot.id,
                AgentFinding.agent_type == agent_type,
            )
            .exists()
        )

        statement = (
            select(RepositorySnapshot.commit_sha)
            .where(
                RepositorySnapshot.repository_id == repository_id,
                RepositorySnapshot.created_at
                < current_snapshot.created_at,
                RepositorySnapshot.commit_sha.is_not(None),
                earlier_analysis_exists,
            )
            .order_by(
                RepositorySnapshot.created_at.desc(),
            )
            .limit(1)
        )

        return self.db.execute(
            statement
        ).scalar_one_or_none()

    # ---------------------------------------------------------
    # 7. FINDING NORMALIZATION AND SIMILARITY
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_text(value: Any) -> str:

        if not isinstance(value, str):
            return ""

        value = value.lower().strip()
        value = re.sub(r"[^a-z0-9]+", " ", value)

        return " ".join(value.split())

    @staticmethod
    def _normalize_path(value: Any) -> str:

        if not isinstance(value, str):
            return ""

        path = value.replace("\\", "/").strip()

        while path.startswith("./"):
            path = path[2:]

        path = re.sub(r"/+", "/", path)

        return path.casefold()

    @classmethod
    def _token_similarity(
        cls,
        first: str,
        second: str,
    ) -> float:

        first_tokens = set(
            cls._normalize_text(first).split()
        )
        second_tokens = set(
            cls._normalize_text(second).split()
        )

        if not first_tokens or not second_tokens:
            return 0.0

        return (
            len(first_tokens & second_tokens)
            / len(first_tokens | second_tokens)
        )

    @classmethod
    def _text_similarity(
        cls,
        first: str,
        second: str,
    ) -> float:

        first = cls._normalize_text(first)
        second = cls._normalize_text(second)

        if not first or not second:
            return 0.0

        sequence_score = SequenceMatcher(
            None, first, second
        ).ratio()

        token_score = cls._token_similarity(
            first, second
        )

        return (
            sequence_score * 0.5
            + token_score * 0.5
        )

    @classmethod
    def _finding_paths(cls, finding: dict) -> set[str]:

        paths = set()

        for path in finding.get("affected_files") or []:

            normalized = cls._normalize_path(path)

            if normalized:
                paths.add(normalized)

        for evidence in finding.get("evidence") or []:

            if not isinstance(evidence, dict):
                continue

            normalized = cls._normalize_path(
                evidence.get("file_path")
            )

            if normalized:
                paths.add(normalized)

        return paths

    @staticmethod
    def _set_similarity(
        first: set,
        second: set,
    ) -> float:

        if not first or not second:
            return 0.0

        union = first | second

        return (
            len(first & second) / len(union)
            if union else 0.0
        )

    @classmethod
    def _finding_similarity(
        cls,
        old_finding: dict,
        new_finding: dict,
    ) -> float:

        title_score = cls._text_similarity(
            old_finding.get("title", ""),
            new_finding.get("title", ""),
        )

        description_score = cls._text_similarity(
            old_finding.get("description", ""),
            new_finding.get("description", ""),
        )

        old_category = cls._normalize_text(
            old_finding.get("category", "")
        )
        new_category = cls._normalize_text(
            new_finding.get("category", "")
        )

        category_score = (
            1.0
            if old_category and old_category == new_category
            else 0.0
        )

        path_score = cls._set_similarity(
            cls._finding_paths(old_finding),
            cls._finding_paths(new_finding),
        )

        score = (
            title_score * 0.35
            + description_score * 0.30
            + category_score * 0.10
            + path_score * 0.25
        )

        return round(score, 4)

    # ---------------------------------------------------------
    # 8. FINDING DEDUPLICATION
    # ---------------------------------------------------------

    @classmethod
    def _deduplicate_findings(
        cls,
        findings: list[dict],
        threshold: float = 0.90,
    ) -> tuple[list[dict], int]:

        unique = []
        duplicate_count = 0

        for finding in findings:

            duplicate_index = None

            for index, existing in enumerate(unique):

                score = cls._finding_similarity(
                    existing, finding
                )

                if score >= threshold:
                    duplicate_index = index
                    break

            if duplicate_index is None:
                unique.append(dict(finding))
                continue

            duplicate_count += 1
            existing = unique[duplicate_index]

            try:
                old_confidence = float(
                    existing.get("confidence", 0.0)
                )
            except (TypeError, ValueError):
                old_confidence = 0.0

            try:
                new_confidence = float(
                    finding.get("confidence", 0.0)
                )
            except (TypeError, ValueError):
                new_confidence = 0.0

            if new_confidence > old_confidence:
                existing["confidence"] = new_confidence

            affected_files = list(
                existing.get("affected_files") or []
            )

            for path in finding.get("affected_files") or []:

                if path not in affected_files:
                    affected_files.append(path)

            existing["affected_files"] = affected_files

            evidence = list(
                existing.get("evidence") or []
            )

            evidence_keys = {
                (
                    cls._normalize_path(item.get("file_path")),
                    item.get("line_number"),
                    cls._normalize_text(item.get("code_snippet")),
                )
                for item in evidence
                if isinstance(item, dict)
            }

            for item in finding.get("evidence") or []:

                if not isinstance(item, dict):
                    continue

                key = (
                    cls._normalize_path(item.get("file_path")),
                    item.get("line_number"),
                    cls._normalize_text(item.get("code_snippet")),
                )

                if key not in evidence_keys:
                    evidence.append(item)
                    evidence_keys.add(key)

            existing["evidence"] = evidence

        return unique, duplicate_count

    # ---------------------------------------------------------
    # 9. CONFIDENCE AND EVIDENCE ASSESSMENT
    # ---------------------------------------------------------

    @staticmethod
    def _confidence_assessment(finding: dict) -> dict:

        try:
            raw_confidence = float(
                finding.get("confidence", 0.0)
            )
        except (TypeError, ValueError):
            raw_confidence = 0.0

        raw_confidence = max(
            0.0, min(1.0, raw_confidence)
        )

        evidence = [
            item
            for item in (finding.get("evidence") or [])
            if isinstance(item, dict)
            and item.get("file_path")
            and item.get("code_snippet")
        ]

        paths = AgentMemoryService._finding_paths(finding)

        if raw_confidence >= 0.80 and evidence and paths:
            evidence_level = "strong"
        elif raw_confidence >= 0.60 and evidence:
            evidence_level = "moderate"
        else:
            evidence_level = "limited"

        if raw_confidence >= 0.80 and evidence_level == "strong":
            confidence_level = "high"
        elif raw_confidence >= 0.60 and evidence:
            confidence_level = "medium"
        else:
            confidence_level = "low"

        return {
            "model_confidence": round(raw_confidence, 4),
            "confidence_level": confidence_level,
            "evidence_level": evidence_level,
            "evidence_count": len(evidence),
            "source_path_count": len(paths),
            "calibration_status": "uncalibrated_model_score",
        }

    # ---------------------------------------------------------
    # 10. COMPARE FINDINGS BETWEEN TWO COMMITS
    # ---------------------------------------------------------

    def compare_commits(
        self,
        repository_id: UUID | str,
        old_commit_sha: str,
        new_commit_sha: str,
        agent_type: str = "bug",
    ) -> dict:

        if not old_commit_sha or not new_commit_sha:
            raise AgentMemoryError(
                "Both commit SHAs are required."
            )

        if old_commit_sha == new_commit_sha:
            raise AgentMemoryError(
                "Cannot compare a commit with itself."
            )

        old_records = self.get_findings_by_commit(
            repository_id=repository_id,
            commit_sha=old_commit_sha,
            agent_type=agent_type,
        )

        new_records = self.get_findings_by_commit(
            repository_id=repository_id,
            commit_sha=new_commit_sha,
            agent_type=agent_type,
        )

        if not old_records:
            raise AgentMemoryError(
                "No previous analysis exists for the old commit."
            )

        if not new_records:
            raise AgentMemoryError(
                "No analysis exists for the new commit."
            )

        def extract_latest_findings(
            records: list[dict],
        ) -> list[dict]:

            latest_record = records[0]
            analysis = latest_record.get("findings")

            if not isinstance(analysis, dict):
                return []

            extracted = []

            for finding in analysis.get("findings", []):

                if not isinstance(finding, dict):
                    continue

                item = dict(finding)

                item["commit_sha"] = latest_record["commit_sha"]
                item["snapshot_id"] = latest_record["snapshot_id"]
                item["agent_type"] = latest_record["agent_type"]

                item["confidence_assessment"] = (
                    self._confidence_assessment(item)
                )

                extracted.append(item)

            return extracted

        old_findings = extract_latest_findings(old_records)
        new_findings = extract_latest_findings(new_records)

        old_findings, old_duplicates = (
            self._deduplicate_findings(old_findings)
        )
        new_findings, new_duplicates = (
            self._deduplicate_findings(new_findings)
        )

        MATCH_THRESHOLD = 0.68
        POSSIBLE_THRESHOLD = 0.45

        candidates = []

        for old_index, old_finding in enumerate(old_findings):

            for new_index, new_finding in enumerate(new_findings):

                score = self._finding_similarity(
                    old_finding,
                    new_finding,
                )

                if score >= POSSIBLE_THRESHOLD:
                    candidates.append({
                        "old_index": old_index,
                        "new_index": new_index,
                        "score": score,
                    })

        candidates.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

        matched_old = set()
        matched_new = set()

        recurring = []
        unchanged = []
        possible_matches = []

        for candidate in candidates:

            score = candidate["score"]

            if score < MATCH_THRESHOLD:
                continue

            old_index = candidate["old_index"]
            new_index = candidate["new_index"]

            if (
                old_index in matched_old
                or new_index in matched_new
            ):
                continue

            old_finding = old_findings[old_index]
            new_finding = new_findings[new_index]

            matched_old.add(old_index)
            matched_new.add(new_index)

            title_similarity = self._text_similarity(
                old_finding.get("title", ""),
                new_finding.get("title", ""),
            )

            description_similarity = self._text_similarity(
                old_finding.get("description", ""),
                new_finding.get("description", ""),
            )

            pair = {
                "old": old_finding,
                "new": new_finding,
                "similarity": score,
                "match_confidence": (
                    "high" if score >= 0.85 else "medium"
                ),
            }

            if (
                title_similarity >= 0.90
                and description_similarity >= 0.90
            ):
                unchanged.append(pair)
            else:
                recurring.append(pair)

        for candidate in candidates:

            score = candidate["score"]

            if not (
                POSSIBLE_THRESHOLD
                <= score < MATCH_THRESHOLD
            ):
                continue

            old_index = candidate["old_index"]
            new_index = candidate["new_index"]

            if (
                old_index in matched_old
                or new_index in matched_new
            ):
                continue

            matched_old.add(old_index)
            matched_new.add(new_index)

            possible_matches.append({
                "old": old_findings[old_index],
                "new": new_findings[new_index],
                "similarity": score,
                "match_confidence": "low",
                "requires_review": True,
            })

        new_items = [
            finding
            for index, finding in enumerate(new_findings)
            if index not in matched_new
        ]

        not_detected = [
            {
                **finding,
                "resolution_status": "unverified",
                "resolution_confirmed": False,
                "reason": (
                    "Not detected in the newer analysis. "
                    "Source-level verification is required."
                ),
            }
            for index, finding in enumerate(old_findings)
            if index not in matched_old
        ]

        comparison = {
            "new": new_items,
            "recurring": recurring,
            "unchanged": unchanged,
            "not_detected": not_detected,
            "potentially_resolved": not_detected,
            "resolved": [],
            "possible_matches": possible_matches,
        }

        summary = {
            "new": len(new_items),
            "recurring": len(recurring),
            "unchanged": len(unchanged),
            "not_detected": len(not_detected),
            "potentially_resolved": len(not_detected),
            "resolved": 0,
            "possible_matches": len(possible_matches),
        }

        return {
            "success": True,
            "repository_id": str(repository_id),
            "agent_type": agent_type,
            "old_commit_sha": old_commit_sha,
            "new_commit_sha": new_commit_sha,
            "comparison": comparison,
            "summary": summary,
            "deduplication": {
                "old_duplicates_removed": old_duplicates,
                "new_duplicates_removed": new_duplicates,
            },
            "resolution_policy": {
                "automatic_resolution_enabled": False,
                "explanation": (
                    "Absence from a newer analysis is not proof "
                    "that a defect has been fixed."
                ),
            },
        }

    # ---------------------------------------------------------
    # 11. RETRIEVE COMPLETE REPOSITORY HISTORY
    # ---------------------------------------------------------

    def get_repository_history(
        self,
        repository_id: UUID | str,
        agent_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:

        records = self.get_findings(
            repository_id=repository_id,
            agent_type=agent_type,
            limit=limit,
            offset=offset,
        )

        commits = {}

        for record in records:

            commit_sha = record["commit_sha"]

            if commit_sha not in commits:
                commits[commit_sha] = {
                    "commit_sha": commit_sha,
                    "snapshot_id": record["snapshot_id"],
                    "latest_analysis_at": record["created_at"],
                    "findings": [],
                }

            commits[commit_sha]["findings"].append(record)

        return {
            "repository_id": str(repository_id),
            "agent_type": agent_type,
            "limit": limit,
            "offset": offset,
            "returned_records": len(records),
            "commits": list(commits.values()),
        }
