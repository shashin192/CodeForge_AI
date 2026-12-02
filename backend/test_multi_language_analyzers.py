
from app.analyzers.registry import analyzer_registry

samples = {
    "javascript": """
function greet(name) {
    return "Hello " + name;
}
""",
    "python": """
def greet(name):
    return f"Hello {name}"

class User:
    pass
""",
    "typescript": """
function greet(name: string): string {
    return `Hello ${name}`;
}

class User {
    name: string = "Test";
}
""",
    "tsx": """
import React from "react";

export default function App() {
    return <div>Hello</div>;
}
""",
    "java": """
class User {
    public void greet() {
        System.out.println("Hello");
    }
}
""",
    "c": """
#include <stdio.h>

int main() {
    printf("Hello");
    return 0;
}
""",
    "cpp": """
#include <iostream>

class User {
public:
    void greet() {
        std::cout << "Hello";
    }
};
""",
    "go": """
package main

import "fmt"

func greet() {
    fmt.Println("Hello")
}
""",
    "rust": """
fn greet() {
    println!("Hello");
}

struct User {
    name: String,
}
""",
}

print("\nMULTI-LANGUAGE ANALYZER TEST")
print("=" * 55)

for language, source in samples.items():
    print(f"\nTesting: {language}")

    analyzer = analyzer_registry.get_analyzer(language)

    if analyzer is None:
        print("FAILED: Analyzer not registered")
        continue

    try:
        result = analyzer_registry.analyze(language, source)

        structure = result.get("structure", {})
        stats = structure.get("statistics", {})

        print("Status:", result["status"])
        print("Syntax errors:", structure.get("has_syntax_errors"))
        print("Functions:", stats.get("function_count"))
        print("Classes/types:", stats.get("class_count"))
        print("Imports:", stats.get("import_count"))

    except Exception as exc:
        print("FAILED:", repr(exc))

print("\nREGISTERED LANGUAGES")
print(analyzer_registry.supported_languages())
