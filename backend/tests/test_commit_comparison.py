
from app.services.agent_memory_service import AgentMemoryService


def run_test():
    service = AgentMemoryService(db=None)

    old_finding = {
        "title": "Undefined variables cause ReferenceError",
        "description": "The chat handler references variables that were never declared.",
        "category": "Runtime error",
        "affected_files": ["agents/farmerAgent.js"],
        "evidence": [
            {"file_path": "agents/farmerAgent.js"}
        ],
    }

    same_finding = {
        "title": "Undeclared variables break the chat handler",
        "description": "The chat handler uses variables that have not been declared.",
        "category": "Runtime error",
        "affected_files": ["agents/farmerAgent.js"],
        "evidence": [
            {"file_path": "agents/farmerAgent.js"}
        ],
    }

    different_finding = {
        "title": "Missing database error handling",
        "description": "Database operations do not handle failed requests.",
        "category": "Database error",
        "affected_files": ["database.js"],
        "evidence": [
            {"file_path": "database.js"}
        ],
    }

    similar_score = service._finding_similarity(
        old_finding,
        same_finding,
    )

    different_score = service._finding_similarity(
        old_finding,
        different_finding,
    )

    print("Similar finding score:", similar_score)
    print("Different finding score:", different_score)

    assert similar_score > different_score
    assert similar_score >= 0.45
    assert similar_score < 0.68
    assert different_score < 0.45

    print("PASS: Similar findings identified as possible matches.")
    print("PASS: Different findings correctly distinguished.")

    print("PASS: Finding similarity tests passed.")


if __name__ == "__main__":
    run_test()
