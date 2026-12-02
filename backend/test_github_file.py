
import asyncio
import os

from dotenv import load_dotenv

from app.github.client import GitHubClient


load_dotenv()

async def main():
    token = os.getenv("GITHUB_TOKEN")

    if not token:
        raise ValueError("GITHUB_TOKEN is missing from .env")

    client = GitHubClient(access_token=token)

    owner = "shashin192"
    repo = "AI-farming"

    commit_sha = "f405b8036f40b6fbaad5d089934a45e296ce8d95"

    path = "database.js"

    content = await client.get_file_content(
        owner=owner,
        repo=repo,
        path=path,
        ref=commit_sha,
    )

    print("GitHub file retrieval successful")
    print("Repository:", f"{owner}/{repo}")
    print("Commit:", commit_sha)
    print("File:", path)
    print("Characters retrieved:", len(content))
    print("\nFirst 500 characters:\n")
    print(content[:500])


if __name__ == "__main__":
    asyncio.run(main())
