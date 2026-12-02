
import asyncio
from pathlib import PurePosixPath
from typing import Any

from app.analyzers.detection import LanguageDetector
from app.analyzers.registry import analyzer_registry


class RepositoryScanner:
    """
    Fetches repository files from GitHub, filters irrelevant files,
    detects languages and performs structural analysis.
    """

    MAX_FILES = 200
    MAX_FILE_SIZE = 1_000_000  # 1 MB per file
    MAX_CONCURRENT_REQUESTS = 5

    IGNORED_DIRECTORIES = {
        "node_modules",
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "dist",
        "build",
        "coverage",
        ".next",
        ".idea",
        ".vscode",
        "vendor",
        "target",
        "bin",
        "obj",
    }

    IGNORED_EXTENSIONS = {
        ".png", ".jpg", ".jpeg", ".gif", ".svg",
        ".ico", ".webp", ".mp4", ".mp3", ".wav",
        ".pdf", ".zip", ".gz", ".exe", ".dll",
        ".pyc", ".class", ".jar", ".woff", ".woff2",
        ".ttf", ".otf", ".lock",
    }

    SOURCE_EXTENSIONS = {
        ".py", ".pyw",
        ".js", ".jsx", ".mjs", ".cjs",
        ".ts", ".tsx",
        ".java",
        ".cpp", ".cc", ".cxx", ".c",
        ".go", ".rs", ".rb", ".php", ".cs",
        ".swift", ".kt", ".kts", ".scala",
        ".r", ".sql", ".sh", ".bash",
        ".html", ".css", ".scss",
        ".vue", ".svelte", ".dart", ".lua",
        ".pl", ".ex", ".exs", ".erl", ".hs",
        ".ml", ".clj", ".groovy", ".m", ".mm",
        ".jl", ".ipynb",
    }

    DOCUMENTATION_FILES = {
        "readme",
        "contributing",
        "changelog",
        "license",
        "authors",
        "code_of_conduct",
        "security",
    }

    MANIFEST_FILES = {
        "package.json",
        "requirements.txt",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "pipfile",
        "cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "composer.json",
        "gemfile",
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "makefile",
    }

    def __init__(self):
        self.language_detector = LanguageDetector()

    def should_ignore(self, file_path: str) -> bool:
        path = PurePosixPath(file_path)
        parts = {part.lower() for part in path.parts}

        if parts.intersection(self.IGNORED_DIRECTORIES):
            return True

        if path.suffix.lower() in self.IGNORED_EXTENSIONS:
            return True

        if path.name.lower() in {
            "package-lock.json",
            "yarn.lock",
            "pnpm-lock.yaml",
            "poetry.lock",
            "pipfile.lock",
            "cargo.lock",
            "composer.lock",
        }:
            return True

        return False

    def classify_file(self, file_path: str) -> dict[str, Any]:
        path = PurePosixPath(file_path)
        filename = path.name.lower()
        filename_without_extension = path.stem.lower()

        # Documentation
        if (
            filename_without_extension in self.DOCUMENTATION_FILES
            or filename.endswith(".md")
            or filename.endswith(".rst")
            or filename.endswith(".txt")
        ):
            return {
                "category": "documentation",
                "language": None,
                "parser_available": False,
                "status": "documentation_file",
            }

        # Project manifests and configuration files
        if filename in self.MANIFEST_FILES:
            return {
                "category": "manifest",
                "language": None,
                "parser_available": False,
                "status": "manifest_file",
            }

        # Source code
        if path.suffix.lower() in self.SOURCE_EXTENSIONS or filename in {
            "dockerfile",
            "makefile",
            "jenkinsfile",
        }:
            detection = self.language_detector.detect(file_path)
            language = detection["language"]

            parser_available = (
                analyzer_registry.get_analyzer(language) is not None
                if language
                else False
            )

            return {
                "category": "source_code",
                "language": language,
                "confidence": detection["confidence"],
                "detection_method": detection["method"],
                "parser_available": parser_available,
                "status": (
                    "structural_parser_available"
                    if parser_available
                    else "ai_fallback_required"
                    if language
                    else "unknown_language"
                ),
            }

        return {
            "category": "other",
            "language": None,
            "parser_available": False,
            "status": "unsupported_file_type",
        }

    async def scan_repository(
        self,
        github,
        owner: str,
        repo: str,
        branch: str = "main",
        ref: str | None = None,
    ) -> dict[str, Any]:

        report = {
            "repository": f"{owner}/{repo}",
            "branch": branch,
            "status": "started",
            "tree_truncated": False,
            "total_files_discovered": 0,
            "files_selected": 0,
            "files_ignored": 0,
            "files_analyzed": 0,
            "files_skipped": 0,
            "documentation": [],
            "manifests": [],
            "structural_analysis": [],
            "ai_candidates": [],
            "errors": [],
        }
        scan_ref = ref or branch

        # 1. Retrieve the repository tree
        try:
            tree_response = await github.get_repository_tree(
                owner, repo, scan_ref
            )
        except Exception as exc:
            report["status"] = "failed"
            report["errors"].append({
                "stage": "tree_retrieval",
                "error": str(exc),
            })
            return report

        report["tree_truncated"] = tree_response.get("truncated", False)

        tree_entries = tree_response.get("tree", [])

        blobs = [
            entry for entry in tree_entries
            if entry.get("type") == "blob"
        ]

        report["total_files_discovered"] = len(blobs)

        # 2. Filter and classify files
        selected_files = []

        for entry in blobs:
            path = entry.get("path")

            if not path:
                continue

            if self.should_ignore(path):
                report["files_ignored"] += 1
                continue

            classification = self.classify_file(path)

            if classification["category"] == "other":
                report["files_ignored"] += 1
                continue

            size = entry.get("size", 0)

            if size and size > self.MAX_FILE_SIZE:
                report["files_skipped"] += 1
                report["errors"].append({
                    "file": path,
                    "stage": "file_filtering",
                    "error": "File exceeds the 1 MB scanning limit",
                })
                continue

            selected_files.append({
                "path": path,
                "size": size,
                "classification": classification,
            })

        report["files_selected"] = len(selected_files)

        # 3. Limit initial scanning workload
        selected_files = selected_files[:self.MAX_FILES]

        semaphore = asyncio.Semaphore(self.MAX_CONCURRENT_REQUESTS)

        async def fetch_file(file_info):
            async with semaphore:
                try:
                    content = await github.get_file_content(
                        owner,
                        repo,
                        file_info["path"],
                        scan_ref,
                    )

                    return {
                        "file_info": file_info,
                        "content": content,
                        "error": None,
                    }

                except Exception as exc:
                    return {
                        "file_info": file_info,
                        "content": None,
                        "error": str(exc),
                    }

        # 4. Retrieve selected file contents concurrently
        fetched_files = await asyncio.gather(
            *(fetch_file(item) for item in selected_files)
        )

        # 5. Analyze retrieved files
        for result in fetched_files:
            file_info = result["file_info"]
            path = file_info["path"]
            classification = file_info["classification"]
            content = result["content"]

            if result["error"]:
                report["files_skipped"] += 1
                report["errors"].append({
                    "file": path,
                    "stage": "file_retrieval",
                    "error": result["error"],
                })
                continue

            if not isinstance(content, str):
                report["files_skipped"] += 1
                continue

            category = classification["category"]

            if category == "documentation":
                report["documentation"].append({
                    "file_path": path,
                    "content_length": len(content),
                    "status": "retrieved",
                })
                report["files_analyzed"] += 1
                continue

            if category == "manifest":
                report["manifests"].append({
                    "file_path": path,
                    "content_length": len(content),
                    "status": "retrieved",
                })
                report["files_analyzed"] += 1
                continue

            language = classification["language"]

            if classification["parser_available"]:
                try:
                    analysis = analyzer_registry.analyze(
                        language,
                        content,
                    )

                    report["structural_analysis"].append({
                        "file_path": path,
                        "language": language,
                        "analysis": analysis,
                    })

                    report["files_analyzed"] += 1

                except Exception as exc:
                    report["files_skipped"] += 1
                    report["errors"].append({
                        "file": path,
                        "stage": "structural_analysis",
                        "error": str(exc),
                    })

            else:
                # AI analysis is a future integration.
                # Do not claim semantic analysis has happened.
                report["ai_candidates"].append({
                    "file_path": path,
                    "language": language,
                    "content_length": len(content),
                    "status": classification["status"],
                })

        # 6. Finalize report
        report["status"] = (
            "completed_with_errors"
            if report["errors"]
            else "completed"
        )

        report["source_files_analyzed"] = len(
            report["structural_analysis"]
        )

        report["ai_candidate_count"] = len(
            report["ai_candidates"]
        )

        report["documentation_count"] = len(
            report["documentation"]
        )

        report["manifest_count"] = len(
            report["manifests"]
        )

        return report
