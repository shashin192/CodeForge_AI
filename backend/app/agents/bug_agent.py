
import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.prompt.prompts import get_prompt
from app.schemas.agent_findings import BugAnalysisResult
from app.services.repository_context_service import RepositoryContextService
from app.services.llm_service import LLMService
from app.services.agent_memory_service import AgentMemoryService


logger = logging.getLogger(__name__)


class BugAgentError(Exception):
    """Raised when Bug Agent analysis fails."""


class BugAgent:
    """
    Repository-aware Bug Analysis Specialist.

    Retrieves repository context, fetches source files from an exact
    repository snapshot, incorporates historical findings, analyzes
    the code using the configured LLM, and validates the response.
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
        """Extract a JSON object from the LLM response."""

        if isinstance(response, dict):
            data = response

        elif isinstance(response, str):
            cleaned = response.strip()

            cleaned = re.sub(
                r"^```(?:json)?\s*|\s*```$",
                "",
                cleaned,
                flags=re.IGNORECASE,
            ).strip()

            try:
                data = json.loads(cleaned)

            except json.JSONDecodeError as exc:
                raise BugAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        else:
            raise BugAgentError(
                "Unsupported LLM response format."
            )

        if not isinstance(data, dict):
            raise BugAgentError(
                "Bug analysis response must be a JSON object."
            )

        return data

    @staticmethod
    def _format_repository_knowledge(context: dict) -> str:
        """Format retrieved repository knowledge."""

        knowledge = context.get("repository_knowledge", {})

        if isinstance(knowledge, dict):
            return str(knowledge.get("context_text", ""))

        return str(knowledge)

    @staticmethod
    def _format_source_files(files: list[dict]) -> str:
        """Format actual source files for LLM analysis."""

        sections = []

        for file in files:
            path = file.get("file_path", "unknown")
            content = file.get("content", "")

            if not isinstance(content, str):
                continue

            sections.append(
                f"FILE: {path}\n"
                f"CONTENT:\n"
                f"{content}\n"
                f"{'=' * 60}"
            )

        return "\n\n".join(sections)

    
    # -------------------------------------------------
    # EVIDENCE VALIDATION
    # -------------------------------------------------

    @staticmethod
    def _normalize_path(path: str) -> str:
        """Normalize repository-relative file paths."""

        path = path.replace("\\", "/").strip()

        while path.startswith("./"):
            path = path[2:]

        return re.sub(r"/+", "/", path).casefold()

    @staticmethod
    def _normalize_code_with_line_map(
        content: str,
    ) -> tuple[str, list[int]]:
        """
        Normalize whitespace while preserving the original
        source line corresponding to every normalized character.
        """

        normalized = []
        line_map = []

        line_number = 1
        previous_was_whitespace = False

        for char in content:
            if char.isspace():

                if not previous_was_whitespace:
                    normalized.append(" ")
                    line_map.append(line_number)

                previous_was_whitespace = True

            else:
                normalized.append(char)
                line_map.append(line_number)
                previous_was_whitespace = False

            if char == "\n":
                line_number += 1

        return "".join(normalized), line_map


    @classmethod
    def _verify_code_evidence(
        cls,
        content: str,
        code_snippet: str,
        expected_line: int | None,
    ) -> tuple[bool, str]:
        """
        Verify evidence while allowing formatting differences.

        Whitespace between identifiers must remain meaningful,
        while whitespace around punctuation may vary.
        """

        if not code_snippet or not code_snippet.strip():
            return False, "Evidence code snippet is empty."

        # Split the supplied snippet into non-whitespace tokens.
        tokens = code_snippet.split()

        if not tokens:
            return False, "Evidence code snippet is empty."

        # Build a regex that permits formatting differences.
        pattern_parts = [re.escape(tokens[0])]

        for previous, current in zip(tokens, tokens[1:]):

            previous_char = previous[-1]
            current_char = current[0]

            previous_is_word = (
                previous_char.isalnum() or previous_char == "_"
            )

            current_is_word = (
                current_char.isalnum() or current_char == "_"
            )

            # Two adjacent identifiers require a whitespace
            # separator. Around punctuation, whitespace is optional.
            if previous_is_word and current_is_word:
                separator = r"\s+"
            else:
                separator = r"\s*"

            pattern_parts.append(separator)
            pattern_parts.append(re.escape(current))

        pattern = "".join(pattern_parts)

        matches = list(
            re.finditer(
                pattern,
                content,
            )
        )

        if not matches:
            return False, (
                "Evidence snippet does not match the retrieved source."
            )

        # Verify the actual source line for at least one match.
        for match in matches:

            actual_line = (
                content.count("\n", 0, match.start()) + 1
            )

            if expected_line is None or actual_line == expected_line:
                return True, "Evidence verified."

        actual_lines = [
            content.count("\n", 0, match.start()) + 1
            for match in matches
        ]

        return False, (
            f"Line number mismatch: reported line {expected_line}, "
            f"but evidence occurs on line(s) {actual_lines}."
        )


    @classmethod
    def _validate_evidence(
        cls,
        result: BugAnalysisResult,
        source_files: list[dict],
    ) -> tuple[BugAnalysisResult, dict]:
        """
        Validate every finding against the exact retrieved
        repository snapshot source files.

        Findings with missing files, invalid snippets, incorrect
        line numbers, or missing evidence are rejected.

        Only completely verified findings are retained.
        """

        source_map = {}
        ambiguous_paths = set()

        for source_file in source_files:

            if not isinstance(source_file, dict):
                continue

            path = source_file.get("file_path")
            content = source_file.get("content")

            if not isinstance(path, str) or not isinstance(content, str):
                continue

            normalized_path = cls._normalize_path(path)

            if not normalized_path:
                continue

            if normalized_path in source_map:
                ambiguous_paths.add(normalized_path)
                continue

            source_map[normalized_path] = content

        accepted_findings = []
        rejected_findings = []

        for finding in result.findings:

            errors = []

            # -----------------------------------------
            # Validate affected file paths
            # -----------------------------------------

            for path in finding.affected_files:

                normalized_path = cls._normalize_path(path)

                if normalized_path in ambiguous_paths:
                    errors.append(
                        f"Ambiguous source file path: {path}"
                    )

                elif normalized_path not in source_map:
                    errors.append(
                        f"Affected file was not retrieved: {path}"
                    )

            # -----------------------------------------
            # Validate evidence
            # -----------------------------------------

            if not finding.evidence:
                errors.append(
                    "Finding contains no supporting code evidence."
                )

            for evidence in finding.evidence:

                normalized_path = cls._normalize_path(
                    evidence.file_path
                )

                if normalized_path in ambiguous_paths:
                    errors.append(
                        f"Ambiguous evidence file: {evidence.file_path}"
                    )
                    continue

                content = source_map.get(normalized_path)

                if content is None:
                    errors.append(
                        f"Evidence file was not retrieved: "
                        f"{evidence.file_path}"
                    )
                    continue

                valid, reason = cls._verify_code_evidence(
                    content=content,
                    code_snippet=evidence.code_snippet,
                    expected_line=evidence.line_number,
                )

                if not valid:
                    errors.append(
                        f"{evidence.file_path}: {reason}"
                    )

            # -----------------------------------------
            # Accept or reject complete finding
            # -----------------------------------------

            if errors:
                rejected_findings.append({
                    "title": finding.title,
                    "reasons": errors,
                })

                continue

            accepted_findings.append(finding)

        # ---------------------------------------------
        # Build validated analysis
        # ---------------------------------------------

        validated_data = result.model_dump()

        validated_data["findings"] = [
            finding.model_dump()
            for finding in accepted_findings
        ]

        limitations = list(validated_data.get("limitations") or [])

        if rejected_findings:
            limitations.append(
                f"Evidence validation rejected "
                f"{len(rejected_findings)} of "
                f"{len(result.findings)} findings. "
                "Rejected findings were not included in "
                "the validated analysis."
            )

        validated_data["limitations"] = limitations

        validated_result = BugAnalysisResult.model_validate(
            validated_data
        )

        report = {
            "success": len(rejected_findings) == 0,
            "total_findings": len(result.findings),
            "validated_findings": len(accepted_findings),
            "rejected_findings": len(rejected_findings),
            "rejections": rejected_findings,
            "validated_source_files": len(source_map),
        }

        return validated_result, report


    @staticmethod
    def _format_historical_findings(
        records: list[dict],
        current_commit_sha: str,
    ) -> str:
        """
        Format previous Bug Agent analyses.

        Excludes the current commit and limits the context size.
        """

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
                "created_at": str(record.get("created_at", "")),
                "summary": record.get("summary"),
                "findings": findings,
            })

        if not history:
            return "No previous Bug Agent findings are available."

        return json.dumps(
            history,
            indent=2,
            ensure_ascii=False,
            default=str,
        )[:12000]

    async def analyze(
        self,
        repository,
        snapshot,
        user_request: str,
    ) -> dict:
        """
        Analyze a repository snapshot for potential bugs.

        Does not modify repository source files.
        """

        stage = "input_validation"

        try:
            # -------------------------------------------------
            # 1. Validate request and snapshot
            # -------------------------------------------------

            if not user_request or not user_request.strip():
                raise BugAgentError(
                    "A debugging request is required."
                )

            if not snapshot.commit_sha:
                raise BugAgentError(
                    "Snapshot does not contain a commit SHA."
                )

            # -------------------------------------------------
            # 2. Retrieve repository knowledge and source files
            # -------------------------------------------------

            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=repository,
                snapshot=snapshot,
                query=user_request,
                agent_type="bug",
                top_k=20,
                max_context_chars=20000,
            )

            if not context.get("success"):
                raise BugAgentError(
                    context.get(
                        "error",
                        "Repository context assembly failed.",
                    )
                )

            source_files = context.get("source_files", [])

            if not source_files:
                raise BugAgentError(
                    "No source files were retrieved for analysis."
                )

            logger.info(
                "Bug Agent retrieved %d source files for commit %s.",
                len(source_files),
                snapshot.commit_sha,
            )

            # -------------------------------------------------
            # 3. Retrieve historical Bug Agent findings
            # -------------------------------------------------

            stage = "historical_memory"

            historical_records = []

            try:
                historical_records = (
                    self.memory_service.get_historical_findings(
                        repository_id=repository.id,
                        current_snapshot_id=snapshot.id,
                        agent_type="bug",
                        limit=20,
                    )
                )
                logger.info(
                    "Retrieved %d chronologically earlier "
                    "Bug Agent records for snapshot %s.",
                    len(historical_records),
                    snapshot.id,
                )
            except Exception:
                logger.exception(
                    "Historical memory retrieval failed. "
                    "Continuing without historical context."
                )

            # -------------------------------------------------
            # 4. Prepare centralized prompts
            # -------------------------------------------------

            stage = "prompt_preparation"

            system_prompt = get_prompt("bug_agent_system")

            user_prompt = get_prompt(
                "bug_agent_user"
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

            # -------------------------------------------------
            # 5. Generate bug analysis using configured LLM
            # -------------------------------------------------

            stage = "llm_generation"

            response = await self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=4096,
                enable_thinking=False,
                response_format={"type": "json_object"},
            )

            # -------------------------------------------------
            # 6. Parse and validate structured response
            # -------------------------------------------------

            stage = "response_validation"

            result_data = self._extract_json(response)

            result = BugAnalysisResult.model_validate(
                result_data
            )

            # -------------------------------------------------
            # 7. Verify findings against exact snapshot source
            # -------------------------------------------------

            stage = "evidence_validation"

            result, evidence_validation = self._validate_evidence(
                result=result,
                source_files=source_files,
            )

            logger.info(
                "Evidence validation completed: %d accepted, "
                "%d rejected for commit %s.",
                evidence_validation["validated_findings"],
                evidence_validation["rejected_findings"],
                snapshot.commit_sha,
            )

            # -------------------------------------------------
            # 8. Return validated analysis
            # -------------------------------------------------

            logger.info(
                "Bug Agent analysis completed for repository %s, "
                "commit %s. Verified findings: %d",
                repository.full_name,
                snapshot.commit_sha,
                len(result.findings),
            )

            return {
                "success": True,
                "repository_id": str(repository.id),
                "snapshot_id": str(snapshot.id),
                "commit_sha": snapshot.commit_sha,
                "agent_type": "bug",
                "source_file_count": len(source_files),
                "source_failures": context.get(
                    "source_failures", []
                ),
                "analysis": result.model_dump(),
                "historical_records_used": len(historical_records),
                "evidence_validation": evidence_validation,
            }
        except BugAgentError:
            logger.exception(
                "Bug Agent failed during stage '%s'.",
                stage,
            )
            raise

        except ValidationError as exc:
            logger.exception(
                "Bug Agent response validation failed during stage '%s'.",
                stage,
            )

            raise BugAgentError(
                f"Invalid Bug Agent response: {exc}"
            ) from exc

        except Exception as exc:
            logger.exception(
                "Unexpected Bug Agent failure during stage '%s'. "
                "Exception type: %s",
                stage,
                type(exc).__name__,
            )

            raise BugAgentError(
                f"Bug Agent failed during {stage}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
