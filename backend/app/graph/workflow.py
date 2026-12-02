
import logging
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.bug_agent import BugAgent
from app.agents.review_agent import ReviewAgent

from app.agents.sql_agent import (
    SQLAgent,
    SQLAgentError,
)

from app.agents.security_agent import (
    SecurityAgent,
    SecurityAgentError,
)

from app.agents.documentation_agent import (
    DocumentationAgent,
    DocumentationAgentError,
)

from app.agents.test_agent import (
    TestAgent,
    TestAgentError,
)

from app.graph.state import SupervisorState
from app.graph.supervisor import SupervisorNode

from app.services.agent_memory_service import AgentMemoryService


logger = logging.getLogger(__name__)


# =============================================================
# 1. COMMON WORKFLOW NODES
# =============================================================

async def agent_pending_node(
    state: SupervisorState,
) -> dict[str, Any]:

    selected_agent = state.get(
        "selected_agent",
        "none",
    )

    logger.info(
        "Agent %s is not yet integrated.",
        selected_agent,
    )

    return {
        "status": "agent_pending",
        "error": "",
    }


async def clarification_node(
    state: SupervisorState,
) -> dict[str, Any]:

    return {
        "status": "clarification_required",
        "error": "",
    }


async def unsupported_request_node(
    state: SupervisorState,
) -> dict[str, Any]:

    return {
        "status": "unsupported_request",
        "error": "",
    }


# =============================================================
# 2. SUPERVISOR ROUTING
# =============================================================

def route_after_supervisor(
    state: SupervisorState,
) -> str:

    if state.get("status") == "routing_failed":
        return "unsupported"

    if state.get("needs_clarification", False):
        return "clarification"

    selected_agent = state.get(
        "selected_agent",
        "none",
    )

    routes = {
        "bug": "bug_agent",
        "review": "review_agent",
        "sql": "sql_agent",
        "security": "security_agent",
        "documentation": "documentation_agent",
        "test": "test_agent",
    }

    if selected_agent in routes:
        return routes[selected_agent]

    return "unsupported"


# =============================================================
# 3. SHARED AGENT MEMORY AND COMPARISON HELPERS
# =============================================================

def initialize_agent_result(
    result: dict,
) -> dict:

    result["memory"] = {
        "success": False,
        "status": "not_persisted",
    }

    result["comparison"] = {
        "success": False,
        "status": "not_performed",
        "message": "Commit comparison has not been performed.",
        "summary": {
            "new": 0,
            "recurring": 0,
            "unchanged": 0,
            "not_detected": 0,
            "potentially_resolved": 0,
            "resolved": 0,
            "possible_matches": 0,
        },
        "comparison_data": None,
        "previous_commit_sha": None,
    }

    return result


def persist_and_compare_agent_findings(
    memory_service: AgentMemoryService,
    repository,
    snapshot,
    result: dict,
    agent_type: str,
) -> dict:
    """
    Persist validated specialist findings and compare them
    with the previous analyzed snapshot for the same agent.
    """

    result = initialize_agent_result(result)

    previous_commit_sha = None
    history_lookup_failed = False

    # ---------------------------------------------------------
    # A. RETRIEVE PREVIOUS ANALYZED COMMIT
    # ---------------------------------------------------------

    try:

        previous_commit_sha = (
            memory_service.get_previous_commit_sha(
                repository_id=repository.id,
                current_snapshot_id=snapshot.id,
                agent_type=agent_type,
            )
        )

        result["comparison"]["previous_commit_sha"] = (
            previous_commit_sha
        )

        logger.info(
            "%s Agent previous analyzed commit: %s",
            agent_type,
            previous_commit_sha,
        )

    except Exception as exc:

        history_lookup_failed = True

        logger.exception(
            "%s Agent historical lookup failed.",
            agent_type,
        )

        result["comparison"].update({
            "status": "history_lookup_failed",
            "message": str(exc),
        })

    # ---------------------------------------------------------
    # B. PERSIST VALIDATED FINDINGS
    # ---------------------------------------------------------

    try:

        analysis = result.get("analysis")

        if not isinstance(analysis, dict):
            raise ValueError(
                "Agent analysis must be a dictionary."
            )

        memory_result = memory_service.save_findings(
            repository_id=repository.id,
            snapshot_id=snapshot.id,
            agent_type=agent_type,
            analysis=analysis,
        )

        result["memory"] = memory_result

        logger.info(
            "%s Agent findings persisted successfully.",
            agent_type,
        )

    except Exception as exc:

        logger.exception(
            "%s Agent memory persistence failed.",
            agent_type,
        )

        result["memory"] = {
            "success": False,
            "status": "persistence_failed",
            "error": str(exc),
        }

        result["comparison"].update({
            "status": "persistence_failed",
            "message": (
                "Analysis completed, but findings "
                "could not be persisted."
            ),
        })

        return result

    # ---------------------------------------------------------
    # C. COMPARE WITH PREVIOUS ANALYZED COMMIT
    # ---------------------------------------------------------

    if history_lookup_failed:
        return result

    if previous_commit_sha is None:

        result["comparison"].update({
            "status": "no_previous_analysis",
            "message": (
                f"No previous {agent_type} analysis "
                "was found for an earlier snapshot."
            ),
        })

        logger.info(
            "No previous %s analysis found. Comparison skipped.",
            agent_type,
        )

        return result

    try:

        comparison_result = memory_service.compare_commits(
            repository_id=repository.id,
            old_commit_sha=previous_commit_sha,
            new_commit_sha=snapshot.commit_sha,
            agent_type=agent_type,
        )

        result["comparison"] = {
            **comparison_result,
            "status": "completed",
            "message": (
                "Historical finding comparison completed."
            ),
            "previous_commit_sha": previous_commit_sha,
            "comparison_data": comparison_result.get(
                "comparison",
                {},
            ),
        }

        summary = comparison_result.get(
            "summary",
            {},
        )

        logger.info(
            "%s Agent comparison completed: "
            "new=%s recurring=%s unchanged=%s "
            "not_detected=%s possible_matches=%s",
            agent_type,
            summary.get("new", 0),
            summary.get("recurring", 0),
            summary.get("unchanged", 0),
            summary.get("not_detected", 0),
            summary.get("possible_matches", 0),
        )

    except Exception as exc:

        logger.exception(
            "%s Agent commit comparison failed.",
            agent_type,
        )

        result["comparison"].update({
            "status": "comparison_failed",
            "message": str(exc),
        })

    return result


