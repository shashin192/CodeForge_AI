
from pathlib import PurePosixPath


EXTENSION_MAP = {
    ".py": "python",
    ".pyw": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
    ".swift": "swift",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".scala": "scala",
    ".r": "r",
    ".sql": "sql",
    ".sh": "shell",
    ".bash": "shell",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".vue": "vue",
    ".svelte": "svelte",
    ".dart": "dart",
    ".lua": "lua",
    ".pl": "perl",
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hs": "haskell",
    ".ml": "ocaml",
    ".clj": "clojure",
    ".groovy": "groovy",
    ".m": "objective-c",
    ".mm": "objective-c",
    ".jl": "julia",
    ".ipynb": "jupyter",
}

FILENAME_MAP = {
    "dockerfile": "dockerfile",
    "makefile": "makefile",
    "jenkinsfile": "groovy",
    "gemfile": "ruby",
    "rakefile": "ruby",
    "procfile": "procfile",
}


class LanguageDetector:

    def detect(self, file_path: str) -> dict:
        """
        Detect the language of an individual repository file.
        """

        filename = PurePosixPath(file_path).name
        normalized_name = filename.lower()

        if normalized_name in FILENAME_MAP:
            return {
                "language": FILENAME_MAP[normalized_name],
                "confidence": "high",
                "method": "filename",
            }

        suffix = PurePosixPath(filename).suffix.lower()

        language = EXTENSION_MAP.get(suffix)

        if language:
            return {
                "language": language,
                "confidence": "high",
                "method": "extension",
            }

        return {
            "language": None,
            "confidence": "unknown",
            "method": "unsupported_or_unknown",
        }
