
import asyncio
from getpass import getpass

from app.github.client import GitHubClient


async def main():
    token = getpass("GitHub token: ")

    github = GitHubClient(access_token=token)

    owner = "shashin192"
    repo = "AI-farming"
    branch = "main"

    files_to_test = [
        "farmerAgent.js",
        "marketAgent.js",
        "weatherAgent.js",
        "database.js",
    ]

    for path in files_to_test:
        print(f"\n{'=' * 60}")
        print(f"FILE: {path}")
        print("=" * 60)

        try:
            content = await github.get_file_content(
                owner=owner,
                repo=repo,
                path=path,
                branch=branch,
            )

            print("Retrieval successful!")
            print(f"File size: {len(content)} characters")
            print("\nSource preview:")
            print(content[:1000])

        except Exception as error:
            print(f"Failed to retrieve {path}: {error}")


if __name__ == "__main__":
    asyncio.run(main())
