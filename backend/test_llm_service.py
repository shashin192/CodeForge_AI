
import asyncio

from app.prompt import get_prompt
from app.services.llm_service import (
    LLMService,
    LLMServiceError,
)


async def main():
    llm = LLMService()

    print("Provider:", llm.provider)
    print("Model:", llm.model)

    system_prompt = get_prompt(
        "file_semantic_analysis"
    )

    user_prompt = """
    Analyze this simple JavaScript code.

    File: example.js

    Source code:

    function add(a, b) {
        return a + b;
    }
    """

    print("\nSending test request to NVIDIA Nemotron...\n")

    try:
        response = await llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=1500,
        )

        print("LLM RESPONSE:")
        print(response)

    except LLMServiceError as exc:
        print("LLM SERVICE ERROR:", exc)


if __name__ == "__main__":
    asyncio.run(main())
