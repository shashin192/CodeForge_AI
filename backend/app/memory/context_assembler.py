
import logging
from uuid import UUID

from app.memory.semantic_retrieval import (
    SemanticRetrievalService,
)

logger = logging.getLogger("codeforge.context_assembler")


class ContextAssemblyError(Exception):
    """Raised when repository context assembly fails."""


class RepositoryContextAssembler:

    def __init__(self, db, retrieval_service=None):
        self.db = db

        # Reuse retrieval service when one is supplied.
        self.retrieval_service = (
            retrieval_service
            or SemanticRetrievalService(db)
        )

    async def assemble(
        self,
        repository_id: UUID,
        snapshot_id: UUID,
        query: str,
        agent_type: str,
        top_k: int = 5,
        max_context_chars: int = 12000,
    ):
        """
        Assemble evidence-backed repository context
        for a specialized CodeForge agent.
        """

        if not query or not query.strip():
            raise ValueError("Query cannot be empty.")

        if not agent_type or not agent_type.strip():
            raise ValueError("Agent type cannot be empty.")

        if max_context_chars < 1000:
            raise ValueError(
                "Context budget must be at least 1000 characters."
            )

        try:
            # 1. Retrieve relevant repository knowledge.
            retrieval = await self.retrieval_service.hybrid_search(
                repository_id=repository_id,
                snapshot_id=snapshot_id,
                query=query,
                top_k=top_k,
            )

            if not retrieval.get("success"):
                raise ContextAssemblyError(
                    "Hybrid retrieval did not succeed."
                )

            # 2. Prepare structured context.
            context_records = []
            source_paths = []
            seen_paths = set()
            remaining_chars = max_context_chars

            for item in retrieval.get("results", []):

                paths = item.get("source_paths") or []

                # Build a record with its provenance.
                record = {
                    "knowledge_id": item["id"],
                    "knowledge_type": item["knowledge_type"],
                    "title": item["title"],
                    "content": item.get("content") or "",
                    "source_paths": paths,
                    "commit_sha": item.get(
                        "commit_sha",
                        retrieval.get("commit_sha"),
                    ),
                    "confidence": item.get("confidence"),
                    "rrf_score": item.get("rrf_score"),
                    "retrieval_sources": item.get(
                        "retrieval_sources", []
                    ),
                }

                # 3. Respect the context size budget.
                estimated_size = (
                    len(record["title"])
                    + len(record["content"])
                    + sum(len(path) for path in paths)
                    + 200
                )

                if estimated_size > remaining_chars:
                    available_content = (
                        remaining_chars
                        - len(record["title"])
                        - sum(len(path) for path in paths)
                        - 200
                    )

                    if available_content <= 0:
                        break

                    record["content"] = (
                        record["content"][:available_content]
                    )

                    record["content_truncated"] = True
                    estimated_size = remaining_chars

                else:
                    record["content_truncated"] = False

                context_records.append(record)
                remaining_chars -= estimated_size

                # 4. Collect unique source paths.
                for path in paths:
                    if path not in seen_paths:
                        seen_paths.add(path)
                        source_paths.append(path)

                if remaining_chars <= 0:
                    break

            # 5. Build readable context for agent consumption.
            context_sections = []

            for index, record in enumerate(
                context_records, start=1
            ):
                paths = ", ".join(
                    record["source_paths"]
                ) or "Repository-wide knowledge"

                section = (
                    f"KNOWLEDGE {index}\n"
                    f"Type: {record['knowledge_type']}\n"
                    f"Title: {record['title']}\n"
                    f"Files: {paths}\n"
                    f"Commit: {record['commit_sha']}\n"
                    f"Content:\n{record['content']}\n"
                )

                context_sections.append(section)

            context_text = "\n".join(context_sections)

            # 6. Return the complete context package.
            result = {
                "success": True,
                "repository_id": str(repository_id),
                "snapshot_id": str(snapshot_id),
                "commit_sha": retrieval["commit_sha"],
                "agent_type": agent_type,
                "query": query,
                "retrieval_method": "hybrid_rrf",
                "total_knowledge_records": len(context_records),
                "source_paths": source_paths,
                "context_characters": len(context_text),
                "max_context_chars": max_context_chars,
                "context_records": context_records,
                "context_text": context_text,
            }

            logger.info(
                "Assembled %s knowledge records for %s agent",
                len(context_records),
                agent_type,
            )

            return result

        except ContextAssemblyError:
            raise

        except Exception as exc:
            logger.exception(
                "Repository context assembly failed"
            )

            raise ContextAssemblyError(
                "Unable to assemble repository context."
            ) from exc
