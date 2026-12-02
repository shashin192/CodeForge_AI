
from app.analyzers.base import BaseAnalyzer
from app.analyzers.languages.javascript import JavaScriptAnalyzer
from app.analyzers.languages.tree_sitter_language import (
    TreeSitterLanguageAnalyzer,
)

import tree_sitter_python
import tree_sitter_typescript
import tree_sitter_java
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_go
import tree_sitter_rust


class AnalyzerRegistry:
    def __init__(self):
        self._analyzers: dict[str, BaseAnalyzer] = {}

    def register(
        self,
        languages: list[str],
        analyzer: BaseAnalyzer,
    ) -> None:
        for language in languages:
            self._analyzers[language.lower()] = analyzer

    def get_analyzer(self, language: str) -> BaseAnalyzer | None:
        return self._analyzers.get(language.lower())

    def supported_languages(self) -> list[str]:
        return sorted(self._analyzers.keys())

    def analyze(self, language: str, source_code: str) -> dict:
        analyzer = self.get_analyzer(language)

        if analyzer is None:
            return {
                "language": language,
                "status": "structural_parser_unavailable",
                "requires_ai_analysis": True,
                "message": (
                    "No structural analyzer registered. "
                    "Route this source to the AI understanding engine."
                ),
            }

        return {
            "language": language,
            "status": "structural_analysis_completed",
            "requires_ai_analysis": True,
            "structure": analyzer.analyze(source_code),
        }


analyzer_registry = AnalyzerRegistry()

# Preserve the existing JavaScript analyzer.
javascript_analyzer = JavaScriptAnalyzer()
analyzer_registry.register(
    ["javascript", "js"],
    javascript_analyzer,
)

# Python
python_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_python,
    "language",
    "python",
    {
        "functions": {"function_definition"},
        "classes": {"class_definition"},
        "imports": {"import_statement", "import_from_statement"},
        "exports": set(),
        "variables": {"assignment", "augmented_assignment"},
    },
)
analyzer_registry.register(["python", "py"], python_analyzer)

# TypeScript
typescript_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_typescript,
    "language_typescript",
    "typescript",
    {
        "functions": {
            "function_declaration",
            "generator_function_declaration",
            "arrow_function",
            "method_definition",
        },
        "classes": {"class_declaration", "abstract_class_declaration"},
        "imports": {"import_statement"},
        "exports": {"export_statement"},
        "variables": {"lexical_declaration", "variable_declaration"},
    },
)
analyzer_registry.register(["typescript", "ts"], typescript_analyzer)

# TSX
tsx_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_typescript,
    "language_tsx",
    "tsx",
    {
        "functions": {
            "function_declaration",
            "arrow_function",
            "method_definition",
        },
        "classes": {"class_declaration"},
        "imports": {"import_statement"},
        "exports": {"export_statement"},
        "variables": {"lexical_declaration", "variable_declaration"},
    },
)
analyzer_registry.register(["tsx"], tsx_analyzer)

# Java
java_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_java,
    "language",
    "java",
    {
        "functions": {"method_declaration", "constructor_declaration"},
        "classes": {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
        },
        "imports": {"import_declaration"},
        "exports": set(),
        "variables": {"field_declaration", "local_variable_declaration"},
    },
)
analyzer_registry.register(["java"], java_analyzer)

# C
c_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_c,
    "language",
    "c",
    {
        "functions": {"function_definition"},
        "classes": {"struct_specifier", "union_specifier"},
        "imports": {"preproc_include"},
        "exports": set(),
        "variables": {
            "declaration",
            "field_declaration",
        },
    },
)
analyzer_registry.register(["c"], c_analyzer)

# C++
cpp_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_cpp,
    "language",
    "cpp",
    {
        "functions": {"function_definition"},
        "classes": {
            "class_specifier",
            "struct_specifier",
            "enum_specifier",
            "namespace_definition",
        },
        "imports": {"preproc_include"},
        "exports": set(),
        "variables": {"declaration", "field_declaration"},
    },
)
analyzer_registry.register(["cpp", "c++"], cpp_analyzer)

# Go
go_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_go,
    "language",
    "go",
    {
        "functions": {"function_declaration", "method_declaration"},
        "classes": {"type_declaration"},
        "imports": {"import_declaration"},
        "exports": set(),
        "variables": {
            "var_declaration",
            "short_var_declaration",
        },
    },
)
analyzer_registry.register(["go"], go_analyzer)

# Rust
rust_analyzer = TreeSitterLanguageAnalyzer(
    tree_sitter_rust,
    "language",
    "rust",
    {
        "functions": {"function_item"},
        "classes": {
            "struct_item",
            "enum_item",
            "trait_item",
            "impl_item",
        },
        "imports": {"use_declaration"},
        "exports": {"visibility_modifier"},
        "variables": {"let_declaration", "static_item", "const_item"},
    },
)
analyzer_registry.register(["rust", "rs"], rust_analyzer)
