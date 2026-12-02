
import json
import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.repository_knowledge import RepositoryKnowledge

logger = logging.getLogger(__name__)


class RepositoryMemoryService:
    """
    Converts persisted repository snapshots into structured,
    versioned repository knowledge.
    """

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _as_list(value):
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            return [value]
        return []

    @staticmethod
    def _json_text(value):
        return json.dumps(value, indent=2, default=str)

    def _build_knowledge_records(self, repository, snapshot):
        records = []

        structure_data = snapshot.structure_json or {}
        manifests = self._as_list(snapshot.manifests_json)

        structural_analysis = self._as_list(
            structure_data.get("structural_analysis")
        )
        documentation = self._as_list(
            structure_data.get("documentation")
        )
        ai_candidates = self._as_list(
            structure_data.get("ai_candidates")
        )

        # 1. Repository overview
        records.append({
            "knowledge_type": "repository_overview",
            "title": f"Repository overview: {repository.full_name}",
            "content": (
                f"Repository: {repository.full_name}\n"
                f"Branch: {snapshot.branch_name}\n"
                f"Commit: {snapshot.commit_sha}\n"
                f"Total files: {snapshot.total_files}\n"
                f"Total directories: {snapshot.total_directories}\n"
                f"Summary: {snapshot.snapshot_summary or 'Not available'}"
            ),
            "source_paths": [],
            "evidence_json": {
                "total_files": snapshot.total_files,
                "total_directories": snapshot.total_directories,
                "branch": snapshot.branch_name,
            },
            "metadata_json": {
                "repository_id": str(repository.id),
                "snapshot_id": str(snapshot.id),
            },
        })

        # 2. Structural knowledge for analyzed source files
        for item in structural_analysis:
            file_path = item.get("file_path")
            analysis = item.get("analysis", {})
            structure = analysis.get("structure", {})
            statistics = structure.get("statistics", {})

            if not file_path:
                continue

            content = (
                f"File: {file_path}\n"
                f"Language: {analysis.get('language', 'unknown')}\n"
                f"Analysis status: {analysis.get('status', 'unknown')}\n"
                f"Functions: {statistics.get('function_count', 0)}\n"
                f"Classes: {statistics.get('class_count', 0)}\n"
                f"Imports: {statistics.get('import_count', 0)}\n"
                f"Exports: {statistics.get('export_count', 0)}\n"
                f"Variables: {statistics.get('variable_count', 0)}"
            )

            records.append({
                "knowledge_type": "file_structure",
                "title": f"Code structure: {file_path}",
                "content": content,
                "source_paths": [file_path],
                "evidence_json": analysis,
                "metadata_json": {
                    "language": analysis.get("language"),
                    "requires_ai_analysis": analysis.get(
                        "requires_ai_analysis", False
                    ),
                    "has_syntax_errors": structure.get(
                        "has_syntax_errors", False
                    ),
                },
            })

        # 3. Documentation references
        for item in documentation:
            file_path = item.get("file_path")

            if not file_path:
                continue

            records.append({
                "knowledge_type": "documentation_reference",
                "title": f"Documentation: {file_path}",
                "content": (
                    f"Documentation file: {file_path}\n"
                    f"Content length: {item.get('content_length', 0)}\n"
                    f"Status: {item.get('status', 'unknown')}"
                ),
                "source_paths": [file_path],
                "evidence_json": item,
                "metadata_json": {
                    "status": item.get("status"),
                },
            })

        # 4. Files awaiting semantic AI analysis
        for item in ai_candidates:
            file_path = item.get("file_path")

            if not file_path:
                continue

            records.append({
                "knowledge_type": "pending_analysis",
                "title": f"Pending semantic analysis: {file_path}",
                "content": (
                    f"File: {file_path}\n"
                    f"Language: {item.get('language', 'unknown')}\n"
                    "This file requires semantic AI analysis."
                ),
                "source_paths": [file_path],
                "evidence_json": item,
                "metadata_json": {
                    "status": item.get("status"),
                    "language": item.get("language"),
                },
            })

        # 5. Repository manifests
        for item in manifests:
            if isinstance(item, str):
                file_path = item
                manifest_data = {"file_path": item}
            elif isinstance(item, dict):
                file_path = item.get("file_path") or item.get("path")
                manifest_data = item
            else:
                continue

            if not file_path:
                continue

            records.append({
                "knowledge_type": "configuration",
                "title": f"Repository manifest: {file_path}",
                "content": (
                    f"Repository configuration or manifest: {file_path}\n"
                    f"Details: {self._json_text(manifest_data)}"
                ),
                "source_paths": [file_path],
                "evidence_json": manifest_data,
                "metadata_json": {},
            })

        return records

    def persist_snapshot_knowledge(self, repository, snapshot):
        """
        Idempotently creates knowledge records for one snapshot.

        Existing records belonging to this snapshot are replaced.
        Records belonging to older snapshots are preserved.
        """

        try:
            self.db.execute(
                delete(RepositoryKnowledge).where(
                    RepositoryKnowledge.snapshot_id == snapshot.id
                )
            )

            records = self._build_knowledge_records(
                repository,
                snapshot,
            )

            for item in records:
                knowledge = RepositoryKnowledge(
                    repository_id=repository.id,
                    snapshot_id=snapshot.id,
                    commit_sha=snapshot.commit_sha,
                    knowledge_type=item["knowledge_type"],
                    title=item["title"],
                    content=item["content"],
                    source_paths=item["source_paths"],
                    evidence_json=item["evidence_json"],
                    metadata_json=item["metadata_json"],
                )

                self.db.add(knowledge)

            self.db.flush()

            logger.info(
                "Persisted %s repository knowledge records for %s",
                len(records),
                repository.full_name,
            )

            return {
                "success": True,
                "repository_id": str(repository.id),
                "snapshot_id": str(snapshot.id),
                "commit_sha": snapshot.commit_sha,
                "knowledge_records_created": len(records),
            }

        except Exception:
            logger.exception("Failed to prepare repository knowledge")
            raise

    def get_snapshot_knowledge(self, repository_id, snapshot_id):
        statement = (
            select(RepositoryKnowledge)
            .where(
                RepositoryKnowledge.repository_id == repository_id,
                RepositoryKnowledge.snapshot_id == snapshot_id,
            )
            .order_by(
                RepositoryKnowledge.knowledge_type,
                RepositoryKnowledge.title,
            )
        )

        records = self.db.scalars(statement).all()

        return [
            {
                "id": str(item.id),
                "repository_id": str(item.repository_id),
                "snapshot_id": str(item.snapshot_id),
                "commit_sha": item.commit_sha,
                "knowledge_type": item.knowledge_type,
                "title": item.title,
                "content": item.content,
                "source_paths": item.source_paths,
                "evidence": item.evidence_json,
                "metadata": item.metadata_json,
                "confidence": item.confidence,
            }
            for item in records
        ]
