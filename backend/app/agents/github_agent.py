
import asyncio
import logging
import posixpath
from typing import Any

from app.github.client import GitHubClient, GitHubAPIError


logger = logging.getLogger("codeforge.github_agent")


class GitHubAgentError(Exception):
    """Raised when GitHub Agent operations fail."""


class GitHubAgent:

    SOURCE_EXTENSIONS = {
        ".py", ".pyi",
        ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts",
        ".java", ".kt", ".kts",
        ".go", ".rs", ".sol",
        ".c", ".h", ".cpp", ".hpp", ".cc", ".hh", ".cxx", ".hxx",
        ".cs", ".php", ".rb", ".swift",
        ".html", ".css", ".scss", ".sass", ".vue", ".svelte",
        ".sql", ".sh", ".bash",
        ".scala", ".dart", ".ex", ".exs", ".erl", ".hrl",
        ".lua", ".pl", ".r", ".R",
    }

    TEST_DIRECTORIES = {
        "test",
        "tests",
        "__tests__",
        "spec",
        "specs",
        "testing",
    }

    TEST_CONFIGURATION_NAMES = {
        "pytest.ini",
        "tox.ini",
        "setup.cfg",
        "pyproject.toml",
        "jest.config.js",
        "jest.config.ts",
        "jest.config.cjs",
        "jest.config.mjs",
        "vitest.config.js",
        "vitest.config.ts",
        "vitest.config.mts",
        "vitest.config.mjs",
        "playwright.config.js",
        "playwright.config.ts",
        "playwright.config.mjs",
        "playwright.config.cjs",
        "cypress.config.js",
        "cypress.config.ts",
        "cypress.config.mjs",
        "cypress.config.cjs",
        ".coveragerc",
        "nyc.config.js",
        ".nycrc",
        "karma.conf.js",
        "mocha.opts",
        ".mocharc.json",
        ".mocharc.js",
        ".mocharc.yaml",
        ".mocharc.yml",
        "package.json",
        "requirements.txt",
        "requirements-dev.txt",
        "requirements-test.txt",
        "makefile",
        "cargo.toml",
        "go.mod",
        "composer.json",
        "gemfile",
    }

    LOCKFILE_NAMES = {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lock",
        "bun.lockb",
        "poetry.lock",
        "pipfile.lock",
        "cargo.lock",
        "composer.lock",
        "gemfile.lock",
        "go.sum",
    }

    IGNORED_DIRECTORY_NAMES = {
        ".git",
        ".github",
        ".idea",
        ".vscode",
        "__pycache__",
        "node_modules",
        "vendor",
        "venv",
        ".venv",
        "env",
        "dist",
        "build",
        "coverage",
        ".next",
        ".nuxt",
        ".turbo",
        ".cache",
        "target",
        "out",
        "bin",
        "obj",
    }

    def __init__(
        self,
        github_client: GitHubClient,
        max_concurrency: int = 5,
        max_file_size: int = 1_000_000,
    ):
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be positive.")

        if max_file_size < 1:
            raise ValueError("max_file_size must be positive.")

        self.github = github_client
        self.max_concurrency = max_concurrency
        self.max_file_size = max_file_size

    # --------------------------------------------------
    # REPOSITORY VALIDATION
    # --------------------------------------------------

    @staticmethod
    def _get_repository_coordinates(repository):
        full_name = getattr(repository, "full_name", None)

        if not full_name or full_name.count("/") != 1:
            raise GitHubAgentError("Invalid repository full name.")

        owner, repo = full_name.split("/", 1)

        if not owner or not repo:
            raise GitHubAgentError("Invalid repository coordinates.")

        return owner, repo

    @staticmethod
    def validate_snapshot(repository, snapshot):

        if str(snapshot.repository_id) != str(repository.id):
            raise GitHubAgentError(
                "Snapshot does not belong to this repository."
            )

        commit_sha = getattr(snapshot, "commit_sha", None)

        if (
            not isinstance(commit_sha, str)
            or len(commit_sha) != 40
            or any(
                char not in "0123456789abcdefABCDEF"
                for char in commit_sha
            )
        ):
            raise GitHubAgentError(
                "Snapshot does not contain a valid commit SHA."
            )

        return commit_sha

    @staticmethod
    def validate_file_path(path: str):

        if not isinstance(path, str) or not path.strip():
            raise GitHubAgentError("File path cannot be empty.")

        if "\x00" in path or "\\" in path:
            raise GitHubAgentError("Invalid file path.")

        normalized = posixpath.normpath(path)

        if (
            path.startswith("/")
            or normalized == ".."
            or normalized.startswith("../")
        ):
            raise GitHubAgentError(
                "File path must remain inside the repository."
            )

        if normalized != path or normalized in ("", "."):
            raise GitHubAgentError(
                "Invalid or non-normalized repository path."
            )

        return normalized

    @staticmethod
    def _validate_context_provenance(
        repository,
        snapshot,
        assembled_context,
    ):
        if not isinstance(assembled_context, dict):
            raise GitHubAgentError("Invalid assembled context.")

        if str(assembled_context.get("repository_id")) != str(
            repository.id
        ):
            raise GitHubAgentError(
                "Context belongs to a different repository."
            )

        if str(assembled_context.get("snapshot_id")) != str(
            snapshot.id
        ):
            raise GitHubAgentError(
                "Context belongs to a different snapshot."
            )

        if assembled_context.get("commit_sha") != snapshot.commit_sha:
            raise GitHubAgentError(
                "Context commit does not match the snapshot."
            )

    # --------------------------------------------------
    # TREE AND PATH CLASSIFICATION
    # --------------------------------------------------

    @staticmethod
    def _filename(path: str) -> str:
        return path.rsplit("/", 1)[-1].lower()

    @staticmethod
    def _extension(path: str) -> str:
        filename = path.rsplit("/", 1)[-1].lower()

        if "." not in filename:
            return ""

        return "." + filename.rsplit(".", 1)[-1]

    @classmethod
    def _is_ignored_path(cls, path: str) -> bool:
        parts = path.lower().split("/")

        return any(
            part in cls.IGNORED_DIRECTORY_NAMES
            for part in parts[:-1]
        )

    @classmethod
    def _is_test_file(cls, path: str) -> bool:
        normalized = path.lower()
        filename = cls._filename(normalized)
        extension = cls._extension(normalized)
        stem = filename[:-len(extension)] if extension else filename

        path_parts = normalized.split("/")

        if any(
            part in cls.TEST_DIRECTORIES
            for part in path_parts[:-1]
        ):
            return True

        # Python
        if (
            filename.startswith("test_")
            and extension in {".py", ".pyi"}
        ):
            return True

        if (
            filename.endswith("_test.py")
            or filename.endswith("_tests.py")
            or filename.endswith("test.py")
        ):
            return True

        # JavaScript and TypeScript
        if (
            stem.startswith("test-")
            or stem.startswith("test_")
            or stem.endswith(".test")
            or stem.endswith(".spec")
            or stem.endswith("-test")
            or stem.endswith("_test")
            or stem.endswith("-spec")
            or stem.endswith("_spec")
        ) and extension in {
            ".js", ".jsx", ".ts", ".tsx",
            ".mjs", ".cjs", ".mts", ".cts",
        }:
            return True

        # Go, Rust and JVM languages
        if filename.endswith("_test.go"):
            return True

        if filename.endswith("_test.rs"):
            return True

        if extension in {".java", ".kt", ".kts"}:
            if (
                stem.startswith("test")
                or stem.endswith("test")
                or stem.endswith("tests")
            ):
                return True

        # C# and other common test naming conventions
        if extension == ".cs" and (
            stem.endswith("tests")
            or stem.endswith("test")
        ):
            return True

        # Feature files are commonly used by BDD frameworks.
        if extension == ".feature":
            return True

        return False

    @classmethod
    def _is_test_configuration(cls, path: str) -> bool:
        filename = cls._filename(path)

        return (
            filename in cls.TEST_CONFIGURATION_NAMES
            or filename.startswith("jest.config.")
            or filename.startswith("vitest.config.")
            or filename.startswith("playwright.config.")
            or filename.startswith("cypress.config.")
            or filename.startswith(".mocharc.")
        )

    @classmethod
    def _is_lockfile(cls, path: str) -> bool:
        return cls._filename(path) in cls.LOCKFILE_NAMES

    @classmethod
    def _is_implementation_file(cls, path: str) -> bool:
        if cls._is_test_file(path):
            return False

        if cls._is_test_configuration(path):
            return False

        if cls._is_lockfile(path):
            return False

        if cls._is_ignored_path(path):
            return False

        return cls._extension(path) in cls.SOURCE_EXTENSIONS

    @classmethod
    def _is_configuration_or_manifest(cls, path: str) -> bool:
        filename = cls._filename(path)

        if cls._is_lockfile(path):
            return False

        if cls._is_test_configuration(path):
            return True

        configuration_names = {
            "dockerfile",
            "docker-compose.yml",
            "docker-compose.yaml",
            "compose.yml",
            "compose.yaml",
            ".env.example",
            ".env.sample",
            "tsconfig.json",
            "jsconfig.json",
            "vite.config.js",
            "vite.config.ts",
            "next.config.js",
            "next.config.ts",
            "webpack.config.js",
            "babel.config.js",
            "babel.config.json",
            "eslint.config.js",
            ".eslintrc",
            ".prettierrc",
            "makefile",
        }

        return filename in configuration_names

    @classmethod
    def _build_tree_index(cls, tree: list) -> tuple[dict, list]:
        blobs = {}
        directories = []

        for item in tree:
            if not isinstance(item, dict):
                continue

            path = item.get("path")

            if not isinstance(path, str):
                continue

            try:
                path = cls.validate_file_path(path)
            except GitHubAgentError:
                continue

            if item.get("type") == "tree":
                directories.append(path)
                continue

            if item.get("type") != "blob":
                continue

            if cls._is_ignored_path(path):
                continue

            blobs[path] = item

        return blobs, sorted(set(directories))

    @staticmethod
    def _validate_tree_response(tree_response: Any) -> list:
        if not isinstance(tree_response, dict):
            raise GitHubAgentError(
                "GitHub returned an invalid repository tree."
            )

        if tree_response.get("truncated"):
            raise GitHubAgentError(
                "GitHub repository tree is truncated. "
                "Complete repository discovery cannot be established."
            )

        tree = tree_response.get("tree")

        if not isinstance(tree, list):
            raise GitHubAgentError(
                "GitHub repository tree has an invalid structure."
            )

        return tree

    async def _get_snapshot_tree(
        self,
        repository,
        snapshot,
    ) -> tuple[dict, list, str]:

        commit_sha = self.validate_snapshot(repository, snapshot)
        owner, repo = self._get_repository_coordinates(repository)

        tree_response = await self.github.get_repository_tree(
            owner=owner,
            repo=repo,
            branch=commit_sha,
        )

        tree = self._validate_tree_response(tree_response)
        blobs, directories = self._build_tree_index(tree)

        return blobs, directories, commit_sha

    # --------------------------------------------------
    # FETCH ONE FILE
    # --------------------------------------------------

    async def fetch_file(
        self,
        repository,
        snapshot,
        file_path: str,
    ) -> dict:

        try:
            commit_sha = self.validate_snapshot(
                repository,
                snapshot,
            )

            file_path = self.validate_file_path(file_path)

            owner, repo = self._get_repository_coordinates(repository)

            content = await self.github.get_file_content(
                owner=owner,
                repo=repo,
                path=file_path,
                ref=commit_sha,
            )

            if not isinstance(content, str):
                raise GitHubAgentError(
                    "GitHub returned invalid source content."
                )

            content_size = len(content.encode("utf-8"))

            if content_size > self.max_file_size:
                raise GitHubAgentError(
                    f"File exceeds the configured size limit: {file_path}"
                )

            logger.info(
                "Retrieved repository file %s at commit %s",
                file_path,
                commit_sha,
            )

            return {
                "success": True,
                "repository_id": str(repository.id),
                "repository": repository.full_name,
                "file_path": file_path,
                "path": file_path,
                "commit_sha": commit_sha,
                "content": content,
                "size_bytes": content_size,
                "source": "github",
            }

        except (GitHubAPIError, GitHubAgentError):
            raise

        except Exception as exc:
            logger.exception(
                "GitHub Agent failed to fetch %s",
                file_path,
            )

            raise GitHubAgentError(
                f"Unable to retrieve repository file: {file_path}"
            ) from exc

    # --------------------------------------------------
    # FETCH MULTIPLE FILES
    # --------------------------------------------------

    async def fetch_multiple_files(
        self,
        repository,
        snapshot,
        file_paths: list[str],
    ) -> dict:

        if not file_paths:
            raise GitHubAgentError(
                "At least one file path is required."
            )

        unique_paths = list(dict.fromkeys(file_paths))
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def fetch_with_limit(path):

            async with semaphore:
                try:
                    result = await self.fetch_file(
                        repository=repository,
                        snapshot=snapshot,
                        file_path=path,
                    )

                    return {
                        "success": True,
                        "result": result,
                    }

                except Exception as exc:
                    return {
                        "success": False,
                        "file_path": path,
                        "error": str(exc),
                    }

        outcomes = await asyncio.gather(
            *[
                fetch_with_limit(path)
                for path in unique_paths
            ]
        )

        files = []
        failures = []

        for outcome in outcomes:
            if outcome["success"]:
                files.append(outcome["result"])
            else:
                failures.append({
                    "file_path": outcome["file_path"],
                    "error": outcome["error"],
                })

        return {
            "success": len(failures) == 0,
            "repository": repository.full_name,
            "commit_sha": snapshot.commit_sha,
            "requested_files": len(unique_paths),
            "retrieved_files": len(files),
            "failed_files": len(failures),
            "files": files,
            "failures": failures,
        }

    # --------------------------------------------------
    # FETCH FILES FROM ASSEMBLED CONTEXT
    # --------------------------------------------------

    async def fetch_context_files(
        self,
        repository,
        snapshot,
        assembled_context: dict,
    ) -> dict:

        self._validate_context_provenance(
            repository,
            snapshot,
            assembled_context,
        )

        file_paths = assembled_context.get("source_paths") or []
        retrieval_mode = "rapmm"

        if not file_paths:
            logger.warning(
                "RAPMM returned no source paths for %s. "
                "Using GitHub tree fallback for commit %s.",
                repository.full_name,
                snapshot.commit_sha,
            )

            blobs, _, _ = await self._get_snapshot_tree(
                repository,
                snapshot,
            )

            candidates = [
                path
                for path in blobs
                if self._is_implementation_file(path)
            ]

            file_paths = sorted(candidates)[:40]
            retrieval_mode = "github_tree_fallback"

            if not file_paths:
                raise GitHubAgentError(
                    "RAPMM returned no source paths and GitHub tree "
                    "fallback found no eligible source files."
                )

        result = await self.fetch_multiple_files(
            repository=repository,
            snapshot=snapshot,
            file_paths=file_paths,
        )

        result["retrieval_mode"] = retrieval_mode

        logger.info(
            "Source retrieval completed. Mode=%s, "
            "requested=%d, retrieved=%d, failed=%d",
            retrieval_mode,
            result["requested_files"],
            result["retrieved_files"],
            result["failed_files"],
        )

        if not result["files"]:
            raise GitHubAgentError(
                "No source files could be fetched. "
                f"Failures: {result['failures'][:5]}"
            )

        return result

    # --------------------------------------------------
    # DOCUMENTATION-SPECIFIC REPOSITORY RETRIEVAL
    # --------------------------------------------------

    async def fetch_documentation_context_files(
        self,
        repository,
        snapshot,
        assembled_context: dict,
        max_files: int = 30,
        max_total_bytes: int = 60_000,
    ) -> dict:

        self._validate_context_provenance(
            repository,
            snapshot,
            assembled_context,
        )

        if not 1 <= max_files <= 50:
            raise GitHubAgentError(
                "max_files must be between 1 and 50."
            )

        if max_total_bytes < 1:
            raise GitHubAgentError(
                "max_total_bytes must be positive."
            )

        blobs, directories, commit_sha = await self._get_snapshot_tree(
            repository,
            snapshot,
        )

        documentation_names = {
            "readme",
            "contributing",
            "changelog",
            "changes",
            "architecture",
            "development",
            "code_of_conduct",
            "security",
            "support",
        }

        documentation_extensions = {
            ".md",
            ".mdx",
            ".rst",
            ".adoc",
            ".asciidoc",
        }

        api_spec_names = {
            "openapi.yaml",
            "openapi.yml",
            "swagger.yaml",
            "swagger.yml",
            "openapi.json",
            "swagger.json",
        }

        documentation_paths = []

        for path in blobs:
            filename = self._filename(path)
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            extension = self._extension(path)

            in_docs_directory = (
                path.lower().startswith("docs/")
                or "/docs/" in path.lower()
            )

            if (
                stem in documentation_names
                or extension in documentation_extensions
                or filename in api_spec_names
                or in_docs_directory
            ):
                documentation_paths.append(path)

        configuration_paths = [
            path
            for path in blobs
            if self._is_configuration_or_manifest(path)
        ]

        source_paths = assembled_context.get("source_paths") or []

        if not isinstance(source_paths, list):
            source_paths = []

        implementation_paths = []

        for path in source_paths:
            if not isinstance(path, str):
                continue

            try:
                path = self.validate_file_path(path)
            except GitHubAgentError:
                continue

            if path in blobs and self._is_implementation_file(path):
                implementation_paths.append(path)

        # Supplement RAPMM paths with eligible source files from the tree.
        # This avoids treating manifests as implementation source files.
        tree_implementation_paths = [
            path
            for path in blobs
            if self._is_implementation_file(path)
        ]

        implementation_paths = sorted(set(
            implementation_paths + tree_implementation_paths
        ))

        documentation_paths = sorted(set(documentation_paths))
        configuration_paths = sorted(set(configuration_paths))

        prioritized_paths = list(dict.fromkeys(
            documentation_paths
            + configuration_paths
            + implementation_paths
        ))

        selected_paths = []
        skipped_paths = []
        estimated_bytes = 0

        for path in prioritized_paths:
            if len(selected_paths) >= max_files:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "Maximum documentation context file count reached.",
                })
                continue

            size = blobs[path].get("size")

            if not isinstance(size, int) or size < 0:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "File size unavailable.",
                })
                continue

            if size > self.max_file_size:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "File exceeds individual file-size limit.",
                })
                continue

            if estimated_bytes + size > max_total_bytes:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "Total documentation retrieval budget exceeded.",
                })
                continue

            selected_paths.append(path)
            estimated_bytes += size

        if not selected_paths:
            raise GitHubAgentError(
                "No eligible documentation, configuration or "
                "implementation files were found within retrieval limits."
            )

        result = await self.fetch_multiple_files(
            repository=repository,
            snapshot=snapshot,
            file_paths=selected_paths,
        )

        retrieved_paths = {
            item["file_path"] for item in result["files"]
        }

        failed_paths = {
            item["file_path"] for item in result["failures"]
        }

        root_readme_names = {
            "readme",
            "readme.md",
            "readme.mdx",
            "readme.rst",
            "readme.txt",
        }

        root_readmes = [
            path
            for path in blobs
            if "/" not in path and path.lower() in root_readme_names
        ]

        skipped_path_names = {
            item["file_path"] for item in skipped_paths
        }

        result.update({
            "retrieval_mode": "documentation_tree",
            "tree_commit_sha": commit_sha,
            "tree_truncated": False,
            "discovery_complete": True,
            "discovered_directories": directories,
            "documentation_paths": documentation_paths,
            "configuration_paths": configuration_paths,
            "implementation_paths": implementation_paths,
            "retrieved_documentation_paths": [
                path for path in documentation_paths
                if path in retrieved_paths
            ],
            "failed_documentation_paths": [
                path for path in failed_paths
                if path in documentation_paths
            ],
            "retrieved_configuration_paths": [
                path for path in configuration_paths
                if path in retrieved_paths
            ],
            "retrieved_implementation_paths": [
                path for path in implementation_paths
                if path in retrieved_paths
            ],
            "skipped_paths": skipped_paths,
            "root_readme": {
                "present_in_repository": bool(root_readmes),
                "paths": root_readmes,
                "retrieved_paths": [
                    path for path in root_readmes
                    if path in retrieved_paths
                ],
                "retrieval_failed_paths": [
                    path for path in root_readmes
                    if path in failed_paths
                ],
                "not_retrieved_due_to_limits": [
                    path for path in root_readmes
                    if path in skipped_path_names
                ],
            },
            "estimated_selected_bytes": estimated_bytes,
            "max_total_bytes": max_total_bytes,
        })

        logger.info(
            "Documentation retrieval completed | "
            "Documentation=%d | Configuration=%d | "
            "Implementation=%d | Retrieved=%d | Failed=%d",
            len(documentation_paths),
            len(configuration_paths),
            len(implementation_paths),
            result["retrieved_files"],
            result["failed_files"],
        )

        if not result["files"]:
            raise GitHubAgentError(
                "Documentation retrieval returned no files."
            )

        return result

    # --------------------------------------------------
    # TEST-SPECIFIC REPOSITORY RETRIEVAL
    # --------------------------------------------------

    async def fetch_test_context_files(
        self,
        repository,
        snapshot,
        assembled_context: dict,
        max_files: int = 40,
        max_total_bytes: int = 60_000,
    ) -> dict:
        """
        Discover and retrieve test files, useful test configuration,
        dependency manifests and implementation source files, including
        Solidity contracts. Lockfiles are excluded from the byte budget.

        All files are fetched at the exact snapshot commit.

        Complete test discovery is reported only when GitHub
        returns a non-truncated repository tree.
        """

        self._validate_context_provenance(
            repository,
            snapshot,
            assembled_context,
        )

        if not 1 <= max_files <= 60:
            raise GitHubAgentError(
                "max_files must be between 1 and 60."
            )

        if max_total_bytes < 1:
            raise GitHubAgentError(
                "max_total_bytes must be positive."
            )

        blobs, directories, commit_sha = await self._get_snapshot_tree(
            repository,
            snapshot,
        )

        # 1. Discover test files using repository-wide patterns.
        test_paths = sorted(
            path
            for path in blobs
            if self._is_test_file(path)
        )

        # 2. Discover test configuration and dependency manifests.
        configuration_paths = sorted(
            path
            for path in blobs
            if self._is_test_configuration(path)
        )

        # Include additional build/test configuration files.
        additional_configuration_paths = sorted(
            path
            for path in blobs
            if self._is_configuration_or_manifest(path)
        )

        configuration_paths = sorted(set(
            configuration_paths + additional_configuration_paths
        ))

        # 3. Identify implementation files from RAPMM source paths.
        source_paths = assembled_context.get("source_paths") or []

        if not isinstance(source_paths, list):
            source_paths = []

        rapmm_implementation_paths = []

        for path in source_paths:
            if not isinstance(path, str):
                continue

            try:
                path = self.validate_file_path(path)
            except GitHubAgentError:
                continue

            if path in blobs and self._is_implementation_file(path):
                rapmm_implementation_paths.append(path)

        # 4. Supplement missing source paths from the exact GitHub tree.
        tree_implementation_paths = [
            path
            for path in blobs
            if self._is_implementation_file(path)
        ]

        implementation_paths = sorted(set(
            rapmm_implementation_paths + tree_implementation_paths
        ))

        # Do not classify configuration files or manifests as source code.
        implementation_paths = [
            path
            for path in implementation_paths
            if (
                path not in configuration_paths
                and self._is_implementation_file(path)
            )
        ]

        # 5. Prioritize test files, useful manifests/configuration, then
        # implementation files whose basenames match discovered test files.
        # Lockfiles are excluded by _is_configuration_or_manifest because
        # they consume the byte budget without helping source-level analysis.
        def source_stem(path: str) -> str:
            filename = self._filename(path)
            if "." in filename:
                filename = filename.rsplit(".", 1)[0]
            for suffix in (
                ".test", ".spec", "-test", "_test", "-spec", "_spec",
            ):
                if filename.endswith(suffix):
                    filename = filename[:-len(suffix)]
            if filename.startswith(("test-", "test_")):
                filename = filename[5:]
            return "".join(char for char in filename if char.isalnum())

        test_stems = {
            source_stem(path)
            for path in test_paths
            if source_stem(path)
        }

        related_implementation_paths = []
        remaining_implementation_paths = []

        for path in implementation_paths:
            if source_stem(path) in test_stems:
                related_implementation_paths.append(path)
            else:
                remaining_implementation_paths.append(path)

        prioritized_paths = list(dict.fromkeys(
            test_paths
            + configuration_paths
            + sorted(related_implementation_paths)
            + sorted(remaining_implementation_paths)
        ))

        selected_paths = []
        skipped_paths = []
        estimated_bytes = 0

        for path in prioritized_paths:
            if len(selected_paths) >= max_files:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "Maximum test context file count reached.",
                })
                continue

            size = blobs[path].get("size")

            if not isinstance(size, int) or size < 0:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "File size unavailable; excluded from bounded retrieval.",
                })
                continue

            if size > self.max_file_size:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "File exceeds individual file-size limit.",
                })
                continue

            if estimated_bytes + size > max_total_bytes:
                skipped_paths.append({
                    "file_path": path,
                    "reason": "Total test context byte budget exceeded.",
                })
                continue

            selected_paths.append(path)
            estimated_bytes += size

        if not selected_paths:
            raise GitHubAgentError(
                "No eligible test, configuration or implementation "
                "files were found within retrieval limits."
            )

        # 6. Retrieve from the exact snapshot commit.
        result = await self.fetch_multiple_files(
            repository=repository,
            snapshot=snapshot,
            file_paths=selected_paths,
        )

        retrieved_paths = {
            item["file_path"] for item in result["files"]
        }

        failed_paths = {
            item["file_path"] for item in result["failures"]
        }

        skipped_path_names = {
            item["file_path"] for item in skipped_paths
        }

        retrieved_test_paths = [
            path for path in test_paths
            if path in retrieved_paths
        ]

        failed_test_paths = [
            path for path in test_paths
            if path in failed_paths
        ]

        skipped_test_paths = [
            path for path in test_paths
            if path in skipped_path_names
        ]

        result.update({
            "retrieval_mode": "test_tree",
            "retrieval_strategy": "test",
            "tree_commit_sha": commit_sha,
            "tree_truncated": False,
            "discovery_complete": True,

            # Directory metadata is deliberately separate from file paths.
            "discovered_directories": directories,

            "test_paths": test_paths,
            "configuration_paths": configuration_paths,
            "implementation_paths": implementation_paths,

            "retrieved_test_paths": retrieved_test_paths,
            "failed_test_paths": failed_test_paths,
            "skipped_test_paths": skipped_test_paths,

            "retrieved_configuration_paths": [
                path for path in configuration_paths
                if path in retrieved_paths
            ],

            "failed_configuration_paths": [
                path for path in configuration_paths
                if path in failed_paths
            ],

            "retrieved_implementation_paths": [
                path for path in implementation_paths
                if path in retrieved_paths
            ],

            "failed_implementation_paths": [
                path for path in implementation_paths
                if path in failed_paths
            ],

            "skipped_implementation_paths": [
                path for path in implementation_paths
                if path in skipped_path_names
            ],

            "skipped_paths": skipped_paths,
            "estimated_selected_bytes": estimated_bytes,
            "max_total_bytes": max_total_bytes,

            "discovery_counts": {
                "test_files": len(test_paths),
                "configuration_files": len(configuration_paths),
                "implementation_files": len(implementation_paths),
                "directories": len(directories),
            },
        })

        logger.info(
            "Test retrieval completed | "
            "Discovered tests=%d | Retrieved tests=%d | "
            "Failed tests=%d | Configuration=%d | "
            "Implementation=%d | Total retrieved=%d",
            len(test_paths),
            len(retrieved_test_paths),
            len(failed_test_paths),
            len(configuration_paths),
            len(implementation_paths),
            result["retrieved_files"],
        )

        if not result["files"]:
            raise GitHubAgentError(
                "Test retrieval returned no files."
            )

        return result
