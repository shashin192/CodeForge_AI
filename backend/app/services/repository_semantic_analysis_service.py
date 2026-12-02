
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.github.client import GitHubClient, GitHubAPIError
from app.models.repository import Repository
from app.models.repository_snapshot import RepositorySnapshot
from app.models.repository_knowledge import RepositoryKnowledge
from app.analyzers.semantic_analyzer import (
    SemanticAnalyzer,
    SemanticAnalysisError,
)

logger = logging.getLogger("codeforge.repository_semantic_analysis")

class RepositorySemanticAnalysisService:
    """
    Analyses pending files using Nemotron and persists their
    semantic knowledge against an existing repository snapshot.

    Each successful analysis transforms its pending record into
    a completed file_semantic_analysis record.
    """

    def __init__(
        self,
        db: Session,
        analyzer: SemanticAnalyzer | None = None,
    ):
        self.db = db
        self.analyzer = analyzer or SemanticAnalyzer()

    async def analyze_pending_files(
        self,
        repository: Repository,
        snapshot: RepositorySnapshot,
        github: GitHubClient,
    ) -> dict:

        if repository.id != snapshot.repository_id:
            raise ValueError(
                "Snapshot does not belong to the supplied repository."
            )

        if not snapshot.commit_sha:
            raise ValueError("Snapshot commit SHA is missing.")

        owner, repo_name = repository.full_name.split("/", 1)

        pending_records = self.db.scalars(
            select(RepositoryKnowledge).where(
                RepositoryKnowledge.repository_id == repository.id,
                RepositoryKnowledge.snapshot_id == snapshot.id,
                RepositoryKnowledge.knowledge_type == "pending_analysis",
            ).order_by(RepositoryKnowledge.created_at.asc())
        ).all()

        results = []
        failures = []

        for record in pending_records:

            source_paths = record.source_paths or []

            if not source_paths:
                failures.append({
                    "record_id": str(record.id),
                    "error": "No source file path found.",
                })
                continue

            file_path = source_paths[0]

            evidence = record.evidence_json or {}
            language = evidence.get(
                "language",
                (record.metadata_json or {}).get("language", "Unknown"),
            )

            try:
                logger.info(
                    "Fetching %s at commit %s",
                    file_path,
                    snapshot.commit_sha,
                )

                source_code = await github.get_file_content(
                    owner=owner,
                    repo=repo_name,
                    path=file_path,
                    ref=snapshot.commit_sha,
                )

                if not source_code.strip():
                    raise SemanticAnalysisError(
                        f"Source file is empty: {file_path}"
                    )

                structural_evidence = json.dumps(
                    evidence,
                    indent=2,
                    ensure_ascii=False,
                )

                analysis = await self.analyzer.analyze_source(
                    file_path=file_path,
                    language=language,
                    source_code=source_code,
                    structural_evidence=structural_evidence,
                )

                analysis_data = analysis.model_dump(mode="json")

                # Transform the existing pending record.
                record.knowledge_type = "file_semantic_analysis"
                record.title = f"Semantic analysis: {file_path}"
                record.content = (
                    f"Purpose: {analysis.purpose}\n\n"
                    f"Summary: {analysis.summary}\n\n"
                    "Responsibilities:\n"
                    + "\n".join(
                        f"- {item}"
                        for item in analysis.responsibilities
                    )
                )
                record.evidence_json = analysis_data
                record.confidence = analysis.confidence

                record.metadata_json = {
                    **(record.metadata_json or {}),
                    "status": "completed",
                    "analysis_method": "nvidia_nemotron",
                    "model": self.analyzer.llm.model,
                }

                self.db.commit()

                results.append({
                    "file_path": file_path,
                    "status": "completed",
                    "confidence": analysis.confidence,
                })

                logger.info(
                    "Semantic analysis persisted for %s",
                    file_path,
                )

            except Exception as exc:
                self.db.rollback()

                logger.exception(
                    "Semantic analysis failed for %s",
                    file_path,
                )

                failures.append({
                    "file_path": file_path,
                    "error": str(exc),
                })

        return {
            "success": len(failures) == 0,
            "repository": repository.full_name,
            "snapshot_id": str(snapshot.id),
            "commit_sha": snapshot.commit_sha,
            "total_pending": len(pending_records),
            "completed": len(results),
            "failed": len(failures),
            "results": results,
            "failures": failures,
        }