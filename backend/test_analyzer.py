
from app.analyzers.registry import analyzer_registry


source_code = """
function calculatePrice(quantity, price) {
    return quantity * price;
}

const greet = (name) => {
    return `Hello ${name}`;
};
"""

print("Supported languages:")
print(analyzer_registry.supported_languages())

print("\nJavaScript analysis:")

result = analyzer_registry.analyze(
    language="javascript",
    source_code=source_code,
)

print(result)

print("\nUnknown language fallback:")

unknown_result = analyzer_registry.analyze(
    language="unknown-language",
    source_code="some source code",
)

print(unknown_result)
