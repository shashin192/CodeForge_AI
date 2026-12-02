
from ast import pattern
import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.agents.bug_agent import BugAgent
from app.prompt.prompts import get_prompt
from app.schemas.sql_findings import SQLAnalysisResult
from app.services.agent_memory_service import AgentMemoryService
from app.services.llm_service import LLMService
from app.services.repository_context_service import RepositoryContextService


logger = logging.getLogger(__name__)


class SQLAgentError(Exception):
    """Controlled SQL Agent failure."""


class SQLAgent:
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

    @staticmethod
    def _extract_json(response: Any) -> dict:
        if isinstance(response, dict):
            return response

        if not isinstance(response, str):
            raise SQLAgentError("LLM returned an unsupported response type.")

        cleaned = response.strip()

        # Remove optional Markdown fences.
        cleaned = re.sub(
            r"^\s*```(?:json)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s*```\s*$", "", cleaned)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            # Recover a JSON object if the model added surrounding text.
            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start < 0 or end <= start:
                raise SQLAgentError("LLM returned invalid JSON.")

            try:
                data = json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError as exc:
                raise SQLAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        if not isinstance(data, dict):
            raise SQLAgentError("LLM response must be a JSON object.")

        return data

    @staticmethod
    def _normalize_path(path: str) -> str:
        return BugAgent._normalize_path(path)


    @staticmethod
    def _verify_code_evidence(
    snippet: str,
    source: str,
    expected_line: int | None = None,
    ) -> bool:
        """
    Strictly verify that the supplied evidence snippet
    exists in the retrieved source code.

    Allows whitespace and indentation variations but does
    not accept partial token matches or fabricated code.
    """

        if not isinstance(snippet, str) or not isinstance(source, str):
            return False

        snippet = snippet.strip()
        source = source.strip()

        if not snippet or not source:
            return False

    # Normalize whitespace while preserving all code tokens.
        normalized_snippet = " ".join(snippet.split())
        normalized_source = " ".join(source.split())

    # Escape every character so only whitespace can vary.
        pattern = re.escape(normalized_snippet)
        pattern = pattern.replace(r"\ ", r"\s+")

        if not re.search(pattern, normalized_source):
            return False

    # Validate the supplied line number when available.
        if expected_line is not None:
            lines = source.splitlines()

            if expected_line < 1 or expected_line > len(lines):
                return False

        return True

    def _validate_evidence(
        self,
        result: SQLAnalysisResult,
        source_files: list[dict],
    ) -> tuple[SQLAnalysisResult, dict]:
        source_map: dict[str, str] = {}

        for item in source_files:
            path = item.get("path")
            content = item.get("content")

            if not isinstance(path, str) or not isinstance(content, str):
                continue

            normalized = self._normalize_path(path)
            if normalized:
                source_map[normalized] = content

        accepted = []
        rejected = 0
        rejection_reasons = []

        for finding in result.findings:
            valid_evidence = []
            finding_reasons = []

            for evidence in finding.evidence:
                path = self._normalize_path(evidence.file_path)
                source = source_map.get(path)

                if source is None:
                    finding_reasons.append(
                        f"Evidence file was not retrieved: {evidence.file_path}"
                    )
                    continue

                if not evidence.code_snippet.strip():
                    finding_reasons.append(
                        f"Empty evidence snippet in {evidence.file_path}"
                    )
                    continue

                if not self._verify_code_evidence(
                    evidence.code_snippet,
                    source,
                    evidence.line_number,
                ):
                    finding_reasons.append(
                        f"Evidence snippet could not be verified in "
                        f"{evidence.file_path}"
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
                finding_reasons.append(
                    "Finding has no verifiable source evidence."
                )

            if affected_paths and not affected_paths.issubset(
                set(source_map)
            ):
                finding_reasons.append(
                    "One or more affected files were not retrieved."
                )

            if affected_paths and not affected_paths.issubset(
                evidence_paths
            ):
                finding_reasons.append(
                    "Evidence does not cover every affected file."
                )

            if finding_reasons:
                rejected += 1
                rejection_reasons.extend(finding_reasons)
                continue

            finding.evidence = valid_evidence
            accepted.append(finding)

        result.findings = accepted

        if rejected:
            result.limitations.append(
                f"{rejected} finding(s) were rejected because their "
                "source evidence could not be verified."
            )

        report = {
            "total_findings": len(accepted) + rejected,
            "accepted_findings": len(accepted),
            "rejected_findings": rejected,
            "evidence_validation_passed": rejected == 0,
            "rejection_reasons": rejection_reasons,
        }

        return result, report

    @staticmethod
    def _format_source_files(source_files: list[dict]) -> str:
        sections = []

        for item in source_files:
            path = item.get("path", "unknown")
            content = item.get("content", "")

            sections.append(
                f"\n--- FILE: {path} ---\n{content}\n"
            )

        return "\n".join(sections) or "No source files available."

    @staticmethod
    def _format_knowledge(context: dict) -> str:
        records = context.get("context_records", [])
        sections = []

        for record in records:
            if isinstance(record, dict):
                title = record.get("title", "")
                content = record.get("content", "")
                sections.append(f"{title}\n{content}")

        return "\n\n".join(sections) or "No additional repository knowledge."

    @staticmethod
    def _format_historical_findings(records: list[dict]) -> str:
        if not records:
            return "No historical SQL Agent findings."

        return json.dumps(records, default=str, indent=2)

    async def analyze(
        self,
        user_request: str,
    ) -> dict:
        stage = "initialization"

        try:
            if not isinstance(user_request, str) or not user_request.strip():
                raise SQLAgentError("A valid analysis request is required.")

            repository_id = str(self.repository.id)
            snapshot_id = str(self.snapshot.id)
            commit_sha = self.snapshot.commit_sha

            if not commit_sha or len(commit_sha) != 40:
                raise SQLAgentError(
                    "The selected repository snapshot has an invalid commit SHA."
                )

            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=self.repository,
                snapshot=self.snapshot,
                agent_type="sql",
                user_request=user_request,
                top_k=20,
                max_context_chars=20000,
            )

            source_files = context.get("source_files", [])

            if not source_files:
                raise SQLAgentError(
                    "No source files were retrieved for SQL analysis."
                )

            stage = "historical_memory"

            historical_findings = []

            try:
                historical_findings = self.memory_service.get_historical_findings(
                    repository_id=repository_id,
                    snapshot_id=snapshot_id,
                    agent_type="sql",
                )
            except Exception:
                logger.exception(
                    "Could not retrieve historical SQL findings."
                )

            stage = "prompt_construction"

            repository_context = self._format_knowledge(context)
            formatted_source = self._format_source_files(source_files)
            formatted_history = self._format_historical_findings(
                historical_findings
            )

            system_prompt = get_prompt("sql_agent_system")
            user_prompt = get_prompt("sql_agent_user").format(
                user_request=user_request,
                repository_context=repository_context,
                source_files=formatted_source,
                historical_findings=formatted_history,
            )

            stage = "llm_analysis"

            response = await self.llm_service.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=4096,
                enable_thinking=False,
                response_format={"type": "json_object"},
            )

            stage = "response_validation"

            result_data = self._extract_json(response)
            analysis = SQLAnalysisResult.model_validate(result_data)

            stage = "evidence_validation"

            analysis, evidence_report = self._validate_evidence(
                analysis,
                source_files,
            )

            return {
                "success": True,
                "agent_type": "sql",
                "repository_id": repository_id,
                "snapshot_id": snapshot_id,
                "commit_sha": commit_sha,
                "source_files_count": len(source_files),
                "historical_records_used": len(historical_findings),
                "analysis": analysis.model_dump(),
                "evidence_validation": evidence_report,
                "retrieval": {
                    "retrieval_method": context.get("retrieval_method"),
                    "source_paths": context.get("source_paths", []),
                    "source_failures": context.get("source_failures", []),
                },
            }

        except SQLAgentError:
            logger.exception("SQL Agent failed during stage '%s'.", stage)
            raise

        except ValidationError as exc:
            logger.exception("SQL Agent response validation failed.")
            raise SQLAgentError(
                "SQL Agent returned an invalid analysis structure."
            ) from exc

        except Exception as exc:
            logger.exception("SQL Agent failed during stage '%s'.", stage)
            raise SQLAgentError(
                f"SQL Agent failed during {stage}."
            ) from exc
