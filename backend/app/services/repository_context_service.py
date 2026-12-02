
import logging
from typing import Any

from app.memory.context_assembler import (
    RepositoryContextAssembler,
)

from app.agents.github_agent import (
    GitHubAgent,
    GitHubAgentError,
)


logger = logging.getLogger(__name__)


class RepositoryContextServiceError(Exception):
    """Raised when repository context construction fails."""


class RepositoryContextService:
    """
    Combines RAPMM knowledge retrieval with GitHub source retrieval.

    Retrieval strategies:

        rapmm:
            Uses relevance-based source retrieval.

        documentation:
            Discovers documentation and configuration files
            from the exact GitHub snapshot tree.

        test:
            Discovers test files, test configuration and
            implementation files from the exact snapshot tree.

    All GitHub file retrieval is pinned to the selected snapshot
    commit, not the latest repository branch.
    """

    VALID_RETRIEVAL_STRATEGIES = {
        "rapmm",
        "documentation",
        "test",
    }

    def __init__(
        self,
        db,
        github_client,
    ):
        self.context_assembler = RepositoryContextAssembler(db)

        self.github_agent = GitHubAgent(github_client)

    async def build_context(
        self,
        repository,
        snapshot,
        query: str,
        agent_type: str = "bug",
        top_k: int = 10,
        max_context_chars: int = 20000,
        retrieval_strategy: str = "rapmm",
    ) -> dict[str, Any]:
        """
        Build repository knowledge and source-code context.

        Args:
            repository:
                Authorized Repository model.

            snapshot:
                RepositorySnapshot representing an exact commit.

            query:
                User's analysis request.

            agent_type:
                Specialist agent requesting context.

            top_k:
                Maximum number of knowledge records retrieved.

            max_context_chars:
                Maximum assembled knowledge-context size.

            retrieval_strategy:
                rapmm, documentation or test.

        Returns:
            Structured repository context with knowledge,
            fetched source files and retrieval metadata.
        """

        stage = "input_validation"

        try:

            # -------------------------------------------------
            # 1. Validate input
            # -------------------------------------------------

            if repository is None or snapshot is None:
                raise RepositoryContextServiceError(
                    "Repository and snapshot are required."
                )

            if not isinstance(query, str) or not query.strip():
                raise RepositoryContextServiceError(
                    "Context retrieval query cannot be empty."
                )

            if not isinstance(agent_type, str) or not agent_type.strip():
                raise RepositoryContextServiceError(
                    "Agent type cannot be empty."
                )

            if retrieval_strategy not in self.VALID_RETRIEVAL_STRATEGIES:
                raise RepositoryContextServiceError(
                    "Unsupported repository retrieval strategy. "
                    "Supported strategies: rapmm, documentation, test."
                )

            if not isinstance(top_k, int) or not 1 <= top_k <= 20:
                raise RepositoryContextServiceError(
                    "top_k must be between 1 and 20."
                )

            if (
                not isinstance(max_context_chars, int)
                or max_context_chars < 1000
            ):
                raise RepositoryContextServiceError(
                    "Context budget must be at least 1000 characters."
                )

            if str(snapshot.repository_id) != str(repository.id):
                raise RepositoryContextServiceError(
                    "Snapshot does not belong to the supplied repository."
                )

            if not snapshot.commit_sha:
                raise RepositoryContextServiceError(
                    "Snapshot does not contain a commit SHA."
                )

            logger.info(
                "Building repository context | Repository=%s | "
                "Snapshot=%s | Commit=%s | Agent=%s | Strategy=%s",
                repository.full_name,
                snapshot.id,
                snapshot.commit_sha,
                agent_type,
                retrieval_strategy,
            )

            # -------------------------------------------------
            # 2. Retrieve RAPMM repository knowledge
            # -------------------------------------------------

            stage = "knowledge_retrieval"

            assembled_context = await self.context_assembler.assemble(
                repository_id=repository.id,
                snapshot_id=snapshot.id,
                query=query,
                agent_type=agent_type,
                top_k=top_k,
                max_context_chars=max_context_chars,
            )

            if not isinstance(assembled_context, dict):
                raise RepositoryContextServiceError(
                    "Context assembler returned an invalid response."
                )

            if not assembled_context.get("success", False):
                raise RepositoryContextServiceError(
                    "Repository knowledge retrieval was unsuccessful."
                )

            # -------------------------------------------------
            # 3. Validate assembled context provenance
            # -------------------------------------------------

            stage = "context_validation"

            if str(assembled_context.get("repository_id")) != str(
                repository.id
            ):
                raise RepositoryContextServiceError(
                    "Retrieved context belongs to another repository."
                )

            if str(assembled_context.get("snapshot_id")) != str(
                snapshot.id
            ):
                raise RepositoryContextServiceError(
                    "Retrieved context belongs to another snapshot."
                )

            if assembled_context.get("commit_sha") != snapshot.commit_sha:
                raise RepositoryContextServiceError(
                    "Retrieved context commit does not match the snapshot."
                )

            knowledge_count = assembled_context.get(
                "total_knowledge_records",
                0,
            )

            source_paths = assembled_context.get(
                "source_paths",
                [],
            )

            if not isinstance(source_paths, list):
                raise RepositoryContextServiceError(
                    "Retrieved source paths have an invalid structure."
                )

            logger.info(
                "RAPMM retrieval completed | Knowledge records=%s | "
                "Identified source paths=%d | Context characters=%s",
                knowledge_count,
                len(source_paths),
                assembled_context.get("context_characters", 0),
            )

            # -------------------------------------------------
            # 4. Fetch source files using selected strategy
            # -------------------------------------------------

            stage = "github_source_retrieval"

            if retrieval_strategy == "documentation":

                source_result = (
                    await self.github_agent.fetch_documentation_context_files(
                        repository=repository,
                        snapshot=snapshot,
                        assembled_context=assembled_context,
                    )
                )

            elif retrieval_strategy == "test":

                source_result = (
                    await self.github_agent.fetch_test_context_files(
                        repository=repository,
                        snapshot=snapshot,
                        assembled_context=assembled_context,
                    )
                )

            else:

                source_result = await self.github_agent.fetch_context_files(
                    repository=repository,
                    snapshot=snapshot,
                    assembled_context=assembled_context,
                )

            if not isinstance(source_result, dict):
                raise RepositoryContextServiceError(
                    "GitHub Agent returned an invalid response."
                )

            source_files = source_result.get("files", [])
            source_failures = source_result.get("failures", [])

            if not isinstance(source_files, list):
                raise RepositoryContextServiceError(
                    "GitHub Agent returned an invalid source-file collection."
                )

            if not isinstance(source_failures, list):
                source_failures = []

            retrieved_files = source_result.get(
                "retrieved_files",
                len(source_files),
            )

            requested_files = source_result.get(
                "requested_files",
                len(source_paths),
            )

            if not source_files:
                raise GitHubAgentError(
                    "No source files could be retrieved for analysis. "
                    f"Requested={requested_files}, "
                    f"Failures={len(source_failures)}."
                )

            # -------------------------------------------------
            # 5. Validate and normalize fetched file metadata
            # -------------------------------------------------

            stage = "source_validation"

            normalized_source_files = []

            for source_file in source_files:

                if not isinstance(source_file, dict):
                    raise RepositoryContextServiceError(
                        "GitHub Agent returned an invalid source file."
                    )

                content = source_file.get("content")

                if not isinstance(content, str):
                    raise RepositoryContextServiceError(
                        "A retrieved source file has invalid content."
                    )

                file_path = source_file.get(
                    "file_path",
                    source_file.get("path"),
                )

                if not isinstance(file_path, str) or not file_path:
                    raise RepositoryContextServiceError(
                        "A retrieved source file has no valid file path."
                    )

                normalized_file = {
                    **source_file,
                    "file_path": file_path,
                    "path": file_path,
                }

                normalized_source_files.append(
                    normalized_file
                )

            # -------------------------------------------------
            # 6. Build strategy-specific metadata
            # -------------------------------------------------

            stage = "metadata_construction"

            documentation_metadata = None
            test_metadata = None

            if retrieval_strategy == "documentation":

                documentation_metadata = {
                    "discovery_complete": source_result.get(
                        "discovery_complete",
                        False,
                    ),
                    "tree_commit_sha": source_result.get(
                        "tree_commit_sha"
                    ),
                    "documentation_paths": source_result.get(
                        "documentation_paths",
                        [],
                    ),
                    "configuration_paths": source_result.get(
                        "configuration_paths",
                        [],
                    ),
                    "implementation_paths": source_result.get(
                        "implementation_paths",
                        [],
                    ),
                    "retrieved_documentation_paths": source_result.get(
                        "retrieved_documentation_paths",
                        [],
                    ),
                    "failed_documentation_paths": source_result.get(
                        "failed_documentation_paths",
                        [],
                    ),
                    "skipped_paths": source_result.get(
                        "skipped_paths",
                        [],
                    ),
                    "root_readme": source_result.get(
                        "root_readme",
                        {},
                    ),
                }

            elif retrieval_strategy == "test":

                test_metadata = {
                    "discovery_complete": source_result.get(
                        "discovery_complete",
                        False,
                    ),
                    "tree_commit_sha": source_result.get(
                        "tree_commit_sha"
                    ),
                    "test_paths": source_result.get(
                        "test_paths",
                        [],
                    ),
                    "configuration_paths": source_result.get(
                        "configuration_paths",
                        [],
                    ),
                    "implementation_paths": source_result.get(
                        "implementation_paths",
                        [],
                    ),
                    "retrieved_test_paths": source_result.get(
                        "retrieved_test_paths",
                        [],
                    ),
                    "failed_test_paths": source_result.get(
                        "failed_test_paths",
                        [],
                    ),
                    "skipped_test_paths": source_result.get(
                        "skipped_test_paths",
                        [],
                    ),
                    "retrieved_configuration_paths": source_result.get(
                        "retrieved_configuration_paths",
                        [],
                    ),
                    "retrieved_implementation_paths": source_result.get(
                        "retrieved_implementation_paths",
                        [],
                    ),
                    "skipped_paths": source_result.get(
                        "skipped_paths",
                        [],
                    ),
                }

            # -------------------------------------------------
            # 7. Construct final context package
            # -------------------------------------------------

            result = {
                "success": True,

                "repository_id": str(repository.id),
                "repository_name": repository.full_name,

                "snapshot_id": str(snapshot.id),
                "commit_sha": snapshot.commit_sha,
                "branch_name": snapshot.branch_name,

                "agent_type": agent_type,
                "query": query,

                "retrieval_strategy": retrieval_strategy,

                "repository_knowledge": assembled_context,

                "context_records": assembled_context.get(
                    "context_records",
                    [],
                ),

                "source_files": normalized_source_files,
                "source_file_count": len(normalized_source_files),

                "source_paths": [
                    item["file_path"]
                    for item in normalized_source_files
                ],

                "source_failures": source_failures,

                # Available directly for the Documentation Agent.
                "documentation_retrieval": documentation_metadata or {},

                # Available directly for the Test Agent.
                "test_retrieval": test_metadata or {},

                "retrieval": {
                    "method": assembled_context.get(
                        "retrieval_method",
                        "hybrid_rrf",
                    ),
                    "knowledge_records": knowledge_count,
                    "identified_source_paths": len(source_paths),
                    "requested_files": requested_files,
                    "retrieved_files": len(normalized_source_files),
                    "failed_files": len(source_failures),
                    "top_k": top_k,
                    "max_context_chars": max_context_chars,
                    "context_characters": assembled_context.get(
                        "context_characters",
                        0,
                    ),
                    "github_retrieval_mode": source_result.get(
                        "retrieval_mode",
                        "rapmm",
                    ),
                    "retrieval_strategy": retrieval_strategy,
                    "documentation_retrieval": documentation_metadata,
                    "test_retrieval": test_metadata,
                },
            }

            logger.info(
                "Repository context successfully constructed | "
                "Repository=%s | Commit=%s | Strategy=%s | "
                "Retrieved=%d/%d | Failed=%d",
                repository.full_name,
                snapshot.commit_sha,
                retrieval_strategy,
                len(normalized_source_files),
                requested_files,
                len(source_failures),
            )

            return result

        except (
            RepositoryContextServiceError,
            GitHubAgentError,
        ):

            logger.exception(
                "Repository context construction failed during stage '%s'.",
                stage,
            )

            raise

        except Exception as exc:

            logger.exception(
                "Unexpected repository context failure during stage '%s'. "
                "Exception type=%s",
                stage,
                type(exc).__name__,
            )

            raise RepositoryContextServiceError(
                f"Repository context failed during {stage}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
