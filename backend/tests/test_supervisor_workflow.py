
import asyncio
import json

from app.graph.workflow import build_supervisor_workflow


class MockLLMService:
    """
    Simulates NVIDIA LLM responses without making API calls.
    """

    async def generate(self, system_prompt, user_prompt, **kwargs):

        request = user_prompt.lower()

        if "bug" in request or "error" in request:
            decision = {
                "selected_agent": "bug",
                "routing_reason": "The request involves debugging.",
                "confidence": 0.96,
                "needs_clarification": False,
                "clarification_question": None,
            }

        elif "security" in request:
            decision = {
                "selected_agent": "security",
                "routing_reason": "The request involves security analysis.",
                "confidence": 0.95,
                "needs_clarification": False,
                "clarification_question": None,
            }

        elif "ambiguous" in request:
            decision = {
                "selected_agent": "none",
                "routing_reason": "The request is ambiguous.",
                "confidence": 0.40,
                "needs_clarification": True,
                "clarification_question": "Could you clarify what you want analyzed?",
            }

        else:
            decision = {
                "selected_agent": "none",
                "routing_reason": "The request is outside specialist scope.",
                "confidence": 0.90,
                "needs_clarification": False,
                "clarification_question": None,
            }

        return json.dumps(decision)


async def test_supervisor_workflow():

    llm = MockLLMService()

    workflow = build_supervisor_workflow(llm)

    # Test 1: Bug request
    bug_result = await workflow.ainvoke({
        "user_request": "Find the bug in my application."
    })

    assert bug_result["selected_agent"] == "bug"
    assert bug_result["status"] == "agent_pending"

    print("PASS: Bug request routed correctly.")

    # Test 2: Security request
    security_result = await workflow.ainvoke({
        "user_request": "Perform a security analysis."
    })

    assert security_result["selected_agent"] == "security"
    assert security_result["status"] == "agent_pending"

    print("PASS: Security request routed correctly.")

    # Test 3: Ambiguous request
    clarification_result = await workflow.ainvoke({
        "user_request": "This is an ambiguous request."
    })

    assert clarification_result["status"] == "clarification_required"
    assert clarification_result["needs_clarification"] is True

    print("PASS: Ambiguous request routed to clarification.")

    # Test 4: Unsupported request
    unsupported_result = await workflow.ainvoke({
        "user_request": "Tell me a random joke."
    })

    assert unsupported_result["selected_agent"] == "none"
    assert unsupported_result["status"] == "unsupported_request"

    print("PASS: Unsupported request handled correctly.")

    print("\nAll supervisor workflow tests passed!")


if __name__ == "__main__":
    asyncio.run(test_supervisor_workflow())
