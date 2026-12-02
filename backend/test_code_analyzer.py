
import asyncio
import json
from getpass import getpass

from app.github.client import GitHubClient
from app.services.code_analyzer import JavaScriptAnalyzer


async def main():
    token = getpass("GitHub token: ")

    github = GitHubClient(access_token=token)
    analyzer = JavaScriptAnalyzer()

    files = [
        "farmerAgent.js",
        "marketAgent.js",
        "weatherAgent.js",
        "database.js",
    ]

    for path in files:
        print(f"\n{'=' * 60}")
        print(f"ANALYZING: {path}")
        print("=" * 60)

        source = await github.get_file_content(
            owner="shashin192",
            repo="AI-farming",
            path=path,
            branch="main",
        )

        analysis = analyzer.analyze(source)

        print(json.dumps(analysis, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
