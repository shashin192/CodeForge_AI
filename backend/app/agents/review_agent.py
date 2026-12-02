import json
import logging
from typing import Any

from pydantic import ValidationError

from app.agents.bug_agent import BugAgent
from app.prompt.prompts import get_prompt
from app.schemas.review_findings import ReviewAnalysisResult
from app.services.repository_context_service import RepositoryContextService
from app.services.llm_service import LLMService
from app.services.agent_memory_service import AgentMemoryService


logger = logging.getLogger(__name__)


class ReviewAgentError(Exception):
    """Raised when Review Agent analysis fails."""


class ReviewAgent:
    """
    Repository-aware code quality and review specialist.

    Analyzes maintainability, readability, performance,
    design, coding practices and documentation.
    """

    def __init__(self, db, github_client, llm_service=None):
        self.context_service = RepositoryContextService(
            db=db,
            github_client=github_client,
        )

        self.memory_service = AgentMemoryService(db)
        self.llm = llm_service or LLMService()

    @staticmethod
    def _extract_json(response: Any) -> dict:

        if isinstance(response, dict):
            data = response

        elif isinstance(response, str):
            try:
                data = json.loads(response.strip())

            except json.JSONDecodeError as exc:
                raise ReviewAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        else:
            raise ReviewAgentError(
                "Unsupported LLM response format."
            )

        if not isinstance(data, dict):
            raise ReviewAgentError(
                "Review response must be a JSON object."
            )

        return data

    @staticmethod
    def _format_source_files(files: list[dict]) -> str:

        sections = []

        for file in files:
            path = file.get("file_path", "unknown")
            content = file.get("content", "")

            if not isinstance(content, str):
                continue

            sections.append(
                f"FILE: {path}\n"
                f"CONTENT:\n{content}\n"
                f"{'=' * 60}"
            )

        return "\n\n".join(sections)

    @staticmethod
    def _format_repository_knowledge(context: dict) -> str:

        knowledge = context.get("repository_knowledge", {})

        if isinstance(knowledge, dict):
            return str(knowledge.get("context_text", ""))

        return str(knowledge)

    @staticmethod
    def _format_historical_findings(
        records: list[dict],
        current_commit_sha: str,
    ) -> str:

        history = []

        for record in records:

            if record.get("commit_sha") == current_commit_sha:
                continue

            analysis = record.get("findings", {})

            if not isinstance(analysis, dict):
                continue

            findings = analysis.get("findings", [])

            if not findings:
                continue

            history.append({
                "commit_sha": record.get("commit_sha"),
                "summary": record.get("summary"),
                "findings": findings,
            })

        if not history:
            return "No previous Review Agent findings are available."

        return json.dumps(
            history,
            indent=2,
            ensure_ascii=False,
            default=str,
        )[:12000]

    @classmethod
    def _validate_evidence(
        cls,
        result: ReviewAnalysisResult,
        source_files: list[dict],
    ) -> tuple[ReviewAnalysisResult, dict]:
        """
        Validate every review finding against retrieved source.

        Uses the existing Bug Agent source evidence matching
        implementation to keep evidence rules consistent.
        """

        source_map = {}
        ambiguous_paths = set()

        for source_file in source_files:

            if not isinstance(source_file, dict):
                continue

            path = source_file.get("file_path")
            content = source_file.get("content")

            if not isinstance(path, str):
                continue

            if not isinstance(content, str):
                continue

            normalized = BugAgent._normalize_path(path)

            if not normalized:
                continue

            if normalized in source_map:
                ambiguous_paths.add(normalized)
                continue

            source_map[normalized] = content

        accepted = []
        rejected = []

        for finding in result.findings:

            errors = []

            for path in finding.affected_files:

                normalized = BugAgent._normalize_path(path)

                if normalized in ambiguous_paths:
                    errors.append(
                        f"Ambiguous source path: {path}"
                    )

                elif normalized not in source_map:
                    errors.append(
                        f"Affected file was not retrieved: {path}"
                    )

            if not finding.evidence:
                errors.append(
                    "Finding has no supporting code evidence."
                )

            for evidence in finding.evidence:

                normalized = BugAgent._normalize_path(
                    evidence.file_path
                )

                if normalized in ambiguous_paths:
                    errors.append(
                        f"Ambiguous evidence path: {evidence.file_path}"
                    )
                    continue

                content = source_map.get(normalized)

                if content is None:
                    errors.append(
                        f"Evidence file was not retrieved: "
                        f"{evidence.file_path}"
                    )
                    continue

                valid, reason = BugAgent._verify_code_evidence(
                    content=content,
                    code_snippet=evidence.code_snippet,
                    expected_line=evidence.line_number,
                )

                if not valid:
                    errors.append(
                        f"{evidence.file_path}: {reason}"
                    )

            if errors:
                rejected.append({
                    "title": finding.title,
                    "reasons": errors,
                })
            else:
                accepted.append(finding)

        validated_data = result.model_dump()

        validated_data["findings"] = [
            finding.model_dump()
            for finding in accepted
        ]

        limitations = list(
            validated_data.get("limitations") or []
        )

        if rejected:
            limitations.append(
                f"Evidence validation rejected {len(rejected)} "
                f"of {len(result.findings)} review findings."
            )

        validated_data["limitations"] = limitations

        validated_result = ReviewAnalysisResult.model_validate(
            validated_data
        )

        report = {
            "success": len(rejected) == 0,
            "total_findings": len(result.findings),
            "validated_findings": len(accepted),
            "rejected_findings": len(rejected),
            "rejections": rejected,
            "validated_source_files": len(source_map),
        }

        return validated_result, report

    async def analyze(
        self,
        repository,
        snapshot,
        user_request: str,
    ) -> dict:
        """Perform code quality analysis on a repository snapshot."""

        stage = "input_validation"

        try:
            if not user_request or not user_request.strip():
                raise ReviewAgentError(
                    "A code review request is required."
                )

            if not snapshot.commit_sha:
                raise ReviewAgentError(
                    "Snapshot does not contain a commit SHA."
                )

            # 1. Retrieve repository context.
            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=repository,
                snapshot=snapshot,
                query=user_request,
                agent_type="review",
                top_k=20,
                max_context_chars=20000,
            )

            if not context.get("success"):
                raise ReviewAgentError(
                    context.get(
                        "error",
                        "Repository context assembly failed.",
                    )
                )

            source_files = context.get("source_files", [])

            if not source_files:
                raise ReviewAgentError(
                    "No source files were retrieved for review."
                )

            # 2. Retrieve historical Review Agent memory.
            stage = "historical_memory"

            historical_records = []

            try:
                historical_records = (
                    self.memory_service.get_historical_findings(
                        repository_id=repository.id,
                        current_snapshot_id=snapshot.id,
                        agent_type="review",
                        limit=20,
                    )
                )

            except Exception:
                logger.exception(
                    "Review history unavailable. "
                    "Continuing without historical context."
                )

            # 3. Build centralized prompts.
            stage = "prompt_preparation"

            system_prompt = get_prompt(
                "review_agent_system"
            )

            user_prompt = get_prompt(
                "review_agent_user"
            ).format(
                user_request=user_request,
                repository_name=repository.full_name,
                commit_sha=snapshot.commit_sha,
                repository_knowledge=(
                    self._format_repository_knowledge(context)
                ),
                source_files=self._format_source_files(source_files),
                historical_findings=(
                    self._format_historical_findings(
                        historical_records,
                        snapshot.commit_sha,
                    )
                ),
            )

            # 4. Generate review analysis.
            stage = "llm_generation"

            response = await self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=4096,
                enable_thinking=False,
                response_format={"type": "json_object"},
            )

            # 5. Validate response.
            stage = "response_validation"

            result_data = self._extract_json(response)

            result = ReviewAnalysisResult.model_validate(
                result_data
            )

            # 6. Verify evidence.
            stage = "evidence_validation"

            result, evidence_validation = self._validate_evidence(
                result=result,
                source_files=source_files,
            )

            logger.info(
                "Review Agent evidence validation: "
                "%d accepted, %d rejected.",
                evidence_validation["validated_findings"],
                evidence_validation["rejected_findings"],
            )

            return {
                "success": True,
                "repository_id": str(repository.id),
                "snapshot_id": str(snapshot.id),
                "commit_sha": snapshot.commit_sha,
                "agent_type": "review",
                "source_file_count": len(source_files),
                "source_failures": context.get(
                    "source_failures", []
                ),
                "analysis": result.model_dump(),
                "historical_records_used": len(historical_records),
                "evidence_validation": evidence_validation,
            }

        except ReviewAgentError:
            logger.exception(
                "Review Agent failed during stage '%s'.",
                stage,
            )
            raise

        except ValidationError as exc:
            logger.exception(
                "Review response validation failed."
            )

            raise ReviewAgentError(
                f"Invalid Review Agent response: {exc}"
            ) from exc

        except Exception as exc:
            logger.exception(
                "Unexpected Review Agent failure during stage '%s'.",
                stage,
            )

            raise ReviewAgentError(
                f"Review Agent failed during {stage}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc