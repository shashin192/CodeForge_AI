
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class SupervisorState(TypedDict, total=False):
    """
    Shared state passed between nodes in the CodeForge AI
    LangGraph supervisor workflow.
    """

    # Conversation
    messages: Annotated[list[AnyMessage], add_messages]

    # User request
    user_request: str

    # Repository identification
    repository_id: str
    snapshot_id: str
    commit_sha: str

    # Supervisor routing
    selected_agent: str
    routing_reason: str

    # Repository context retrieved from RAPMM
    repository_context: dict[str, Any]

    # Specialist agent execution
    agent_result: dict[str, Any]

    # Workflow tracking
    status: str
    error: str

    routing_confidence: float
    needs_clarification: bool
    clarification_question: str | None
