
from collections import Counter
from typing import Any

from tree_sitter import Language, Parser


class TreeSitterEngine:
    """
    Reusable Tree-sitter parsing engine.

    Language-specific analyzers supply their grammar.
    This engine handles parsing and generic syntax-tree inspection.
    """


    def __init__(
        self,
        grammar_module: Any,
        grammar_function: str = "language",
    ):
        language_factory = getattr(grammar_module, grammar_function)
        self.language = Language(language_factory())
        self.parser = Parser(self.language)


    def parse(self, source_code: str) -> dict:
        source_bytes = source_code.encode("utf-8")
        tree = self.parser.parse(source_bytes)
        root = tree.root_node

        node_counts = Counter()
        error_nodes = []
        stack = [root]

        while stack:
            node = stack.pop()
            node_counts[node.type] += 1

            if node.type == "ERROR" or node.is_missing:
                error_nodes.append({
                    "type": node.type,
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                    "start_column": node.start_point.column,
                    "end_column": node.end_point.column,
                })

            stack.extend(reversed(node.children))

        return {
            "root_type": root.type,
            "has_syntax_errors": root.has_error,
            "error_count": len(error_nodes),
            "errors": error_nodes,
            "node_count": sum(node_counts.values()),
            "node_types": dict(node_counts),
            "line_count": len(source_bytes.splitlines()),
            "tree": tree,
        }
