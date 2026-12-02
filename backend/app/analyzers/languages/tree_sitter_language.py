
from typing import Any

from app.analyzers.base import BaseAnalyzer
from app.analyzers.engines.tree_sitter_engine import TreeSitterEngine


class TreeSitterLanguageAnalyzer(BaseAnalyzer):
    """
    Generic structural analyzer for languages supported by Tree-sitter.

    Each language supplies its grammar and node-type mappings.
    """

    def __init__(
        self,
        grammar_module: Any,
        grammar_function: str,
        language_name: str,
        node_mapping: dict,
    ):
        self.language_name = language_name
        self.node_mapping = node_mapping
        self.engine = TreeSitterEngine(
            grammar_module,
            grammar_function=grammar_function,
        )

    def analyze(self, source_code: str) -> dict:
        parsed = self.engine.parse(source_code)
        tree = parsed["tree"]
        root = tree.root_node
        source_bytes = source_code.encode("utf-8")

        results = {
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "variables": [],
            "other_structures": [],
        }

        mapping = self.node_mapping

        def get_text(node):
            return source_bytes[
                node.start_byte:node.end_byte
            ].decode("utf-8", errors="replace")

        def get_name(node):
            """
            Try common identifier fields used by language grammars.
            """
            for field in (
                "name",
                "declarator",
                "type",
                "left",
                "path",
            ):
                child = node.child_by_field_name(field)

                if child:
                    # For declarators, prefer a nested identifier.
                    if child.type in {
                        "identifier",
                        "field_identifier",
                        "type_identifier",
                        "property_identifier",
                        "constant",
                    }:
                        return get_text(child)

                    for descendant in child.children:
                        if descendant.type in {
                            "identifier",
                            "field_identifier",
                            "type_identifier",
                            "property_identifier",
                            "constant",
                        }:
                            return get_text(descendant)

                    return get_text(child)

            return None

        def add_node(category, node):
            results[category].append({
                "name": get_name(node),
                "node_type": node.type,
                "line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "declaration": get_text(node),
            })

        stack = [root]

        while stack:
            node = stack.pop()

            if node.type in mapping.get("functions", set()):
                add_node("functions", node)

            elif node.type in mapping.get("classes", set()):
                add_node("classes", node)

            elif node.type in mapping.get("imports", set()):
                add_node("imports", node)

            elif node.type in mapping.get("exports", set()):
                add_node("exports", node)

            elif node.type in mapping.get("variables", set()):
                add_node("variables", node)

            stack.extend(reversed(node.children))

        statistics = {
            "function_count": len(results["functions"]),
            "class_count": len(results["classes"]),
            "import_count": len(results["imports"]),
            "export_count": len(results["exports"]),
            "variable_count": len(results["variables"]),
        }

        return {
            **results,
            "has_syntax_errors": parsed["has_syntax_errors"],
            "syntax_errors": parsed["errors"],
            "statistics": statistics,
            "language": self.language_name,
        }
