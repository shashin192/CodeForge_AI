
from typing import Any
from urllib.parse import quote
import base64
import logging

import httpx


logger = logging.getLogger("codeforge.github")

GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"


class GitHubAPIError(Exception):
    """Raised when a GitHub API request fails."""


class GitHubClient:

    def __init__(self, access_token: str):
        if not access_token:
            raise ValueError("GitHub access token is required.")

        self.access_token = access_token

        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
        }

    # --------------------------------------------------
    # CORE HTTP REQUEST
    # --------------------------------------------------

    async def _request(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> Any:
        url = f"{GITHUB_API_BASE_URL}{endpoint}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    url,
                    headers=self.headers,
                    params=params,
                )

            if response.status_code >= 400:
                logger.error(
                    "GitHub API request failed: %s %s",
                    response.status_code,
                    endpoint,
                )

                raise GitHubAPIError(
                    f"GitHub API returned {response.status_code}: "
                    f"{response.text[:500]}"
                )

            if response.status_code == 204:
                return None

            return response.json()

        except httpx.RequestError as exc:
            logger.exception("GitHub network request failed")

            raise GitHubAPIError(
                f"Unable to communicate with GitHub: {exc}"
            ) from exc

        except ValueError as exc:
            raise GitHubAPIError(
                "GitHub returned an invalid JSON response."
            ) from exc

    # --------------------------------------------------
    # AUTHENTICATED USER
    # --------------------------------------------------

    async def get_authenticated_user(self) -> dict:
        """Verify authentication and retrieve the GitHub user."""

        user = await self._request("/user")

        return {
            "github_id": str(user["id"]),
            "username": user["login"],
            "name": user.get("name"),
            "email": user.get("email"),
            "avatar_url": user.get("avatar_url"),
            "html_url": user.get("html_url"),
        }

    # --------------------------------------------------
    # REPOSITORY DISCOVERY
    # --------------------------------------------------

    async def list_repositories(
        self,
        page: int = 1,
        per_page: int = 100,
    ) -> list[dict]:
        """Retrieve one page of repositories accessible to the user."""

        if page < 1:
            raise ValueError("Page must be at least 1.")

        if not 1 <= per_page <= 100:
            raise ValueError("per_page must be between 1 and 100.")

        repositories = await self._request(
            "/user/repos",
            params={
                "visibility": "all",
                "affiliation": "owner,collaborator,organization_member",
                "sort": "updated",
                "direction": "desc",
                "per_page": per_page,
                "page": page,
            },
        )

        return repositories

    async def get_repository_metadata(
        self,
        owner: str,
        repo: str,
    ) -> dict:
        """Retrieve basic repository metadata."""

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        return await self._request(
            f"/repos/{owner}/{repo}"
        )

    async def get_repository_languages(
        self,
        owner: str,
        repo: str,
    ) -> dict:
        """Retrieve programming language distribution."""

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        return await self._request(
            f"/repos/{owner}/{repo}/languages"
        )

    # --------------------------------------------------
    # COMMIT OPERATIONS
    # --------------------------------------------------

    async def get_latest_commit(
        self,
        owner: str,
        repo: str,
        branch: str = "main",
    ) -> dict:
        """Retrieve the latest commit for a branch."""

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")
        branch = quote(branch, safe="")

        return await self._request(
            f"/repos/{owner}/{repo}/commits/{branch}"
        )

    async def compare_commits(
        self,
        owner: str,
        repo: str,
        base: str,
        head: str,
        page: int = 1,
        per_page: int = 100,
    ) -> dict:
        """
        Compare two commits and retrieve changed file information.
        """

        if not 1 <= per_page <= 100:
            raise ValueError("per_page must be between 1 and 100.")

        if page < 1:
            raise ValueError("Page must be at least 1.")

        if not base or not head:
            raise ValueError(
                "Both base and head commit SHAs are required."
            )

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")
        base = quote(base, safe="")
        head = quote(head, safe="")

        return await self._request(
            f"/repos/{owner}/{repo}/compare/{base}...{head}",
            params={
                "per_page": per_page,
                "page": page,
            },
        )

    # --------------------------------------------------
    # REPOSITORY TREE
    # --------------------------------------------------

    async def get_repository_tree(
        self,
        owner: str,
        repo: str,
        branch: str = "main",
    ) -> dict:
        """
        Retrieve the recursive repository tree.

        branch can also be an exact commit SHA.
        """

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")
        branch = quote(branch, safe="")

        return await self._request(
            f"/repos/{owner}/{repo}/git/trees/{branch}",
            params={"recursive": "1"},
        )

    # --------------------------------------------------
    # SOURCE FILE RETRIEVAL
    # --------------------------------------------------

    async def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str,
    ) -> str:
        """
        Retrieve and decode a repository file.

        IMPORTANT:
        Pass the snapshot commit SHA as ref when
        retrieving source for repository analysis.
        """

        if not path or not path.strip():
            raise ValueError("File path cannot be empty.")

        if not ref:
            raise ValueError("A branch, tag, or commit SHA is required.")

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")
        encoded_path = quote(path, safe="/")

        result = await self._request(
            f"/repos/{owner}/{repo}/contents/{encoded_path}",
            params={"ref": ref},
        )

        if not isinstance(result, dict):
            raise GitHubAPIError(
                f"Unexpected response while retrieving {path}."
            )

        if result.get("type") != "file":
            raise GitHubAPIError(
                f"{path} is not a regular file."
            )

        if result.get("encoding") != "base64":
            raise GitHubAPIError(
                f"Unsupported file encoding for {path}."
            )

        try:
            encoded_content = result["content"]

            decoded = base64.b64decode(
                encoded_content,
                validate=False,
            )

            return decoded.decode("utf-8")

        except (
            KeyError,
            ValueError,
            UnicodeDecodeError,
        ) as exc:
            raise GitHubAPIError(
                f"Unable to decode file: {path}"
            ) from exc
