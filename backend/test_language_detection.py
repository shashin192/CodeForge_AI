
from app.analyzers.detection import LanguageDetector
from app.analyzers.registry import analyzer_registry


detector = LanguageDetector()

test_files = [
    "farmerAgent.js",
    "backend/main.py",
    "frontend/App.tsx",
    "src/Application.java",
    "services/main.go",
    "src/lib.rs",
    "unknown/example.xyz",
]

for file_path in test_files:
    detected = detector.detect(file_path)

    language = detected["language"]

    if language:
        analyzer = analyzer_registry.get_analyzer(language)
        parser_available = analyzer is not None
    else:
        parser_available = False

    print({
        "file": file_path,
        "detected_language": language,
        "parser_available": parser_available,
        "confidence": detected["confidence"],
    })
