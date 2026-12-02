import json
import logging
import re
from typing import Any

import httpx

from app.config import settings


logger = logging.getLogger("codeforge.llm")


class LLMServiceError(Exception):
    """A provider/request failure with safe diagnostics for agent callers."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "llm_error",
        status_code: int | None = None,
        request_id: str | None = None,
        retryable: bool = False,
        provider_detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status_code = status_code
        self.request_id = request_id
        self.retryable = retryable
        self.provider_detail = provider_detail

    def to_dict(self) -> dict[str, Any]:
        """Return diagnostics safe to include in an agent result."""
        return {
            "error_type": type(self).__name__,
            "error_code": self.error_code,
            "message": str(self),
            "status_code": self.status_code,
            "request_id": self.request_id,
            "retryable": self.retryable,
            "provider_detail": self.provider_detail,
        }


class LLMService:
    """Shared NVIDIA NIM chat-completions client for CodeForge AI."""

    TRANSIENT_HTTP_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}

    def __init__(self):
        self.provider = settings.LLM_PROVIDER
        self.api_key = settings.LLM_API_KEY
        self.model = settings.LLM_MODEL
        self.base_url = settings.LLM_BASE_URL.rstrip("/")
        self.timeout = settings.LLM_TIMEOUT_SECONDS

        if not self.api_key:
            raise ValueError("LLM API key is not configured.")
        if not self.model:
            raise ValueError("LLM model is not configured.")
        if not self.base_url:
            raise ValueError("LLM base URL is not configured.")
        if self.provider.lower() not in ("nvidia", "nvidia nim"):
            raise ValueError(f"Unsupported LLM provider: {self.provider}")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @staticmethod
    def _extract_content(message: dict[str, Any]) -> str:
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    value = item.get("text")
                    if isinstance(value, str):
                        parts.append(value)
            return "\n".join(parts).strip()
        return ""

    def _safe_provider_detail(self, response: httpx.Response) -> str:
        """Extract a short provider error without leaking credentials."""
        try:
            body = response.json()
            if isinstance(body, dict):
                error = body.get("error", body)
                if isinstance(error, dict):
                    detail = error.get("message") or error.get("detail") or error.get("type") or error
                else:
                    detail = error
                rendered = json.dumps(detail, ensure_ascii=False, default=str)
            else:
                rendered = str(body)
        except ValueError:
            rendered = response.text or "<empty response body>"

        rendered = rendered[:1500]
        rendered = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]", rendered)
        if self.api_key:
            rendered = rendered.replace(self.api_key, "[REDACTED]")
        return rendered

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        enable_thinking: bool | None = None,
        response_format: dict | None = None,
    ) -> str:
        """Generate a completion; reject incomplete or malformed provider responses."""
        if not isinstance(system_prompt, str) or not system_prompt.strip():
            raise ValueError("System prompt cannot be empty.")
        if not isinstance(user_prompt, str) or not user_prompt.strip():
            raise ValueError("User prompt cannot be empty.")
        if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
            raise ValueError("Temperature must be numeric.")
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("Temperature must be between 0 and 2.")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer.")
        if response_format is not None and not isinstance(response_format, dict):
            raise ValueError("response_format must be a dictionary when provided.")
        if enable_thinking is not None and not isinstance(enable_thinking, bool):
            raise ValueError("enable_thinking must be a boolean or None.")

        endpoint = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        if enable_thinking is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": enable_thinking}

        response: httpx.Response | None = None
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(endpoint, headers=self.headers, json=payload)

            request_id = response.headers.get("x-request-id") or response.headers.get("request-id")

            if response.is_error:
                detail = self._safe_provider_detail(response)
                retryable = response.status_code in self.TRANSIENT_HTTP_STATUS_CODES
                logger.error(
                    "NVIDIA NIM request failed | status=%s | model=%s | request_id=%s | "
                    "retryable=%s | provider_detail=%s",
                    response.status_code,
                    self.model,
                    request_id,
                    retryable,
                    detail,
                )
                raise LLMServiceError(
                    f"NVIDIA NIM returned HTTP {response.status_code}: {detail}",
                    error_code="provider_http_error",
                    status_code=response.status_code,
                    request_id=request_id,
                    retryable=retryable,
                    provider_detail=detail,
                )

            try:
                result = response.json()
            except ValueError as exc:
                detail = (response.text or "<empty response body>")[:1000]
                logger.error(
                    "NVIDIA NIM returned invalid JSON | model=%s | request_id=%s | body=%s",
                    self.model,
                    request_id,
                    detail,
                )
                raise LLMServiceError(
                    "NVIDIA NIM returned a non-JSON response.",
                    error_code="invalid_provider_json",
                    request_id=request_id,
                    provider_detail=detail,
                ) from exc

            if not isinstance(result, dict):
                raise LLMServiceError(
                    "NVIDIA NIM returned an unexpected response format.",
                    error_code="invalid_response_shape",
                    request_id=request_id,
                )

            choices = result.get("choices")
            if not isinstance(choices, list) or not choices:
                detail = json.dumps(result, ensure_ascii=False, default=str)[:1200]
                logger.error(
                    "NVIDIA NIM response contained no choices | request_id=%s | body=%s",
                    request_id,
                    detail,
                )
                raise LLMServiceError(
                    "NVIDIA NIM returned no completion choices.",
                    error_code="missing_choices",
                    request_id=request_id,
                    provider_detail=detail,
                )

            choice = choices[0]
            if not isinstance(choice, dict):
                raise LLMServiceError(
                    "NVIDIA NIM returned an invalid completion choice.",
                    error_code="invalid_choice_shape",
                    request_id=request_id,
                )

            finish_reason = choice.get("finish_reason")
            message = choice.get("message") or {}
            if not isinstance(message, dict):
                raise LLMServiceError(
                    "NVIDIA NIM returned an invalid assistant message.",
                    error_code="invalid_message_shape",
                    request_id=request_id,
                )

            usage = result.get("usage")
            if finish_reason == "length":
                logger.warning(
                    "NVIDIA NIM output truncated | model=%s | max_tokens=%s | usage=%s | request_id=%s",
                    self.model,
                    max_tokens,
                    usage,
                    request_id,
                )
                raise LLMServiceError(
                    "NVIDIA NIM truncated the completion at the output-token limit. "
                    f"Requested max_tokens={max_tokens}; usage={usage}.",
                    error_code="output_truncated",
                    request_id=request_id,
                    provider_detail=json.dumps(usage, default=str) if usage is not None else None,
                )

            if finish_reason == "content_filter":
                raise LLMServiceError(
                    "NVIDIA NIM stopped the completion because of its content filter.",
                    error_code="content_filtered",
                    request_id=request_id,
                )

            content = self._extract_content(message)
            if not content:
                diagnostic = {
                    "finish_reason": finish_reason,
                    "message_fields": list(message.keys()),
                    "refusal": message.get("refusal"),
                    "usage": usage,
                }
                logger.error(
                    "NVIDIA NIM returned empty content | request_id=%s | diagnostics=%s",
                    request_id,
                    diagnostic,
                )
                raise LLMServiceError(
                    "NVIDIA NIM returned empty assistant content. "
                    f"finish_reason={finish_reason}; message_fields={list(message.keys())}.",
                    error_code="empty_completion",
                    request_id=request_id,
                    provider_detail=json.dumps(diagnostic, default=str),
                )

            logger.info(
                "LLM generation completed | provider=%s | model=%s | finish_reason=%s | "
                "usage=%s | request_id=%s",
                self.provider,
                self.model,
                finish_reason,
                usage,
                request_id,
            )
            return content

        except LLMServiceError:
            raise
        except httpx.TimeoutException as exc:
            logger.exception("LLM request timed out | timeout=%s | model=%s", self.timeout, self.model)
            raise LLMServiceError(
                f"LLM request timed out after {self.timeout} seconds.",
                error_code="provider_timeout",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            logger.exception("LLM network request failed | error_type=%s", type(exc).__name__)
            raise LLMServiceError(
                f"Unable to communicate with NVIDIA NIM ({type(exc).__name__}).",
                error_code="provider_network_error",
                retryable=True,
            ) from exc
        except (TypeError, ValueError) as exc:
            # Local request construction/serialization failures are not provider failures.
            logger.exception("Invalid LLM request configuration | model=%s", self.model)
            raise LLMServiceError(
                f"LLM request could not be constructed: {exc}",
                error_code="invalid_request_configuration",
                retryable=False,
            ) from exc
