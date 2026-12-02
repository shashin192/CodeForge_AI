
import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.prompt.prompts import get_prompt
from app.schemas.security_findings import SecurityAnalysisResult
from app.services.agent_memory_service import AgentMemoryService
from app.services.llm_service import LLMService
from app.services.repository_context_service import RepositoryContextService


logger = logging.getLogger(__name__)


class SecurityAgentError(Exception):
    """Controlled Security Agent failure."""


class SecurityAgent:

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
    # JSON RESPONSE PARSING
    # ---------------------------------------------------------

    @staticmethod
    def _extract_json(response: Any) -> dict:

        if isinstance(response, dict):
            return response

        if not isinstance(response, str):
            raise SecurityAgentError(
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
                raise SecurityAgentError(
                    "LLM returned invalid JSON."
                )

            try:
                data = json.loads(cleaned[start:end + 1])

            except json.JSONDecodeError as exc:
                raise SecurityAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        if not isinstance(data, dict):
            raise SecurityAgentError(
                "LLM response must be a JSON object."
            )

        return data

    # ---------------------------------------------------------
    # PATH NORMALIZATION
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_path(path: str) -> str:

        if not isinstance(path, str):
            return ""

        path = path.replace("\\", "/").strip()

        while path.startswith("./"):
            path = path[2:]

        return path

    # ---------------------------------------------------------
    # STRICT SOURCE EVIDENCE VERIFICATION
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_code(code: str) -> str:
        return " ".join(code.split())

    @classmethod
    def _verify_code_evidence(
        cls,
        snippet: str,
        source: str,
        expected_line: int | None = None,
    ) -> bool:
        """
        Verify exact normalized source evidence.

        Whitespace differences are allowed.
        Fabricated tokens and partial token matches are rejected.

        When expected_line is supplied, the evidence must begin
        on that exact source line.
        """

        if not isinstance(snippet, str):
            return False

        if not isinstance(source, str):
            return False

        snippet = snippet.strip()

        if not snippet or not source:
            return False

        normalized_snippet = cls._normalize_code(snippet)

        if not normalized_snippet:
            return False

        if expected_line is not None:
            if expected_line < 1:
                return False

            lines = source.splitlines()

            if expected_line > len(lines):
                return False

            # The supplied evidence must start on expected_line.
            # Check enough following lines to cover multiline snippets.
            snippet_line_count = max(
                1,
                len(snippet.splitlines()),
            )

            end_line = min(
                len(lines),
                expected_line + snippet_line_count + 1,
            )

            candidate = "\n".join(
                lines[expected_line - 1:end_line]
            )

            return (
                cls._normalize_code(candidate).startswith(
                    normalized_snippet
                )
            )

        normalized_source = cls._normalize_code(source)

        return normalized_snippet in normalized_source

    # ---------------------------------------------------------
    # EVIDENCE VALIDATION
    # ---------------------------------------------------------

    def _validate_evidence(
        self,
        result: SecurityAnalysisResult,
        source_files: list[dict],
    ) -> tuple[SecurityAnalysisResult, dict]:

        source_map: dict[str, str] = {}

        for item in source_files:

            path = item.get("path")
            content = item.get("content")

            if not isinstance(path, str):
                continue

            if not isinstance(content, str):
                continue

            normalized_path = self._normalize_path(path)

            if normalized_path:
                source_map[normalized_path] = content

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
                    "One or more affected files were not retrieved."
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
            "rejection_reasons": rejection_reasons,
        }

        return result, report

    # ---------------------------------------------------------
    # PROMPT CONTEXT FORMATTING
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
            return "No historical Security Agent findings."

        return json.dumps(
            records,
            default=str,
            indent=2,
        )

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
                raise SecurityAgentError(
                    "A valid security analysis request is required."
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
            ):
                raise SecurityAgentError(
                    "The selected repository snapshot has an invalid commit SHA."
                )

            # -------------------------------------------------
            # A. REPOSITORY CONTEXT
            # -------------------------------------------------

            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=self.repository,
                snapshot=self.snapshot,
                agent_type="security",
                user_request=user_request,
                top_k=20,
                max_context_chars=20000,
            )

            source_files = context.get(
                "source_files",
                [],
            )

            if not source_files:
                raise SecurityAgentError(
                    "No source files were retrieved for security analysis."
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
                        agent_type="security",
                    )
                )

            except Exception:

                logger.exception(
                    "Could not retrieve historical security findings."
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
                "security_agent_system"
            )

            user_prompt = get_prompt(
                "security_agent_user"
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

            analysis = SecurityAnalysisResult.model_validate(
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
                "agent_type": "security",
                "repository_id": repository_id,
                "snapshot_id": snapshot_id,
                "commit_sha": commit_sha,
                "source_files_count": len(source_files),
                "historical_records_used": len(
                    historical_findings
                ),
                "analysis": analysis.model_dump(),
                "evidence_validation": evidence_report,
                "retrieval": {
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
                },
            }

        except SecurityAgentError:

            logger.exception(
                "Security Agent failed during stage '%s'.",
                stage,
            )

            raise

        except ValidationError as exc:

            logger.exception(
                "Security Agent response validation failed."
            )

            raise SecurityAgentError(
                "Security Agent returned an invalid analysis structure."
            ) from exc

        except Exception as exc:

            logger.exception(
                "Security Agent failed during stage '%s'.",
                stage,
            )

            raise SecurityAgentError(
                f"Security Agent failed during {stage}."
            ) from exc
