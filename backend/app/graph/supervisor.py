
import json
import logging
import re
from typing import Any

from app.prompt.prompts import get_prompt


logger = logging.getLogger(__name__)

AVAILABLE_AGENTS = {
    "bug",
    "review",
    "sql",
    "security",
    "documentation",
    "test",
    "none",
}


class SupervisorError(Exception):
    """Raised when supervisor routing cannot be completed."""


class SupervisorNode:
    """
    LangGraph supervisor node.

    Reads the user request, calls the LLM using centralized prompts,
    validates the routing decision and updates the graph state.
    """

    def __init__(self, llm_service):
        self.llm = llm_service

    @staticmethod
    def _get_user_request(state: dict[str, Any]) -> str:
        request = state.get("user_request", "").strip()

        if request:
            return request

        messages = state.get("messages", [])

        for message in reversed(messages):
            content = getattr(message, "content", None)

            if content is None and isinstance(message, dict):
                content = message.get("content")

            if isinstance(content, str) and content.strip():
                return content.strip()

        raise SupervisorError("No user request was provided.")

    @staticmethod
    def _extract_json(response: Any) -> dict:
        if isinstance(response, dict):
            data = response
        elif isinstance(response, str):
            cleaned = response.strip()

            # Support JSON wrapped in Markdown fences.
            cleaned = re.sub(
                r"^```(?:json)?\s*|\s*```$",
                "",
                cleaned,
                flags=re.IGNORECASE,
            )

            data = json.loads(cleaned)
        else:
            raise SupervisorError("LLM returned an unsupported response.")

        if not isinstance(data, dict):
            raise SupervisorError("Routing response must be a JSON object.")

        return data

    @staticmethod
    def _validate_decision(data: dict) -> dict:
        selected_agent = str(
            data.get("selected_agent", "none")
        ).lower()

        if selected_agent not in AVAILABLE_AGENTS:
            raise SupervisorError(
                f"Invalid agent selected by LLM: {selected_agent}"
            )

        confidence = float(data.get("confidence", 0.0))

        if not 0.0 <= confidence <= 1.0:
            raise SupervisorError("Confidence must be between 0 and 1.")

        needs_clarification = data.get("needs_clarification", False)

        if not isinstance(needs_clarification, bool):
            raise SupervisorError(
                "needs_clarification must be a boolean."
            )

        clarification_question = data.get("clarification_question")

        if clarification_question is not None:
            clarification_question = str(clarification_question)

        if needs_clarification:
            selected_agent = "none"

        return {
            "selected_agent": selected_agent,
            "routing_reason": str(data.get("routing_reason", "")),
            "routing_confidence": confidence,
            "needs_clarification": needs_clarification,
            "clarification_question": clarification_question,
        }

    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """
        Executes the supervisor routing node.
        """

        try:
            user_request = self._get_user_request(state)

            system_prompt = get_prompt("supervisor_routing")

            user_prompt = get_prompt(
                "supervisor_routing_user"
            ).format(user_request=user_request)

            response = await self.llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=1024,
                enable_thinking=False,
                response_format={"type": "json_object"},
            )

            decision_data = self._extract_json(response)
            decision = self._validate_decision(decision_data)

            logger.info(
                "Supervisor selected agent: %s | Confidence: %.2f",
                decision["selected_agent"],
                decision["routing_confidence"],
            )

            return {
                "user_request": user_request,
                **decision,
                "status": "routing_completed",
                "error": "",
            }

        except Exception as exc:
            logger.exception("Supervisor routing failed: %s", exc)

            return {
                "selected_agent": "none",
                "routing_reason": "Supervisor routing could not be completed.",
                "routing_confidence": 0.0,
                "needs_clarification": False,
                "clarification_question": None,
                "status": "routing_failed",
                "error": str(exc),
            }
