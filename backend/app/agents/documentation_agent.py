
import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.prompt.prompts import get_prompt
from app.schemas.documentation_findings import (
    DocumentationAnalysisResult,
)
from app.services.agent_memory_service import AgentMemoryService
from app.services.llm_service import LLMService
from app.services.repository_context_service import RepositoryContextService


logger = logging.getLogger(__name__)


class DocumentationAgentError(Exception):
    """Controlled Documentation Agent failure."""


class DocumentationAgent:

    def __init__(
        self,
        db: Any,
        github_client: Any,
        repository: Any,
        snapshot: Any,
        llm_service: LLMService,
    ):
        self.db = db
        self.github_client = github_client
        self.repository = repository
        self.snapshot = snapshot
        self.llm_service = llm_service

        self.context_service = RepositoryContextService(
            db=db,
            github_client=github_client,
        )

        self.memory_service = AgentMemoryService(db)

    # ---------------------------------------------------------
    # JSON PARSING
    # ---------------------------------------------------------

    @staticmethod
    def _extract_json(response: Any) -> dict:

        if isinstance(response, dict):
            return response

        if not isinstance(response, str):
            raise DocumentationAgentError(
                "LLM returned an unsupported response type."
            )

        cleaned = response.strip()

        cleaned = re.sub(
            r"^\s*```(?:json)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        cleaned = re.sub(
            r"\s*```\s*$",
            "",
            cleaned,
        )

        try:
            data = json.loads(cleaned)

        except json.JSONDecodeError:

            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start < 0 or end <= start:
                raise DocumentationAgentError(
                    "LLM returned invalid JSON."
                )

            try:
                data = json.loads(
                    cleaned[start:end + 1]
                )

            except json.JSONDecodeError as exc:
                raise DocumentationAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        if not isinstance(data, dict):
            raise DocumentationAgentError(
                "LLM response must be a JSON object."
            )

        return data

    # ---------------------------------------------------------
    # PATH AND CODE NORMALIZATION
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_path(path: str) -> str:

        if not isinstance(path, str):
            return ""

        path = path.replace("\\", "/").strip()

        while path.startswith("./"):
            path = path[2:]

        return path

    @staticmethod
    def _normalize_code(code: str) -> str:
        return " ".join(code.split())

    # ---------------------------------------------------------
    # EVIDENCE VERIFICATION
    # ---------------------------------------------------------

    @classmethod
    def _verify_code_evidence(
        cls,
        snippet: str,
        source: str,
        expected_line: int | None = None,
    ) -> bool:
        """
        Verify evidence against retrieved repository source.

        Allows whitespace and indentation differences.
        When a line number is supplied, verifies that the
        snippet begins at that source line.
        """

        if not isinstance(snippet, str):
            return False

        if not isinstance(source, str):
            return False

        snippet = snippet.strip()

        if not snippet or not source:
            return False

        normalized_snippet = cls._normalize_code(
            snippet
        )

        if expected_line is not None:

            if expected_line < 1:
                return False

            lines = source.splitlines()

            if expected_line > len(lines):
                return False

            snippet_line_count = max(
                1,
                len(snippet.splitlines()),
            )

            end_line = min(
                len(lines),
                expected_line + snippet_line_count + 1,
            )

            candidate_lines = [
                lines[expected_line - 1].lstrip(),
                *lines[expected_line:end_line],
            ]

            candidate = "\n".join(
                candidate_lines
            )

            return cls._normalize_code(
                candidate
            ).startswith(
                normalized_snippet
            )

        return (
            normalized_snippet
            in cls._normalize_code(source)
        )

    # ---------------------------------------------------------
    # EVIDENCE VALIDATION
    # ---------------------------------------------------------

    def _validate_evidence(
        self,
        result: DocumentationAnalysisResult,
        source_files: list[dict],
    ) -> tuple[DocumentationAnalysisResult, dict]:

        source_map = {}
        duplicate_paths = set()

        for item in source_files:

            path = item.get("path")
            content = item.get("content")

            if not isinstance(path, str):
                continue

            if not isinstance(content, str):
                continue

            normalized_path = self._normalize_path(
                path
            )

            if not normalized_path:
                continue

            # Do not silently overwrite duplicate paths.
            if normalized_path in source_map:
                duplicate_paths.add(normalized_path)
                continue

            source_map[normalized_path] = content

        # Remove ambiguous paths from evidence verification.
        for path in duplicate_paths:
            source_map.pop(path, None)

        accepted_findings = []
        rejected_findings = 0
        rejection_reasons = []

        for finding in result.findings:

            valid_evidence = []
            finding_errors = []

            for evidence in finding.evidence:

                path = self._normalize_path(
                    evidence.file_path
                )

                if path in duplicate_paths:

                    finding_errors.append(
                        f"Evidence path is ambiguous: {path}"
                    )

                    continue

                source = source_map.get(path)

                if source is None:

                    finding_errors.append(
                        f"Evidence source was not retrieved: {path}"
                    )

                    continue

                if not self._verify_code_evidence(
                    snippet=evidence.code_snippet,
                    source=source,
                    expected_line=evidence.line_number,
                ):

                    finding_errors.append(
                        f"Evidence could not be verified: {path}"
                    )

                    continue

                valid_evidence.append(evidence)

            affected_paths = {
                self._normalize_path(path)
                for path in finding.affected_files
            }

            affected_paths.discard("")

            evidence_paths = {
                self._normalize_path(item.file_path)
                for item in valid_evidence
            }

            if not valid_evidence:

                finding_errors.append(
                    "Finding has no verifiable source evidence."
                )

            if affected_paths and not affected_paths.issubset(
                set(source_map)
            ):

                finding_errors.append(
                    "One or more affected files were not retrieved "
                    "or have ambiguous source paths."
                )

            if affected_paths and not affected_paths.issubset(
                evidence_paths
            ):

                finding_errors.append(
                    "Evidence does not cover every affected file."
                )

            if finding_errors:

                rejected_findings += 1

                rejection_reasons.extend(
                    finding_errors
                )

                continue

            finding.evidence = valid_evidence

            accepted_findings.append(finding)

        result.findings = accepted_findings

        if rejected_findings:

            result.limitations.append(
                f"{rejected_findings} finding(s) were rejected "
                "because source evidence could not be verified."
            )

        report = {
            "total_findings": (
                len(accepted_findings) + rejected_findings
            ),
            "accepted_findings": len(accepted_findings),
            "rejected_findings": rejected_findings,
            "evidence_validation_passed": (
                rejected_findings == 0
            ),
            "ambiguous_source_paths": sorted(
                duplicate_paths
            ),
            "rejection_reasons": rejection_reasons,
        }

        return result, report

    # ---------------------------------------------------------
    # CONTEXT FORMATTING
    # ---------------------------------------------------------

    @staticmethod
    def _format_source_files(
        source_files: list[dict],
    ) -> str:

        sections = []

        for item in source_files:

            path = item.get("path", "unknown")
            content = item.get("content", "")

            sections.append(
                f"\n--- FILE: {path} ---\n"
                f"{content}\n"
            )

        return "\n".join(sections) or (
            "No source files available."
        )

    @staticmethod
    def _format_knowledge(context: dict) -> str:

        records = context.get(
            "context_records",
            [],
        )

        sections = []

        for record in records:

            if not isinstance(record, dict):
                continue

            title = record.get("title", "")
            content = record.get("content", "")

            sections.append(
                f"{title}\n{content}"
            )

        return "\n\n".join(sections) or (
            "No additional repository knowledge."
        )

    @staticmethod
    def _format_historical_findings(
        records: list[dict],
    ) -> str:

        if not records:
            return "No historical Documentation Agent findings."

        return json.dumps(
            records,
            default=str,
            indent=2,
        )

    # ---------------------------------------------------------
    # DOCUMENTATION RETRIEVAL METADATA
    # ---------------------------------------------------------

    @staticmethod
    def _format_retrieval_metadata(
        context: dict,
    ) -> dict:

        documentation_retrieval = context.get(
            "documentation_retrieval",
            {},
        )

        if not isinstance(documentation_retrieval, dict):
            documentation_retrieval = {}

        return {
            "retrieval_strategy": context.get(
                "retrieval_strategy",
                "documentation",
            ),
            "retrieval_method": context.get(
                "retrieval_method"
            ),
            "source_paths": context.get(
                "source_paths",
                [],
            ),
            "source_failures": context.get(
                "source_failures",
                [],
            ),
            "documentation_retrieval": {
                "discovery_complete": documentation_retrieval.get(
                    "discovery_complete",
                    False,
                ),
                "tree_commit_sha": documentation_retrieval.get(
                    "tree_commit_sha"
                ),
                "documentation_paths": documentation_retrieval.get(
                    "documentation_paths",
                    [],
                ),
                "retrieved_documentation_paths": (
                    documentation_retrieval.get(
                        "retrieved_documentation_paths",
                        [],
                    )
                ),
                "failed_documentation_paths": (
                    documentation_retrieval.get(
                        "failed_documentation_paths",
                        [],
                    )
                ),
                "skipped_paths": documentation_retrieval.get(
                    "skipped_paths",
                    [],
                ),
                "root_readme": documentation_retrieval.get(
                    "root_readme",
                    {},
                ),
            },
        }

    # ---------------------------------------------------------
    # MAIN ANALYSIS
    # ---------------------------------------------------------

    async def analyze(
        self,
        user_request: str,
    ) -> dict:

        stage = "initialization"

        try:

            if (
                not isinstance(user_request, str)
                or not user_request.strip()
            ):

                raise DocumentationAgentError(
                    "A valid documentation analysis request is required."
                )

            repository_id = str(
                self.repository.id
            )

            snapshot_id = str(
                self.snapshot.id
            )

            commit_sha = self.snapshot.commit_sha

            if (
                not isinstance(commit_sha, str)
                or len(commit_sha) != 40
                or not re.fullmatch(
                    r"[0-9a-fA-F]{40}",
                    commit_sha,
                )
            ):

                raise DocumentationAgentError(
                    "The selected repository snapshot has an invalid commit SHA."
                )

            # -------------------------------------------------
            # A. REPOSITORY CONTEXT
            # -------------------------------------------------

            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=self.repository,
                snapshot=self.snapshot,
                query=user_request,
                agent_type="documentation",
                top_k=20,
                max_context_chars=20000,
                retrieval_strategy="documentation",
            )

            source_files = context.get(
                "source_files",
                [],
            )

            if not isinstance(source_files, list) or not source_files:

                raise DocumentationAgentError(
                    "No source files were retrieved for documentation analysis."
                )

            # -------------------------------------------------
            # B. HISTORICAL MEMORY
            # -------------------------------------------------

            stage = "historical_memory"

            historical_findings = []

            try:

                historical_findings = (
                    self.memory_service.get_historical_findings(
                        repository_id=repository_id,
                        snapshot_id=snapshot_id,
                        agent_type="documentation",
                    )
                )

                if not isinstance(historical_findings, list):
                    historical_findings = []

            except Exception:

                logger.exception(
                    "Could not retrieve historical documentation findings."
                )

            # -------------------------------------------------
            # C. PROMPT CONSTRUCTION
            # -------------------------------------------------

            stage = "prompt_construction"

            repository_context = self._format_knowledge(
                context
            )

            formatted_source = self._format_source_files(
                source_files
            )

            formatted_history = self._format_historical_findings(
                historical_findings
            )

            system_prompt = get_prompt(
                "documentation_agent_system"
            )

            user_prompt = get_prompt(
                "documentation_agent_user"
            ).format(
                user_request=user_request,
                repository_context=repository_context,
                source_files=formatted_source,
                historical_findings=formatted_history,
            )

            # -------------------------------------------------
            # D. LLM ANALYSIS
            # -------------------------------------------------

            stage = "llm_analysis"

            response = await self.llm_service.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=4096,
                enable_thinking=False,
                response_format={
                    "type": "json_object"
                },
            )

            # -------------------------------------------------
            # E. RESPONSE VALIDATION
            # -------------------------------------------------

            stage = "response_validation"

            result_data = self._extract_json(
                response
            )

            analysis = DocumentationAnalysisResult.model_validate(
                result_data
            )

            # -------------------------------------------------
            # F. SOURCE EVIDENCE VALIDATION
            # -------------------------------------------------

            stage = "evidence_validation"

            analysis, evidence_report = (
                self._validate_evidence(
                    analysis,
                    source_files,
                )
            )

            # -------------------------------------------------
            # G. FINAL RESULT
            # -------------------------------------------------

            return {
                "success": True,
                "agent_type": "documentation",
                "repository_id": repository_id,
                "snapshot_id": snapshot_id,
                "commit_sha": commit_sha,
                "source_files_count": len(source_files),
                "historical_records_used": len(
                    historical_findings
                ),
                "analysis": analysis.model_dump(),
                "evidence_validation": evidence_report,
                "retrieval": self._format_retrieval_metadata(
                    context
                ),
            }

        except DocumentationAgentError:

            logger.exception(
                "Documentation Agent failed during stage '%s'.",
                stage,
            )

            raise

        except ValidationError as exc:

            logger.exception(
                "Documentation Agent response validation failed."
            )

            raise DocumentationAgentError(
                "Documentation Agent returned an invalid analysis structure."
            ) from exc

        except Exception as exc:

            logger.exception(
                "Documentation Agent failed during stage '%s'.",
                stage,
            )

            raise DocumentationAgentError(
                f"Documentation Agent failed during {stage}."
            ) from exc