# =============================================================
# 4. COMMON COMPLETION HELPER
# =============================================================

def completed_agent_state(
    result: dict,
) -> dict[str, Any]:

    memory_success = result.get(
        "memory",
        {},
    ).get(
        "success",
        False,
    )

    return {
        "agent_result": result,
        "status": (
            "completed"
            if memory_success
            else "completed_memory_failed"
        ),
        "error": "",
    }


# =============================================================
# 5. WORKFLOW BUILDER
# =============================================================

def build_supervisor_workflow(
    llm_service,
    db=None,
    github_client=None,
    repository=None,
    snapshot=None,
    checkpointer=None,
):
    """
    CodeForge AI multi-agent Supervisor workflow.

    Integrated specialist agents:

        1. Bug Agent
        2. Review Agent
        3. SQL Agent
        4. Security Agent
        5. Documentation Agent
        6. Test Agent

    GitHub Agent provides shared repository-access infrastructure.
    """

    supervisor = SupervisorNode(
        llm_service
    )

    graph = StateGraph(
        SupervisorState
    )

    # ---------------------------------------------------------
    # A. COMMON NODES
    # ---------------------------------------------------------

    graph.add_node(
        "supervisor",
        supervisor,
    )

    graph.add_node(
        "agent_pending",
        agent_pending_node,
    )

    graph.add_node(
        "clarification",
        clarification_node,
    )

    graph.add_node(
        "unsupported",
        unsupported_request_node,
    )

    # ---------------------------------------------------------
    # B. AGENT AVAILABILITY
    # ---------------------------------------------------------

    integration_enabled = all(
        item is not None
        for item in (
            db,
            github_client,
            repository,
            snapshot,
        )
    )

    bug_agent_enabled = integration_enabled
    review_agent_enabled = integration_enabled
    sql_agent_enabled = integration_enabled
    security_agent_enabled = integration_enabled
    documentation_agent_enabled = integration_enabled
    test_agent_enabled = integration_enabled

    # ---------------------------------------------------------
    # C. BUG AGENT
    # ---------------------------------------------------------

    if bug_agent_enabled:

        bug_agent = BugAgent(
            db=db,
            github_client=github_client,
            llm_service=llm_service,
        )

        async def bug_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await bug_agent.analyze(
                    repository=repository,
                    snapshot=snapshot,
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "Bug Agent analysis failed.",
                        ),
                    }

            except Exception as exc:

                logger.exception(
                    "Bug Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=AgentMemoryService(db),
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="bug",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "Bug Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "bug_agent",
            bug_agent_node,
        )

    # ---------------------------------------------------------
    # D. REVIEW AGENT
    # ---------------------------------------------------------

    if review_agent_enabled:

        review_agent = ReviewAgent(
            db=db,
            github_client=github_client,
            llm_service=llm_service,
        )

        async def review_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await review_agent.analyze(
                    repository=repository,
                    snapshot=snapshot,
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "Review Agent analysis failed.",
                        ),
                    }

            except Exception as exc:

                logger.exception(
                    "Review Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=AgentMemoryService(db),
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="review",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "Review Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "review_agent",
            review_agent_node,
        )

    # ---------------------------------------------------------
    # E. SQL AGENT
    # ---------------------------------------------------------

    if sql_agent_enabled:

        sql_agent = SQLAgent(
            db=db,
            github_client=github_client,
            repository=repository,
            snapshot=snapshot,
            llm_service=llm_service,
        )

        async def sql_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await sql_agent.analyze(
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "SQL Agent analysis failed.",
                        ),
                    }

            except SQLAgentError as exc:

                logger.exception(
                    "SQL Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            except Exception as exc:

                logger.exception(
                    "Unexpected SQL Agent execution failure."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=sql_agent.memory_service,
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="sql",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "SQL Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "sql_agent",
            sql_agent_node,
        )

    # ---------------------------------------------------------
    # F. SECURITY AGENT
    # ---------------------------------------------------------

    if security_agent_enabled:

        security_agent = SecurityAgent(
            db=db,
            github_client=github_client,
            repository=repository,
            snapshot=snapshot,
            llm_service=llm_service,
        )

        async def security_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await security_agent.analyze(
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "Security Agent analysis failed.",
                        ),
                    }

            except SecurityAgentError as exc:

                logger.exception(
                    "Security Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            except Exception as exc:

                logger.exception(
                    "Unexpected Security Agent execution failure."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=security_agent.memory_service,
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="security",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "Security Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "security_agent",
            security_agent_node,
        )

    # ---------------------------------------------------------
    # G. DOCUMENTATION AGENT
    # ---------------------------------------------------------

    if documentation_agent_enabled:

        documentation_agent = DocumentationAgent(
            db=db,
            github_client=github_client,
            repository=repository,
            snapshot=snapshot,
            llm_service=llm_service,
        )

        async def documentation_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await documentation_agent.analyze(
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "Documentation Agent analysis failed.",
                        ),
                    }

            except DocumentationAgentError as exc:

                logger.exception(
                    "Documentation Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            except Exception as exc:

                logger.exception(
                    "Unexpected Documentation Agent execution failure."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=documentation_agent.memory_service,
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="documentation",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "Documentation Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "documentation_agent",
            documentation_agent_node,
        )

    # ---------------------------------------------------------
    # H. TEST AGENT
    # ---------------------------------------------------------

    if test_agent_enabled:

        test_agent = TestAgent(
            db=db,
            github_client=github_client,
            repository=repository,
            snapshot=snapshot,
            llm_service=llm_service,
        )

        async def test_agent_node(
            state: SupervisorState,
        ) -> dict[str, Any]:

            try:

                result = await test_agent.analyze(
                    user_request=state["user_request"],
                )

                if not result.get("success"):

                    return {
                        "agent_result": result,
                        "status": "agent_failed",
                        "error": result.get(
                            "error",
                            "Test Agent analysis failed.",
                        ),
                    }

            except TestAgentError as exc:

                logger.exception(
                    "Test Agent execution failed."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            except Exception as exc:

                logger.exception(
                    "Unexpected Test Agent execution failure."
                )

                return {
                    "agent_result": {},
                    "status": "agent_failed",
                    "error": str(exc),
                }

            try:

                result = persist_and_compare_agent_findings(
                    memory_service=test_agent.memory_service,
                    repository=repository,
                    snapshot=snapshot,
                    result=result,
                    agent_type="test",
                )

                return completed_agent_state(result)

            except Exception as exc:

                logger.exception(
                    "Test Agent memory workflow failed."
                )

                return {
                    "agent_result": result,
                    "status": "completed_memory_failed",
                    "error": str(exc),
                }

        graph.add_node(
            "test_agent",
            test_agent_node,
        )

    # ---------------------------------------------------------
    # I. START TO SUPERVISOR
    # ---------------------------------------------------------

    graph.add_edge(
        START,
        "supervisor",
    )

    # ---------------------------------------------------------
    # J. CONDITIONAL ROUTING
    # ---------------------------------------------------------

    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "bug_agent": (
                "bug_agent"
                if bug_agent_enabled
                else "agent_pending"
            ),

            "review_agent": (
                "review_agent"
                if review_agent_enabled
                else "agent_pending"
            ),

            "sql_agent": (
                "sql_agent"
                if sql_agent_enabled
                else "agent_pending"
            ),

            "security_agent": (
                "security_agent"
                if security_agent_enabled
                else "agent_pending"
            ),

            "documentation_agent": (
                "documentation_agent"
                if documentation_agent_enabled
                else "agent_pending"
            ),

            "test_agent": (
                "test_agent"
                if test_agent_enabled
                else "agent_pending"
            ),

            "clarification": "clarification",

            "unsupported": "unsupported",
        },
    )

    # ---------------------------------------------------------
    # K. SPECIALIST AGENTS TO END
    # ---------------------------------------------------------

    if bug_agent_enabled:
        graph.add_edge(
            "bug_agent",
            END,
        )

    if review_agent_enabled:
        graph.add_edge(
            "review_agent",
            END,
        )

    if sql_agent_enabled:
        graph.add_edge(
            "sql_agent",
            END,
        )

    if security_agent_enabled:
        graph.add_edge(
            "security_agent",
            END,
        )

    if documentation_agent_enabled:
        graph.add_edge(
            "documentation_agent",
            END,
        )

    if test_agent_enabled:
        graph.add_edge(
            "test_agent",
            END,
        )

    graph.add_edge(
        "agent_pending",
        END,
    )

    graph.add_edge(
        "clarification",
        END,
    )

    graph.add_edge(
        "unsupported",
        END,
    )

    # ---------------------------------------------------------
    # L. COMPILE
    # ---------------------------------------------------------

    if checkpointer is not None:

        return graph.compile(
            checkpointer=checkpointer,
        )

    return graph.compile()
