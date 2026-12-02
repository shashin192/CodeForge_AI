
import json
import logging
import re

from pydantic import ValidationError

from app.prompt import get_prompt
from app.prompt.prompts import (
    FILE_SEMANTIC_ANALYSIS_USER_PROMPT_TEMPLATE,
)
from app.schemas.semantic_analysis import FileSemanticAnalysis
from app.services.llm_service import LLMService, LLMServiceError


logger = logging.getLogger("codeforge.semantic_analyzer")


class SemanticAnalysisError(Exception):
    """Raised when semantic analysis fails."""


class SemanticAnalyzer:
    """
    Performs AI-powered semantic analysis of individual source files.

    This component does not fetch files from GitHub or persist
    findings to PostgreSQL. Those responsibilities belong to
    separate components.
    """

    def __init__(self, llm_service: LLMService | None = None):
        self.llm = llm_service or LLMService()

    @staticmethod
    def _extract_json(response: str) -> dict:
        """Extract JSON from a plain or Markdown-formatted response."""

        cleaned = response.strip()

        # Handle JSON enclosed in Markdown code fences.
        cleaned = re.sub(
            r"^```(?:json)?\s*|\s*```$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()

        try:
            result = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise SemanticAnalysisError(
                "Nemotron returned invalid JSON."
            ) from exc

        if not isinstance(result, dict):
            raise SemanticAnalysisError(
                "Expected a JSON object from Nemotron."
            )

        return result

    async def analyze_source(
        self,
        file_path: str,
        language: str,
        source_code: str,
        structural_evidence: str = "Not available",
    ) -> FileSemanticAnalysis:

        if not source_code.strip():
            raise ValueError("Source code cannot be empty.")

        system_prompt = get_prompt("file_semantic_analysis")

        user_prompt = FILE_SEMANTIC_ANALYSIS_USER_PROMPT_TEMPLATE.format(
            file_path=file_path,
            language=language,
            structural_evidence=structural_evidence,
            source_code=source_code,
        )

        try:
            response = await self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,
                max_tokens=2500,
                enable_thinking=False,
                response_format={
                    "type": "json_object",
                },
            )

            result = self._extract_json(response)

            # Ensure the model's response matches our data contract.
            validated_result = FileSemanticAnalysis.model_validate(result)

            # Prevent a model from silently changing the requested path.
            if validated_result.file_path != file_path:
                raise SemanticAnalysisError(
                    "The returned file path does not match the requested file."
                )

            logger.info(
                "Semantic analysis completed for %s",
                file_path,
            )

            return validated_result

        except LLMServiceError as exc:
            logger.error(
                "LLM failure during semantic analysis of %s",
                file_path,
            )
            raise SemanticAnalysisError(
                "Unable to complete AI semantic analysis."
            ) from exc

        except ValidationError as exc:
            logger.error(
                "Invalid semantic response for %s: %s",
                file_path,
                exc,
            )
            raise SemanticAnalysisError(
                "Nemotron response failed schema validation."
            ) from exc
