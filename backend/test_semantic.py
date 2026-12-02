
import asyncio

from app.analyzers.semantic_analyzer import SemanticAnalyzer


async def main():
    analyzer = SemanticAnalyzer()

    source_code = """
function add(a, b) {
    return a + b;
}

function multiply(a, b) {
    return a * b;
}
"""

    result = await analyzer.analyze_source(
        file_path="example.js",
        language="JavaScript",
        source_code=source_code,
        structural_evidence=(
            "2 functions detected: add and multiply."
        ),
    )

    print("\nSEMANTIC ANALYSIS RESULT")
    print(result.model_dump_json(indent=4))


if __name__ == "__main__":
    asyncio.run(main())
