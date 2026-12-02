
from tree_sitter import Language, Parser
import tree_sitter_javascript


class JavaScriptAnalyzer:

    def __init__(self):
        self.language = Language(tree_sitter_javascript.language())
        self.parser = Parser(self.language)

    def analyze(self, source_code: str) -> dict:
        source_bytes = source_code.encode("utf-8")
        tree = self.parser.parse(source_bytes)
        root = tree.root_node

        result = {
            "language": "JavaScript",
            "functions": [],
            "classes": [],
            "imports": [],
            "exports": [],
            "variables": [],
            "has_syntax_errors": root.has_error,
        }

        def get_text(node):
            return source_bytes[node.start_byte:node.end_byte].decode(
                "utf-8", errors="replace"
            )

        def visit(node):
            node_type = node.type

            if node_type in (
                "function_declaration",
                "generator_function_declaration",
            ):
                name_node = node.child_by_field_name("name")

                if name_node:
                    result["functions"].append({
                        "name": get_text(name_node),
                        "line": node.start_point.row + 1,
                    })

            elif node_type == "class_declaration":
                name_node = node.child_by_field_name("name")

                if name_node:
                    result["classes"].append({
                        "name": get_text(name_node),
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
            "variable_declaration_count": len(result["variables"]),
        }

        return result
