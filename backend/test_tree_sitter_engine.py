
import tree_sitter_javascript

from app.analyzers.engines.tree_sitter_engine import (
    TreeSitterEngine,
)


engine = TreeSitterEngine(tree_sitter_javascript)

sample_code = """
function calculatePrice(price, tax) {
    return price + (price * tax);
}

const greet = (name) => {
    return `Hello ${name}`;
};

class Product {
    constructor(name) {
        this.name = name;
    }
}
"""

result = engine.parse(sample_code)

print("\nTREE-SITTER ENGINE TEST")
print("=" * 40)

print("Root node:", result["root_type"])
print("Syntax errors:", result["has_syntax_errors"])
print("Error count:", result["error_count"])
print("Total AST nodes:", result["node_count"])
print("Line count:", result["line_count"])

print("\nNode types:")
for node_type, count in sorted(result["node_types"].items()):
    print(f"{node_type}: {count}")

print("\nSyntax errors:")
for error in result["errors"]:
    print(error)
