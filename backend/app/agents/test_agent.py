
import json
import logging
import posixpath
import re
from typing import Any

from pydantic import ValidationError

from app.prompt.prompts import get_prompt
from app.schemas.test_findings import TestAnalysisResult
from app.services.agent_memory_service import AgentMemoryService
from app.services.llm_service import LLMService, LLMServiceError
from app.services.repository_context_service import RepositoryContextService


logger = logging.getLogger(__name__)


class TestAgentError(Exception):
    """Controlled Test Agent failure."""


class TestAgent:

    IMPLEMENTATION_EXTENSIONS = {
        ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx",
        ".mjs", ".cjs", ".mts", ".cts", ".sol", ".go",
        ".rs", ".java", ".cs", ".cpp", ".c", ".h", ".hpp",
        ".php", ".rb", ".swift", ".kt", ".kts", ".vue",
        ".svelte", ".scala", ".dart", ".ex", ".exs",
        ".erl", ".lua", ".pl", ".r",
    }

    CONFIGURATION_FILES = {
        "package.json", "package-lock.json", "pnpm-lock.yaml",
        "yarn.lock", "bun.lock", "bun.lockb", "pyproject.toml",
        "poetry.lock", "pipfile", "pipfile.lock", "pytest.ini",
        "tox.ini", "setup.cfg", "requirements.txt",
        "requirements-dev.txt", "requirements-test.txt",
        "tsconfig.json", "jsconfig.json", "jest.config.js",
        "jest.config.ts", "vitest.config.js", "vitest.config.ts",
        "playwright.config.js", "playwright.config.ts",
        "cypress.config.js", "cypress.config.ts",
        "hardhat.config.js", "hardhat.config.ts", "foundry.toml",
        "postcss.config.js", "postcss.config.cjs",
        "postcss.config.mjs", "tailwind.config.js",
        "tailwind.config.ts", "vite.config.js", "vite.config.ts",
        "next.config.js", "next.config.ts", "webpack.config.js",
        "babel.config.js", "eslint.config.js", "makefile",
        "dockerfile", "docker-compose.yml", "docker-compose.yaml",
        "compose.yml", "compose.yaml", "go.mod", "go.sum",
        "cargo.toml", "composer.json", "composer.lock",
        "gemfile", "gemfile.lock",
    }

    TEST_DIRECTORIES = {
        "test", "tests", "__tests__", "spec", "specs", "testing",
    }

    DEPLOYMENT_FILENAMES = {
        "deploy.js", "deploy.ts", "deploy.py",
        "deployment.js", "deployment.ts", "deployment.py",
    }

    # These categories make claims about missing or insufficient test
    # coverage. They require evidence from the implementation being tested;
    # a test file alone cannot establish that an implementation behavior
    # exists or that a test for it is missing.
    IMPLEMENTATION_EVIDENCE_CATEGORIES = {
        "missing_test",
        "untested_edge_case",
        "untested_error_path",
        "boundary_condition",
    }

    # A mismatch is a relationship claim: evidence from both sides is
    # required before the agent can accept it.
    TEST_AND_IMPLEMENTATION_EVIDENCE_CATEGORIES = {
        "test_implementation_mismatch",
    }

    # These findings describe defects or risks in the test itself, so at
    # least one verified test-source excerpt is required.
    TEST_EVIDENCE_CATEGORIES = {
        "weak_assertion",
        "incorrect_test",
        "mocking_issue",
        "fixture_issue",
        "test_isolation",
        "flaky_test_risk",
    }

    def __init__(
        self,
        db: Any,
        github_client: Any,
        repository: Any,
        snapshot: Any,
        llm_service: LLMService,
    ):
        self.db = db
        self.github_client = github_client
        self.repository = repository
        self.snapshot = snapshot
        self.llm_service = llm_service

        self.context_service = RepositoryContextService(
            db=db,
            github_client=github_client,
        )
        self.memory_service = AgentMemoryService(db)

    # ---------------------------------------------------------
    # JSON PARSING
    # ---------------------------------------------------------

    @staticmethod
    def _extract_json(response: Any) -> dict:

        if isinstance(response, dict):
            return response

        if not isinstance(response, str):
            raise TestAgentError(
                "LLM returned an unsupported response type."
            )

        cleaned = response.strip()

        cleaned = re.sub(
            r"^\s*```(?:json)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s*```\s*$", "", cleaned)

        try:
            data = json.loads(cleaned)

        except json.JSONDecodeError:

            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start < 0 or end <= start:
                raise TestAgentError(
                    "LLM returned invalid JSON."
                )

            try:
                data = json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError as exc:
                raise TestAgentError(
                    "LLM returned invalid JSON."
                ) from exc

        if not isinstance(data, dict):
            raise TestAgentError(
                "LLM response must be a JSON object."
            )

        return data

    # ---------------------------------------------------------
    # PATH AND CODE NORMALIZATION
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_path(path: str) -> str:

        if not isinstance(path, str):
            return ""

        path = path.replace("\\", "/").strip()

        while path.startswith("./"):
            path = path[2:]

        return path

    @staticmethod
    def _normalize_code(code: str) -> str:
        return " ".join(code.split())

    @staticmethod
    def _get_source_path(item: dict) -> str:

        path = item.get("path") or item.get("file_path")

        if not isinstance(path, str):
            return ""

        return TestAgent._normalize_path(path)

    # ---------------------------------------------------------
    # FILE CLASSIFICATION
    # ---------------------------------------------------------

    @classmethod
    def _is_test_path(cls, path: str) -> bool:

        normalized = cls._normalize_path(path).lower()
        filename = normalized.rsplit("/", 1)[-1]
        parts = normalized.split("/")

        if any(
            part in cls.TEST_DIRECTORIES
            for part in parts[:-1]
        ):
            return True

        extension = (
            "." + filename.rsplit(".", 1)[-1]
            if "." in filename else ""
        )

        stem = filename[:-len(extension)] if extension else filename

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

        if extension in {
            ".js", ".jsx", ".ts", ".tsx",
            ".mjs", ".cjs", ".mts", ".cts",
        }:
            if (
                stem.startswith(("test-", "test_"))
                or stem.endswith((
                    ".test", ".spec", "-test", "_test",
                    "-spec", "_spec",
                ))
            ):
                return True

        if filename.endswith(("_test.go", "_test.rs")):
            return True

        if extension in {".java", ".kt", ".kts"}:
            if stem.startswith("test") or stem.endswith(
                ("test", "tests")
            ):
                return True

        if extension == ".cs" and stem.endswith(
            ("tests", "test")
        ):
            return True

        return extension == ".feature"

    @classmethod
    def _is_configuration_path(cls, path: str) -> bool:

        normalized = cls._normalize_path(path).lower()
        filename = normalized.rsplit("/", 1)[-1]

        if filename in cls.CONFIGURATION_FILES:
            return True

        prefixes = (
            "jest.config.", "vitest.config.",
            "playwright.config.", "cypress.config.",
            "postcss.config.", "tailwind.config.",
            "vite.config.", "next.config.",
            "webpack.config.", "babel.config.",
            "eslint.config.", ".mocharc.",
        )

        return filename.startswith(prefixes)

    @classmethod
    def _is_deployment_path(cls, path: str) -> bool:

        normalized = cls._normalize_path(path).lower()
        filename = normalized.rsplit("/", 1)[-1]
        parts = normalized.split("/")

        if filename in cls.DEPLOYMENT_FILENAMES:
            return True

        if "ignition" in parts and "modules" in parts:
            return True

        return False

    @classmethod
    def _is_implementation_path(cls, path: str) -> bool:

        normalized = cls._normalize_path(path).lower()

        if not normalized or normalized.endswith("/"):
            return False

        if cls._is_test_path(normalized):
            return False

        if cls._is_configuration_path(normalized):
            return False

        if cls._is_deployment_path(normalized):
            return False

        filename = normalized.rsplit("/", 1)[-1]

        if "." not in filename:
            return False

        extension = "." + filename.rsplit(".", 1)[-1]

        return extension in cls.IMPLEMENTATION_EXTENSIONS

    # ---------------------------------------------------------
    # LIMITATION DEDUPLICATION
    # ---------------------------------------------------------

    @staticmethod
    def _deduplicate_limitations(
        limitations: list[str],
    ) -> list[str]:

        cleaned = []

        for item in limitations:

            if not isinstance(item, str):
                continue

            item = item.strip()

            if not item:
                continue

            normalized = " ".join(item.lower().split())
            duplicate_index = None

            for index, existing in enumerate(cleaned):

                existing_normalized = (
                    " ".join(existing.lower().split())
                )

                if (
                    normalized == existing_normalized
                    or normalized in existing_normalized
                    or existing_normalized in normalized
                ):
                    duplicate_index = index
                    break

            if duplicate_index is None:
                cleaned.append(item)

            elif len(item) > len(cleaned[duplicate_index]):
                cleaned[duplicate_index] = item

        return cleaned

    # ---------------------------------------------------------
    # SUMMARY RECONCILIATION
    # ---------------------------------------------------------

    @staticmethod
    def _reconcile_analysis_after_validation(
        result: TestAnalysisResult,
        evidence_report: dict,
    ) -> TestAnalysisResult:
        """
        Ensure rejected findings cannot remain stated as
        confirmed weaknesses in the final analysis summary.

        This runs after source evidence validation.
        """

        rejected = int(
            evidence_report.get("rejected_findings", 0)
        )

        accepted = int(
            evidence_report.get("accepted_findings", 0)
        )

        if rejected > 0:

            if not result.findings:

                result.summary = (
                    "No evidence-backed testing weaknesses were "
                    "accepted from this analysis. The model proposed "
                    f"{rejected} finding(s), but all were rejected "
                    "by source evidence validation. The rejected "
                    "observations must not be treated as confirmed "
                    "testing gaps. Review the retrieved test and "
                    "implementation files for further analysis."
                )

            else:

                result.summary = (
                    f"{accepted} evidence-validated finding(s) "
                    "were retained. Additional model-generated "
                    f"finding(s) were rejected by source evidence "
                    "validation and are excluded from this summary."
                )

        elif not result.findings:

            # A summary with an empty findings list must not
            # introduce unsupported actionable weaknesses.
            result.summary = (
                "No evidence-backed testing weaknesses were "
                "established from the retrieved files. This does "
                "not establish complete repository-wide test "
                "coverage. Refer to the limitations for the "
                "retrieval scope and unavailable source files."
            )

        return result

    # ---------------------------------------------------------
    # ANALYSIS METADATA
    # ---------------------------------------------------------

    @classmethod
    def _populate_analysis_metadata(
        cls,
        result: TestAnalysisResult,
        source_files: list[dict],
        test_retrieval: dict,
        source_failures: list,
        evidence_report: dict | None = None,
    ) -> TestAnalysisResult:

        retrieved_paths = set()

        for item in source_files:

            if not isinstance(item, dict):
                continue

            path = cls._get_source_path(item)
            content = item.get("content")

            if path and isinstance(content, str):
                retrieved_paths.add(path)

        def get_paths(key: str) -> set[str]:

            values = test_retrieval.get(key, [])

            if not isinstance(values, list):
                return set()

            return {
                cls._normalize_path(path)
                for path in values
                if isinstance(path, str)
                and cls._normalize_path(path)
            }

        discovered_test_paths = get_paths("test_paths")
        retrieved_test_paths = get_paths("retrieved_test_paths")

        actual_test_paths = (
            retrieved_paths & retrieved_test_paths
        )

        if not actual_test_paths:
            actual_test_paths = (
                retrieved_paths & discovered_test_paths
            )

        model_test_paths = {
            cls._normalize_path(path)
            for path in result.test_files_analyzed
            if isinstance(path, str)
            and cls._normalize_path(path)
        }

        analyzed_test_paths = model_test_paths & actual_test_paths

        result.test_files_analyzed = sorted(analyzed_test_paths)

        retrieved_implementation_paths = get_paths(
            "retrieved_implementation_paths"
        )

        actual_implementation_paths = {
            path for path in retrieved_paths
            if cls._is_implementation_path(path)
        }

        if retrieved_implementation_paths:
            actual_implementation_paths &= (
                retrieved_implementation_paths
            )

        model_implementation_paths = {
            cls._normalize_path(path)
            for path in result.implementation_files_analyzed
            if isinstance(path, str)
            and cls._normalize_path(path)
        }

        analyzed_implementation_paths = (
            model_implementation_paths & actual_implementation_paths
        )

        result.implementation_files_analyzed = sorted(
            analyzed_implementation_paths
        )

        # -----------------------------------------------------
        # FILES NOT ANALYZED
        # -----------------------------------------------------

        known_file_paths = set(retrieved_paths)

        for key in (
            "test_paths",
            "configuration_paths",
            "implementation_paths",
            "failed_test_paths",
            "skipped_test_paths",
            "failed_configuration_paths",
            "failed_implementation_paths",
            "skipped_implementation_paths",
        ):
            known_file_paths.update(get_paths(key))

        skipped_entries = test_retrieval.get(
            "skipped_paths", []
        )

        if not isinstance(skipped_entries, list):
            skipped_entries = []

        not_analyzed_paths = set()

        # A file may have been fetched successfully but omitted from every
        # analysis batch. Such a file is retrieved, not analyzed.
        analyzed_source_paths = (
            set(result.test_files_analyzed)
            | set(result.implementation_files_analyzed)
        )
        not_analyzed_paths.update(
            path for path in retrieved_paths
            if path not in analyzed_source_paths
            and (
                cls._is_test_path(path)
                or cls._is_implementation_path(path)
            )
        )

        for path in result.files_not_analyzed:

            if not isinstance(path, str):
                continue

            normalized = cls._normalize_path(path)

            if (
                normalized
                and not normalized.endswith("/")
                and normalized not in retrieved_paths
                and (
                    not known_file_paths
                    or normalized in known_file_paths
                )
            ):
                not_analyzed_paths.add(normalized)

        for key in (
            "failed_test_paths",
            "skipped_test_paths",
            "failed_configuration_paths",
            "failed_implementation_paths",
            "skipped_implementation_paths",
        ):
            not_analyzed_paths.update(
                path for path in get_paths(key)
                if path not in retrieved_paths
            )

        for entry in skipped_entries:

            if not isinstance(entry, dict):
                continue

            path = cls._normalize_path(
                entry.get("file_path", "")
            )

            if path and path not in retrieved_paths:
                not_analyzed_paths.add(path)

        for failure in source_failures:

            if isinstance(failure, str):
                path = cls._normalize_path(failure)

            elif isinstance(failure, dict):
                path = cls._normalize_path(
                    failure.get("path")
                    or failure.get("file_path")
                    or ""
                )

            else:
                continue

            if (
                path
                and not path.endswith("/")
                and path not in retrieved_paths
            ):
                not_analyzed_paths.add(path)

        result.files_not_analyzed = sorted(
            not_analyzed_paths
        )

        # -----------------------------------------------------
        # LIMITATIONS
        # -----------------------------------------------------

        limitations = list(result.limitations)

        if test_retrieval.get("discovery_complete") is False:
            limitations.append(
                "Repository-tree discovery was incomplete. "
                "The retrieved test-file list cannot be treated "
                "as a complete repository-wide inventory."
            )

        if not result.test_files_analyzed:
            limitations.append(
                "No test files were successfully retrieved for analysis."
            )

        elif len(result.test_files_analyzed) == 1:
            limitations.append(
                "Only one test file was retrieved. "
                "Repository-wide test coverage cannot be established."
            )

        if not result.implementation_files_analyzed:
            limitations.append(
                "No implementation source files were retrieved. "
                "Test-to-implementation consistency could not be assessed."
            )

        rejected = 0

        if isinstance(evidence_report, dict):
            rejected = evidence_report.get(
                "rejected_findings", 0
            )

        if rejected:
            limitations.append(
                f"{rejected} model-generated finding(s) were rejected "
                "by source evidence validation and were excluded "
                "from accepted findings and the final summary."
            )

        result.limitations = cls._deduplicate_limitations(
            limitations
        )

        return result

    # ---------------------------------------------------------
    # EVIDENCE VERIFICATION
    # ---------------------------------------------------------

    @classmethod
    def _verify_code_evidence(
        cls,
        snippet: str,
        source: str,
        expected_line: int | None = None,
    ) -> bool:

        if not isinstance(snippet, str):
            return False

        if not isinstance(source, str):
            return False

        snippet = snippet.strip()

        if not snippet or not source:
            return False

        normalized_snippet = cls._normalize_code(snippet)
        normalized_source = cls._normalize_code(source)

        if not normalized_snippet or normalized_snippet not in normalized_source:
            return False

        # A supplied line number is a factual claim. Verify it against the
        # exact source text rather than silently ignoring it.
        if expected_line is not None:
            if not isinstance(expected_line, int) or expected_line < 1:
                return False
            exact_index = source.find(snippet)
            if exact_index < 0:
                return False
            actual_line = source.count("\n", 0, exact_index) + 1
            if actual_line != expected_line:
                return False

        return True

    # ---------------------------------------------------------
    # EVIDENCE VALIDATION
    # ---------------------------------------------------------

    def _validate_evidence(
        self,
        result: TestAnalysisResult,
        source_files: list[dict],
    ) -> tuple[TestAnalysisResult, dict]:

        source_map = {}
        duplicate_paths = set()

        for item in source_files:

            if not isinstance(item, dict):
                continue

            path = self._get_source_path(item)
            content = item.get("content")

            if not path or not isinstance(content, str):
                continue

            if path in source_map:
                duplicate_paths.add(path)
                continue

            source_map[path] = content

        for path in duplicate_paths:
            source_map.pop(path, None)

        accepted_findings = []
        rejected_findings = 0
        rejection_reasons = []

        for finding in result.findings:

            valid_evidence = []
            valid_evidence_paths = set()
            errors = []

            for evidence in finding.evidence:

                path = self._normalize_path(
                    evidence.file_path
                )

                if path in duplicate_paths:
                    errors.append(
                        f"Evidence path is ambiguous: {path}"
                    )
                    continue

                source = source_map.get(path)

                if source is None:
                    errors.append(
                        f"Evidence source was not retrieved: {path}"
                    )
                    continue

                if not self._verify_code_evidence(
                    evidence.code_snippet,
                    source,
                    evidence.line_number,
                ):
                    errors.append(
                        f"Evidence could not be verified: {path}"
                    )
                    continue

                valid_evidence.append(evidence)
                valid_evidence_paths.add(path)

            # Source authenticity is necessary but not sufficient. Enforce
            # category-specific source roles so a real snippet from a test
            # file cannot, by itself, prove a missing implementation test.
            category = finding.category
            implementation_evidence_paths = {
                path
                for path in valid_evidence_paths
                if self._is_implementation_path(path)
            }
            test_evidence_paths = {
                path
                for path in valid_evidence_paths
                if self._is_test_path(path)
            }

            if (
                category in self.IMPLEMENTATION_EVIDENCE_CATEGORIES
                and not implementation_evidence_paths
            ):
                errors.append(
                    "Finding category requires verified implementation "
                    "source evidence; test-file evidence alone cannot "
                    "establish the claimed testing gap."
                )

            if (
                category in self.TEST_EVIDENCE_CATEGORIES
                and not test_evidence_paths
            ):
                errors.append(
                    "Finding category requires verified test-source "
                    "evidence showing the test defect or risk."
                )

            if category in self.TEST_AND_IMPLEMENTATION_EVIDENCE_CATEGORIES:
                if not test_evidence_paths:
                    errors.append(
                        "Test/implementation mismatch requires verified "
                        "test-source evidence."
                    )
                if not implementation_evidence_paths:
                    errors.append(
                        "Test/implementation mismatch requires verified "
                        "implementation-source evidence."
                    )

            affected_paths = {
                self._normalize_path(path)
                for path in finding.affected_files
                if isinstance(path, str)
            }

            affected_paths.discard("")

            unavailable = affected_paths - set(source_map)

            if unavailable:
                errors.append(
                    "Affected files were not retrieved or have "
                    "ambiguous source paths: "
                    + ", ".join(sorted(unavailable))
                )

            if not valid_evidence:
                errors.append(
                    "Finding has no verifiable source evidence."
                )

            if errors:
                rejected_findings += 1
                rejection_reasons.extend(errors)
                continue

            finding.evidence = valid_evidence
            accepted_findings.append(finding)

        result.findings = accepted_findings

        report = {
            "total_findings": (
                len(accepted_findings) + rejected_findings
            ),
            "accepted_findings": len(accepted_findings),
            "rejected_findings": rejected_findings,
            "evidence_validation_passed": (
                rejected_findings == 0
            ),
            "ambiguous_source_paths": sorted(
                duplicate_paths
            ),
            "rejection_reasons": rejection_reasons,
        }

        return result, report

    # ---------------------------------------------------------
    # CONTEXT FORMATTING
    # ---------------------------------------------------------

    @classmethod
    def _format_source_files(
        cls,
        source_files: list[dict],
        max_total_chars: int = 14000,
        max_file_chars: int = 4500,
    ) -> str:
        """
        Build a bounded, test-focused source context.

        Test files are included first, followed by implementation files.
        Configuration, deployment, and unrelated files are omitted from
        the LLM prompt. The original source_files list is still retained
        separately for evidence verification and retrieval metadata.
        """

        candidates = []
        seen_paths = set()

        for item in source_files:
            if not isinstance(item, dict):
                continue

            path = cls._get_source_path(item)
            content = item.get("content")

            if not path or not isinstance(content, str) or path in seen_paths:
                continue

            seen_paths.add(path)

            if cls._is_test_path(path):
                priority = 0
            elif cls._is_implementation_path(path):
                priority = 1
            else:
                continue

            candidates.append((priority, path, content))

        candidates.sort(key=lambda entry: (entry[0], entry[1].lower()))

        sections = []
        remaining = max_total_chars

        for _priority, path, content in candidates:
            if remaining <= 0:
                break

            file_limit = min(max_file_chars, remaining)
            excerpt = content[:file_limit]
            was_truncated = len(content) > len(excerpt)

            section = (
                f"\n--- FILE: {path} ---\n"
                f"{excerpt}"
            )

            if was_truncated:
                section += (
                    "\n[FILE CONTENT TRUNCATED FOR PROMPT BUDGET; "
                    "do not infer behavior from omitted content.]"
                )

            section += "\n"
            if len(section) > remaining:
                section = section[:remaining]

            sections.append(section)
            remaining -= len(section)

        return "\n".join(sections) or (
            "No eligible test or implementation source files available."
        )

    @staticmethod
    def _format_knowledge(context: dict) -> str:

        records = context.get("context_records", [])
        sections = []

        for record in records:

            if not isinstance(record, dict):
                continue

            sections.append(
                f"{record.get('title', '')}\n"
                f"{record.get('content', '')}"
            )

        return "\n\n".join(sections) or (
            "No additional repository knowledge."
        )

    @staticmethod
    def _format_historical_findings(
        records: list[dict],
    ) -> str:

        if not records:
            return "No historical Test Agent findings."

        return json.dumps(
            records,
            default=str,
            indent=2,
        )


    # ---------------------------------------------------------
    # BOUNDED ANALYSIS BATCHES
    # ---------------------------------------------------------

    @classmethod
    def _build_analysis_batches(
        cls,
        source_files: list[dict],
        max_implementation_files: int = 2,
        max_implementation_chars: int = 5000,
    ) -> list[dict]:
        """Build relationship-aware test-analysis batches."""

        test_files = []
        implementation_files = []
        seen_paths = set()

        for item in source_files:
            if not isinstance(item, dict):
                continue
            file_path = cls._get_source_path(item)
            content = item.get("content")
            if not file_path or not isinstance(content, str) or file_path in seen_paths:
                continue
            seen_paths.add(file_path)
            normalized_item = {"path": file_path, "content": content}
            if cls._is_test_path(file_path):
                test_files.append(normalized_item)
            elif cls._is_implementation_path(file_path):
                implementation_files.append(normalized_item)

        test_files.sort(key=lambda item: item["path"].lower())
        implementation_files.sort(key=lambda item: item["path"].lower())

        def stem(path: str) -> str:
            filename = path.rsplit("/", 1)[-1].lower()
            if "." in filename:
                filename = filename.rsplit(".", 1)[0]
            for suffix in (".test", ".spec", "-test", "_test", "-spec", "_spec"):
                if filename.endswith(suffix):
                    filename = filename[:-len(suffix)]
            if filename.startswith(("test-", "test_")):
                filename = filename[5:]
            return re.sub(r"[^a-z0-9]", "", filename)

        def related_implementation_paths(test_item: dict) -> set[str]:
            test_path = test_item["path"]
            test_content = test_item["content"]
            test_stem = stem(test_path)
            related = set()

            # Matching module/contract/class names are a useful first signal.
            for implementation in implementation_files:
                if test_stem and stem(implementation["path"]) == test_stem:
                    related.add(implementation["path"])

            # Also use explicit imports and common contract-factory references.
            patterns = (
                r"(?:from\s*|import\s*\(?\s*|require\s*\(\s*)[\"']([^\"']+)[\"']",
                r"(?:getContractFactory|deployContract)\s*\(\s*[\"']([^\"']+)[\"']",
            )
            references = set()
            for pattern in patterns:
                references.update(re.findall(pattern, test_content))

            test_directory = posixpath.dirname(test_path)
            for reference in references:
                reference = reference.strip()
                if not reference:
                    continue
                reference_stem = stem(reference)
                if reference.startswith("."):
                    resolved = posixpath.normpath(posixpath.join(test_directory, reference))
                    for implementation in implementation_files:
                        candidate = implementation["path"]
                        if (
                            candidate == resolved
                            or candidate.startswith(resolved + ".")
                            or candidate.rsplit(".", 1)[0] == resolved
                        ):
                            related.add(candidate)

                for implementation in implementation_files:
                    candidate = implementation["path"]
                    if reference_stem and stem(candidate) == reference_stem:
                        related.add(candidate)
                    elif candidate.lower().endswith(reference.lower()):
                        related.add(candidate)

            return related

        batches = []
        paired_paths = set()

        # Analyse each test file with only implementation files that have a
        # plausible filename/import relationship to that test.
        for test_item in test_files:
            related_paths = related_implementation_paths(test_item)
            related_items = [
                item for item in implementation_files
                if item["path"] in related_paths
            ]
            selected_related = []
            used_chars = 0
            for item in related_items:
                size = len(item["content"])
                if len(selected_related) >= max_implementation_files:
                    continue
                if selected_related and used_chars + size > max_implementation_chars:
                    continue
                selected_related.append(item)
                used_chars += size
                paired_paths.add(item["path"])

            batches.append({
                "test_files": [test_item],
                "implementation_files": selected_related,
                "batch_kind": (
                    "test_and_related_implementation"
                    if selected_related else "test_only"
                ),
                "batch_number": len(batches) + 1,
            })

        # Remaining implementation files are analysed separately. The model
        # sees the test inventory, but not unrelated test-source excerpts.
        unpaired = [
            item for item in implementation_files
            if item["path"] not in paired_paths
        ]
        current_group = []
        current_chars = 0

        for item in unpaired:
            size = len(item["content"])
            if current_group and (
                len(current_group) >= max_implementation_files
                or current_chars + size > max_implementation_chars
            ):
                batches.append({
                    "test_files": [],
                    "implementation_files": current_group,
                    "batch_kind": "implementation_only",
                    "batch_number": len(batches) + 1,
                })
                current_group = []
                current_chars = 0
            current_group.append(item)
            current_chars += size

        if current_group:
            batches.append({
                "test_files": [],
                "implementation_files": current_group,
                "batch_kind": "implementation_only",
                "batch_number": len(batches) + 1,
            })

        return batches

    @classmethod
    def _get_batch_prompt_sources(
        cls,
        batch: dict,
        compact: bool = False,
    ) -> list[dict]:
        """
        Return exactly the source excerpts exposed by _format_analysis_batch.

        Evidence must be validated against the current LLM request, not every
        file fetched for the repository. This also mirrors per-category prompt
        budgets and truncation, including compact retries.
        """
        if compact:
            test_budget, test_limit = 9000, 9000
            implementation_budget, implementation_limit = 1200, 1200
        else:
            test_budget, test_limit = 9000, 9000
            implementation_budget, implementation_limit = 5000, 3000

        visible_sources = []

        def collect(files: list[dict], budget: int, per_file_limit: int) -> None:
            remaining = budget
            for item in files:
                if remaining <= 0:
                    break
                if not isinstance(item, dict):
                    continue
                path = item.get("path")
                content = item.get("content")
                if not isinstance(path, str) or not isinstance(content, str):
                    continue

                excerpt = content[:min(per_file_limit, remaining)]
                header = f"\\n--- FILE: {path} ---\\n"
                block = f"{header}{excerpt}\\n"
                if len(content) > len(excerpt):
                    block += (
                        "[FILE CONTENT TRUNCATED FOR PROMPT BUDGET. "
                        "Do not infer behavior from omitted content.]\\n"
                    )
                if len(block) > remaining:
                    block = block[:remaining]

                visible_length = max(0, min(len(excerpt), len(block) - len(header)))
                visible_content = excerpt[:visible_length]
                if visible_content:
                    visible_sources.append({
                        "path": path,
                        "file_path": path,
                        "content": visible_content,
                    })
                remaining -= len(block)

        collect(batch.get("test_files", []), test_budget, test_limit)
        collect(
            batch.get("implementation_files", []),
            implementation_budget,
            implementation_limit,
        )
        return visible_sources

    @classmethod
    def _format_analysis_batch(
        cls,
        batch: dict,
        compact: bool = False,
    ) -> str:
        """Format a batch and preserve complete small test files."""

        sections = []
        test_files = batch.get("test_files", [])
        implementation_files = batch.get("implementation_files", [])
        all_test_paths = batch.get("all_test_paths", []) or [
            item["path"]
            for item in test_files
            if isinstance(item, dict) and item.get("path")
        ]

        inventory_limit = 12 if compact else 20
        visible_paths = all_test_paths[:inventory_limit]
        inventory = (
            "\n".join(f"- {path}" for path in visible_paths)
            if visible_paths else "- No test files were retrieved."
        )
        if len(all_test_paths) > len(visible_paths):
            inventory += (
                f"\n- ... and {len(all_test_paths) - len(visible_paths)} "
                "additional discovered test path(s)."
            )

        sections.append(
            "DISCOVERED TEST-FILE INVENTORY (not proof of complete coverage):\n"
            + inventory
        )
        sections.append(
            "\nBATCH RELATIONSHIP: " + str(batch.get("batch_kind", "unspecified"))
        )

        if batch.get("batch_kind") == "test_only":
            sections.append(
                "\nRELATIONSHIP LIMITATION: No related implementation source "
                "was retrieved for this test. Do not claim a test-to-implementation "
                "mismatch or missing implementation behavior. You may describe "
                "a referenced module/contract as unavailable only if the test "
                "source explicitly names it; repository inventory metadata alone "
                "does not prove why the source is absent."
            )

        def append_files(heading: str, files: list[dict], budget: int, per_file_limit: int):
            sections.append(f"\n{heading}")
            remaining = budget
            for item in files:
                if remaining <= 0:
                    sections.append("[Additional files omitted from this batch.]")
                    break
                path = item["path"]
                content = item["content"]
                excerpt = content[:min(per_file_limit, remaining)]
                truncated = len(excerpt) < len(content)
                block = f"\n--- FILE: {path} ---\n{excerpt}\n"
                if truncated:
                    block += (
                        "[FILE CONTENT TRUNCATED FOR PROMPT BUDGET. "
                        "Do not infer behavior from omitted content.]\n"
                    )
                if len(block) > remaining:
                    block = block[:remaining]
                sections.append(block)
                remaining -= len(block)

        if compact:
            # Preserve test evidence during retries; reduce implementation context first.
            test_budget, test_limit = 9000, 9000
            implementation_budget, implementation_limit = 1200, 1200
        else:
            # Full small tests (including Lock.js) fit without the old 1,800
            # character cut-off. Larger files carry an explicit truncation note.
            test_budget, test_limit = 9000, 9000
            implementation_budget, implementation_limit = 5000, 3000

        append_files("TEST SOURCE EXCERPTS:", test_files, test_budget, test_limit)
        append_files(
            "IMPLEMENTATION SOURCE EXCERPTS:",
            implementation_files,
            implementation_budget,
            implementation_limit,
        )

        if not implementation_files:
            sections.append(
                "\nNo related implementation source files are included in this batch. "
                "Do not claim implementation behavior is untested based only on test evidence."
            )
        if not test_files:
            sections.append(
                "\nNo test source excerpts are included in this batch. The discovered "
                "test inventory is metadata only; do not claim those tests were inspected."
            )

        return "\n".join(sections)

    @staticmethod
    def _merge_batch_analyses(
        batch_results: list[TestAnalysisResult],
    ) -> TestAnalysisResult:
        """Merge per-batch model outputs before the single evidence pass."""

        findings = []
        seen_findings = set()
        test_paths = set()
        implementation_paths = set()
        not_analyzed_paths = set()
        limitations = []
        confidence_values = []

        for batch_result in batch_results:
            confidence_values.append(batch_result.overall_confidence)

            for finding in batch_result.findings:
                normalized_title = " ".join(
                    finding.title.lower().split()
                )
                affected = tuple(sorted(
                    TestAgent._normalize_path(path).lower()
                    for path in finding.affected_files
                ))
                deduplication_key = (
                    finding.category,
                    normalized_title,
                    affected,
                )

                if deduplication_key in seen_findings:
                    continue

                seen_findings.add(deduplication_key)
                findings.append(finding)

            test_paths.update(batch_result.test_files_analyzed)
            implementation_paths.update(
                batch_result.implementation_files_analyzed
            )
            not_analyzed_paths.update(batch_result.files_not_analyzed)
            limitations.extend(batch_result.limitations)

        # Keep the strongest few candidates. The source-evidence validator
        # remains the authority on whether any candidate is accepted.
        findings.sort(
            key=lambda finding: finding.confidence,
            reverse=True,
        )
        findings = findings[:3]

        average_confidence = (
            sum(confidence_values) / len(confidence_values)
            if confidence_values
            else 0.0
        )

        return TestAnalysisResult(
            summary=(
                f"Completed {len(batch_results)} bounded test-analysis "
                "batch(es). Findings are pending source-evidence validation."
            ),
            findings=findings,
            test_files_analyzed=sorted(test_paths),
            implementation_files_analyzed=sorted(implementation_paths),
            files_not_analyzed=sorted(not_analyzed_paths),
            limitations=TestAgent._deduplicate_limitations(limitations),
            overall_confidence=max(0.0, min(1.0, average_confidence)),
        )

    @staticmethod
    def _build_batch_response_schema() -> dict:
        """Return the Pydantic result schema with compact batch output limits."""
        schema = TestAnalysisResult.model_json_schema()

        array_limits = {
            "findings": 1,
            "evidence": 2,
            "affected_files": 3,
            "test_files_analyzed": 5,
            "implementation_files_analyzed": 5,
            "files_not_analyzed": 8,
            "limitations": 5,
        }
        string_limits = {
            "summary": 450,
            "title": 100,
            "description": 320,
            "testing_gap": 220,
            "suggested_test": 220,
            "code_snippet": 180,
            "explanation": 160,
        }

        def apply_limits(node: Any) -> None:
            if isinstance(node, dict):
                for key, value in list(node.items()):
                    if key == "properties" and isinstance(value, dict):
                        for property_name, property_schema in value.items():
                            if not isinstance(property_schema, dict):
                                continue
                            if property_name in array_limits:
                                property_schema["maxItems"] = min(
                                    property_schema.get("maxItems", array_limits[property_name]),
                                    array_limits[property_name],
                                )
                            if property_name in string_limits:
                                property_schema["maxLength"] = min(
                                    property_schema.get("maxLength", string_limits[property_name]),
                                    string_limits[property_name],
                                )
                    apply_limits(value)
            elif isinstance(node, list):
                for item in node:
                    apply_limits(item)

        apply_limits(schema)
        return schema

    @staticmethod
    def _describe_batch_error(exc: Exception) -> dict:
        """Normalize provider, parsing, and schema failures for API diagnostics."""
        if isinstance(exc, LLMServiceError):
            details = exc.to_dict() if hasattr(exc, "to_dict") else {
                "error_type": type(exc).__name__,
                "error_code": getattr(exc, "error_code", "llm_error"),
                "message": str(exc),
                "status_code": getattr(exc, "status_code", None),
                "request_id": getattr(exc, "request_id", None),
                "retryable": getattr(exc, "retryable", False),
            }
            details["failure_stage"] = "llm_provider"
            return details

        if isinstance(exc, ValidationError):
            return {
                "error_type": type(exc).__name__,
                "error_code": "response_schema_validation_failed",
                "failure_stage": "response_validation",
                "message": str(exc)[:1000],
                "retryable": False,
            }

        if isinstance(exc, (json.JSONDecodeError, TestAgentError)):
            return {
                "error_type": type(exc).__name__,
                "error_code": "response_parsing_failed",
                "failure_stage": "response_parsing",
                "message": str(exc)[:1000],
                "retryable": False,
            }

        return {
            "error_type": type(exc).__name__,
            "error_code": "batch_processing_failed",
            "failure_stage": "batch_processing",
            "message": str(exc)[:1000],
            "retryable": False,
        }

    # ---------------------------------------------------------
    # MAIN ANALYSIS
    # ---------------------------------------------------------

    async def analyze(self, user_request: str) -> dict:

        stage = "initialization"

        try:

            if (
                not isinstance(user_request, str)
                or not user_request.strip()
            ):
                raise TestAgentError(
                    "A valid test analysis request is required."
                )

            repository_id = str(self.repository.id)
            snapshot_id = str(self.snapshot.id)
            commit_sha = self.snapshot.commit_sha

            if (
                not isinstance(commit_sha, str)
                or not re.fullmatch(
                    r"[0-9a-fA-F]{40}",
                    commit_sha,
                )
            ):
                raise TestAgentError(
                    "The selected repository snapshot has an invalid commit SHA."
                )

            # A. REPOSITORY CONTEXT

            stage = "repository_context"

            context = await self.context_service.build_context(
                repository=self.repository,
                snapshot=self.snapshot,
                query=user_request,
                agent_type="test",
                top_k=12,
                max_context_chars=20000,
                retrieval_strategy="test",
            )

            source_files = context.get("source_files", [])

            if not isinstance(source_files, list) or not source_files:
                raise TestAgentError(
                    "No repository files were retrieved for test analysis."
                )

            # B. HISTORICAL MEMORY

            stage = "historical_memory"

            historical_findings = []

            try:
                historical_findings = (
                    self.memory_service.get_historical_findings(
                        repository_id=repository_id,
                        current_snapshot_id=snapshot_id,
                        agent_type="test",
                    )
                )

                if not isinstance(historical_findings, list):
                    historical_findings = []

            except Exception:
                logger.exception(
                    "Could not retrieve historical Test Agent findings."
                )

            # C. BUILD BOUNDED ANALYSIS BATCHES

            stage = "prompt_construction"

            batches = self._build_analysis_batches(source_files)
            test_retrieval_metadata = context.get("test_retrieval", {})
            if not isinstance(test_retrieval_metadata, dict):
                test_retrieval_metadata = {}
            discovered_test_paths = test_retrieval_metadata.get("test_paths", [])
            if not isinstance(discovered_test_paths, list):
                discovered_test_paths = []
            for batch in batches:
                batch["all_test_paths"] = discovered_test_paths

            if not batches:
                raise TestAgentError(
                    "No eligible test or implementation files were available "
                    "to construct Test Agent analysis batches."
                )

            base_user_template = get_prompt("test_agent_user")
            system_prompt = get_prompt("test_agent_system")

            # Keep repository knowledge and historical memory bounded too.
            repository_knowledge = self._format_knowledge(context)[:600]
            historical_context = self._format_historical_findings(
                historical_findings
            )[:500]

            system_prompt += (
                "\n\nBATCH CONSTRAINTS: Analyze only this batch. "
                "Return at most one finding and two concise evidence items. "
                "Keep every string short. Do not infer omitted source. "
                "Use exact paths and snippets only. Empty findings are valid."
            )

            batch_results = []
            successful_batch_numbers = set()
            failed_batches = []
            evidence_report = {
                "total_findings": 0,
                "accepted_findings": 0,
                "rejected_findings": 0,
                "evidence_validation_passed": True,
                "ambiguous_source_paths": [],
                "rejection_reasons": [],
                "batch_reports": [],
            }
            batch_response_schema = self._build_batch_response_schema()

            # D. RUN SMALL LLM ANALYSIS REQUESTS

            stage = "llm_analysis"

            logger.info(
                "Test Agent created %d bounded analysis batch(es). "
                "Retrieved source files=%d",
                len(batches),
                len(source_files),
            )

            for batch_index, batch in enumerate(batches, start=1):
                stage = f"llm_analysis_batch_{batch_index}"

                batch_source_context = self._format_analysis_batch(batch)
                batch_request = (
                    f"{user_request}\n\n"
                    f"ANALYSIS BATCH: {batch_index} of {len(batches)}\n"
                    "Analyze only the source excerpts supplied in this batch. "
                    "Do not assume files omitted from these excerpts have been inspected. "
                    "Return no more than one finding. If evidence is insufficient, "
                    "return an empty findings array."
                )

                user_prompt = base_user_template.format(
                    user_request=batch_request,
                    repository_context=repository_knowledge,
                    source_files=batch_source_context,
                    historical_findings=historical_context,
                )

                logger.info(
                    "Test Agent batch %d/%d prepared | System chars=%d | "
                    "User chars=%d | Test files=%d | Implementation files=%d",
                    batch_index,
                    len(batches),
                    len(system_prompt),
                    len(user_prompt),
                    len(batch.get("test_files", [])),
                    len(batch.get("implementation_files", [])),
                )

                used_compact_prompt = False
                try:
                    try:
                        response = await self.llm_service.generate(
                            system_prompt=system_prompt,
                            user_prompt=user_prompt,
                            temperature=0.1,
                            max_tokens=3072,
                            enable_thinking=False,
                            response_format={
                                "type": "json_schema",
                                "json_schema": {
                                    "name": "test_analysis_batch_result",
                                    "schema": batch_response_schema,
                                },
                            },
                        )
                    except LLMServiceError as first_exc:
                        first_details = self._describe_batch_error(first_exc)
                        if first_details.get("error_code") != "output_truncated":
                            raise

                        logger.warning(
                            "Test Agent batch %d/%d output was truncated; "
                            "retrying once with reduced source context.",
                            batch_index,
                            len(batches),
                        )

                        used_compact_prompt = True
                        compact_source_context = self._format_analysis_batch(
                            batch,
                            compact=True,
                        )
                        compact_request = (
                            f"{user_request}\n\n"
                            f"RETRY FOR BATCH {batch_index} OF {len(batches)}. "
                            "Use only the compact source excerpts below. "
                            "Return one concise finding at most, or no findings."
                        )
                        compact_user_prompt = base_user_template.format(
                            user_request=compact_request,
                            repository_context=repository_knowledge[:250],
                            source_files=compact_source_context,
                            historical_findings="Historical findings omitted "
                            "for this truncation retry.",
                        )
                        compact_system_prompt = (
                            system_prompt
                            + "\nRETRY: Output must be minimal JSON. "
                            "Use short strings, one finding maximum, two evidence "
                            "items maximum, and no narrative outside JSON."
                        )
                        response = await self.llm_service.generate(
                            system_prompt=compact_system_prompt,
                            user_prompt=compact_user_prompt,
                            temperature=0.0,
                            max_tokens=3072,
                            enable_thinking=False,
                            response_format={
                                "type": "json_schema",
                                "json_schema": {
                                    "name": "test_analysis_batch_retry_result",
                                    "schema": batch_response_schema,
                                },
                            },
                        )

                    result_data = self._extract_json(response)
                    batch_analysis = TestAnalysisResult.model_validate(
                        result_data
                    )

                    logger.info(
                        "Test Agent batch %d/%d completed | Findings=%d",
                        batch_index,
                        len(batches),
                        len(batch_analysis.findings),
                    )
                    prompt_sources = self._get_batch_prompt_sources(
                        batch,
                        compact=used_compact_prompt,
                    )
                    batch_analysis, batch_evidence_report = self._validate_evidence(
                        batch_analysis,
                        prompt_sources,
                    )
                    evidence_report["total_findings"] += (
                        batch_evidence_report["total_findings"]
                    )
                    evidence_report["accepted_findings"] += (
                        batch_evidence_report["accepted_findings"]
                    )
                    evidence_report["rejected_findings"] += (
                        batch_evidence_report["rejected_findings"]
                    )
                    evidence_report["evidence_validation_passed"] = (
                        evidence_report["evidence_validation_passed"]
                        and batch_evidence_report["evidence_validation_passed"]
                    )
                    evidence_report["ambiguous_source_paths"].extend(
                        batch_evidence_report["ambiguous_source_paths"]
                    )
                    evidence_report["rejection_reasons"].extend(
                        batch_evidence_report["rejection_reasons"]
                    )
                    evidence_report["batch_reports"].append({
                        "batch_number": batch_index,
                        **batch_evidence_report,
                    })

                    batch_results.append(batch_analysis)
                    successful_batch_numbers.add(batch_index)

                except Exception as batch_exc:
                    # Preserve the actual failure category and provider diagnostics.
                    # Request-wide configuration/auth/schema errors are not repeated
                    # against every remaining batch: stop after recording the first.
                    error_details = self._describe_batch_error(batch_exc)
                    logger.exception(
                        "Test Agent batch %d/%d failed | error_code=%s | failure_stage=%s",
                        batch_index,
                        len(batches),
                        error_details.get("error_code"),
                        error_details.get("failure_stage"),
                    )
                    failed_batches.append({
                        "batch_number": batch_index,
                        **error_details,
                    })

                    status_code = error_details.get("status_code")
                    non_retryable_provider_error = (
                        error_details.get("failure_stage") == "llm_provider"
                        and status_code is not None
                        and status_code not in LLMService.TRANSIENT_HTTP_STATUS_CODES
                    )
                    if non_retryable_provider_error:
                        logger.error(
                            "Stopping Test Agent batch execution because NVIDIA returned "
                            "a non-retryable HTTP %s error. Further batches would repeat "
                            "the same request-level failure.",
                            status_code,
                        )
                        break
                    continue

            if not batch_results:
                failure_summary = "; ".join(
                    f"batch {item['batch_number']} [{item.get('error_code', 'unknown')}]: "
                    f"{item.get('message', 'Unknown failure')}"
                    + (
                        f" (HTTP {item['status_code']}, request_id={item.get('request_id')})"
                        if item.get("status_code") is not None else ""
                    )
                    for item in failed_batches
                )
                raise TestAgentError(
                    "All Test Agent analysis batches failed. No findings were generated. "
                    "Underlying failure details: " + failure_summary
                )

            # E. MERGE BATCH RESULTS

            stage = "batch_aggregation"

            analysis = self._merge_batch_analyses(batch_results)

            # Report only files whose source excerpts were actually placed
            # into an LLM batch. An inventory entry alone is not inspected
            # source evidence, and retrieved-but-unbatched files are not
            # counted as analyzed.
            prompt_test_paths = {
                item["path"]
                for batch_index, batch in enumerate(batches, start=1)
                if batch_index in successful_batch_numbers
                for item in batch.get("test_files", [])
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            }
            prompt_implementation_paths = {
                item["path"]
                for batch_index, batch in enumerate(batches, start=1)
                if batch_index in successful_batch_numbers
                for item in batch.get("implementation_files", [])
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            }
            analysis.test_files_analyzed = sorted(prompt_test_paths)
            analysis.implementation_files_analyzed = sorted(
                prompt_implementation_paths
            )

            test_only_batches = [
                batch for batch in batches
                if batch.get("batch_kind") == "test_only"
            ]
            implementation_only_batches = [
                batch for batch in batches
                if batch.get("batch_kind") == "implementation_only"
            ]
            if test_only_batches:
                analysis.limitations.append(
                    f"{len(test_only_batches)} test batch(es) had no related "
                    "implementation source excerpt; those tests could not be "
                    "compared directly with implementation behavior."
                )
            if implementation_only_batches:
                analysis.limitations.append(
                    f"{len(implementation_only_batches)} implementation-only "
                    "batch(es) contained no test source excerpts; they cannot "
                    "establish test-to-implementation coverage."
                )

            logger.info(
                "Test Agent batch aggregation completed | Successful batches=%d | "
                "Failed batches=%d | Candidate findings=%d",
                len(batch_results),
                len(failed_batches),
                len(analysis.findings),
            )

            if failed_batches:
                failed_numbers = ", ".join(
                    str(item["batch_number"]) for item in failed_batches
                )
                analysis.limitations.append(
                    "Partial analysis: batch(es) " + failed_numbers +
                    " failed during LLM analysis. Findings cover only successfully "
                    "completed batches; unprocessed source areas must not be treated "
                    "as having no testing gaps."
                )

            # F. FINALIZE PER-BATCH SOURCE EVIDENCE VALIDATION

            stage = "evidence_validation"
            evidence_report["ambiguous_source_paths"] = sorted(
                set(evidence_report["ambiguous_source_paths"])
            )
            evidence_report["rejection_reasons"] = self._deduplicate_limitations(
                evidence_report["rejection_reasons"]
            )

            # G. SUMMARY RECONCILIATION

            stage = "summary_reconciliation"

            analysis = self._reconcile_analysis_after_validation(
                analysis,
                evidence_report,
            )

            # H. ANALYSIS METADATA

            stage = "analysis_metadata"

            test_retrieval = context.get("test_retrieval", {})

            if not isinstance(test_retrieval, dict):
                test_retrieval = {}

            source_failures = context.get("source_failures", [])

            if not isinstance(source_failures, list):
                source_failures = []

            analysis = self._populate_analysis_metadata(
                result=analysis,
                source_files=source_files,
                test_retrieval=test_retrieval,
                source_failures=source_failures,
                evidence_report=evidence_report,
            )

            # I. FINAL RESULT

            retrieval_incomplete = (
                test_retrieval.get("discovery_complete") is False
                or bool(test_retrieval.get("skipped_paths"))
                or bool(test_retrieval.get("failed_test_paths"))
                or bool(test_retrieval.get("skipped_test_paths"))
                or bool(test_retrieval.get("failed_implementation_paths"))
                or bool(test_retrieval.get("skipped_implementation_paths"))
                or bool(source_failures)
            )

            return {
                "success": True,
                "agent_type": "test",
                "repository_id": repository_id,
                "snapshot_id": snapshot_id,
                "commit_sha": commit_sha,
                "source_files_count": len(source_files),
                "historical_records_used": len(
                    historical_findings
                ),
                "analysis_status": "partial" if (failed_batches or retrieval_incomplete) else "complete",
                "batch_execution": {
                    "total_batches": len(batches),
                    "successful_batches": len(batch_results),
                    "failed_batches": failed_batches,
                },
                "analysis": analysis.model_dump(),
                "evidence_validation": evidence_report,
                "retrieval": {
                    "retrieval_method": context.get(
                        "retrieval_method"
                    ),
                    "source_paths": context.get(
                        "source_paths", []
                    ),
                    "source_failures": source_failures,
                    "test_retrieval": test_retrieval,
                    "analysis_batches": [
                        {
                            "batch_number": index + 1,
                            "batch_kind": batch.get("batch_kind", "unspecified"),
                            "status": (
                                "completed"
                                if index + 1 in successful_batch_numbers
                                else "failed"
                                if any(
                                    item.get("batch_number") == index + 1
                                    for item in failed_batches
                                )
                                else "not_run"
                            ),
                            "test_paths": [
                                item["path"] for item in batch.get("test_files", [])
                                if isinstance(item, dict) and item.get("path")
                            ],
                            "implementation_paths": [
                                item["path"] for item in batch.get("implementation_files", [])
                                if isinstance(item, dict) and item.get("path")
                            ],
                        }
                        for index, batch in enumerate(batches)
                    ],
                },
            }

        except TestAgentError:
            logger.exception(
                "Test Agent failed during stage '%s'.",
                stage,
            )
            raise

        except ValidationError as exc:

            validation_errors = exc.errors(
                include_input=False
            )

            logger.error(
                "Test Agent response validation failed:\n%s",
                json.dumps(
                    validation_errors,
                    indent=2,
                    default=str,
                ),
            )

            raise TestAgentError(
                "Test Agent returned an invalid analysis structure. "
                f"Validation errors: "
                f"{json.dumps(validation_errors, default=str)}"
            ) from exc

        except Exception as exc:

            logger.exception(
                "Test Agent failed during stage '%s'.",
                stage,
            )

            raise TestAgentError(
                f"Test Agent failed during {stage}."
            ) from exc
