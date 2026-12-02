
from tree_sitter import Language, Parser
import tree_sitter_javascript

from app.analyzers.base import BaseAnalyzer

import tree_sitter_javascript

from app.analyzers.engines.tree_sitter_engine import (
    TreeSitterEngine,
)
class JavaScriptAnalyzer(BaseAnalyzer):

    def __init__(self):
        self.engine = TreeSitterEngine(tree_sitter_javascript)

    def analyze(self, source_code: str) -> dict:
        source_bytes = source_code.encode("utf-8")
        parsed = self.engine.parse(source_code)
        tree = parsed["tree"]
        root = tree.root_node

        result = {
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "variables": [],
            "has_syntax_errors": root.has_error,
        }

        def get_text(node):
            return source_bytes[
                node.start_byte:node.end_byte
            ].decode("utf-8", errors="replace")

        def visit(node):
            node_type = node.type

            if node_type in (
                "function_declaration",
                "generator_function_declaration",
            ):
                name = node.child_by_field_name("name")

                result["functions"].append({
                    "name": get_text(name) if name else None,
                    "kind": "function",
                    "line": node.start_point.row + 1,
                })

            elif node_type == "arrow_function":
                result["functions"].append({
                    "name": None,
                    "kind": "arrow_function",
                    "line": node.start_point.row + 1,
                })

            elif node_type == "method_definition":
                name = node.child_by_field_name("name")

                result["functions"].append({
                    "name": get_text(name) if name else None,
                    "kind": "method",
                    "line": node.start_point.row + 1,
                })

            elif node_type == "class_declaration":
                name = node.child_by_field_name("name")

                result["classes"].append({
                    "name": get_text(name) if name else None,
                    "line": node.start_point.row + 1,
                })

            elif node_type == "import_statement":
                result["imports"].append({
                    "statement": get_text(node),
                    "line": node.start_point.row + 1,
                })

            elif node_type in (
                "export_statement",
                "export_default_declaration",
            ):
                result["exports"].append({
                    "statement": get_text(node),
                    "line": node.start_point.row + 1,
                })

            elif node_type in (
                "lexical_declaration",
                "variable_declaration",
            ):
                result["variables"].append({
                    "declaration": get_text(node),
                    "line": node.start_point.row + 1,
                })

            for child in node.children:
                visit(child)

        visit(root)

        result["statistics"] = {
            "function_count": len(result["functions"]),
            "class_count": len(result["classes"]),
            "import_count": len(result["imports"]),
            "export_count": len(result["exports"]),
            "variable_count": len(result["variables"]),
        }

        return result
