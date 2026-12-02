
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.github.client import GitHubClient
from app.models.repository import Repository


def parse_github_datetime(value: str | None):
    """Convert GitHub ISO timestamps into timezone-aware datetimes."""
    if not value:
        return None

    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def classify_repository(languages: dict, file_paths: list[str]) -> str:
    """Infer repository type from detected languages and files."""

    extensions = {
        path.rsplit(".", 1)[-1].lower()
        for path in file_paths
        if "." in path.split("/")[-1]
    }

    language_names = set(languages.keys())

    if "Python" in language_names and "Jupyter Notebook" in language_names:
        return "Machine Learning / Data Science"

    if "Python" in language_names:
        return "Python Application / Backend"

    if (
        "JavaScript" in language_names
        and {"HTML", "CSS"}.issubset(language_names)
    ):
        return "JavaScript Web Application"

    if "TypeScript" in language_names:
        return "TypeScript Application"

    if "Java" in language_names:
        return "Java Application"

    if "Go" in language_names:
        return "Go Application"

    if "Rust" in language_names:
        return "Rust Application"

    if "js" in extensions and "html" in extensions:
        return "JavaScript Web Application"

    return "General Software Repository"

class RepositoryService:

    def __init__(self, db: Session, github: GitHubClient):
        self.db = db
        self.github = github

    async def sync_repositories(
        self,
        owner_id,
        per_page: int = 100,
    ) -> dict:
        """
        Fetch all accessible GitHub repositories and synchronize
        their lightweight metadata into PostgreSQL.
        """

        if not 1 <= per_page <= 100:
            raise ValueError("per_page must be between 1 and 100.")

        page = 1
        discovered = 0
        created = 0
        updated = 0

        try:
            while True:
                github_repos = await self.github.list_repositories(
                    page=page,
                    per_page=per_page,
                )

                if not github_repos:
                    break

                for github_repo in github_repos:
                    github_repo_id = str(github_repo["id"])

                    statement = select(Repository).where(
                        Repository.owner_id == owner_id,
                        Repository.github_repo_id == github_repo_id,
                    )

                    repository = self.db.scalar(statement)

                    is_new = repository is None

                    if is_new:
                        repository = Repository(
                            owner_id=owner_id,
                            github_repo_id=github_repo_id,
                        )
                        self.db.add(repository)
                        created += 1
                    else:
                        updated += 1

                    now = datetime.now(timezone.utc)

                    repository.name = github_repo["name"]
                    repository.full_name = github_repo["full_name"]
                    repository.description = github_repo.get("description")
                    repository.default_branch = github_repo.get("default_branch")
                    repository.is_private = github_repo.get("private", False)

                    # Lightweight GitHub discovery metadata
                    repository.html_url = github_repo.get("html_url")
                    repository.language = github_repo.get("language")
                    repository.size_kb = github_repo.get("size", 0)

                    repository.github_updated_at = parse_github_datetime(
                        github_repo.get("updated_at")
                    )

                    repository.last_pushed_at = parse_github_datetime(
                        github_repo.get("pushed_at")
                    )

                    repository.discovered_at = (
                        repository.discovered_at or now
                    )
                    repository.metadata_synced_at = now

                    discovered += 1

                self.db.commit()

                if len(github_repos) < per_page:
                    break

                page += 1

            return {
                "success": True,
                "repositories_discovered": discovered,
                "repositories_created": created,
                "repositories_updated": updated,
            }
    
        except Exception:
            self.db.rollback()
            raise
    
    async def enrich_repository(self, repository: Repository) -> dict:
        """
        Retrieve and persist additional GitHub metadata
        for an already discovered repository.
        """

        if not repository.full_name or "/" not in repository.full_name:
            raise ValueError("Invalid GitHub repository full name.")

        owner, repo_name = repository.full_name.split("/", 1)
        branch = repository.default_branch or "main"

        # 1. Retrieve language distribution
        languages = await self.github.get_repository_languages(
            owner, repo_name
        )

        # 2. Retrieve latest commit
        commit = await self.github.get_latest_commit(
            owner, repo_name, branch
        )

        # 3. Retrieve repository tree
        tree_response = await self.github.get_repository_tree(
            owner, repo_name, branch
        )

        entries = tree_response.get("tree", [])
        file_paths = [
            entry["path"]
            for entry in entries
            if entry.get("type") == "blob"
        ]

        # 4. Identify manifests and dependency files
        manifest_names = {
            "package.json",
            "package-lock.json",
            "requirements.txt",
            "pyproject.toml",
            "Pipfile",
            "Cargo.toml",
            "go.mod",
            "pom.xml",
            "build.gradle",
            "Dockerfile",
            "docker-compose.yml",
            "tsconfig.json",
        }

        manifests = [
            path for path in file_paths
            if path.split("/")[-1] in manifest_names
        ]

        # 5. Infer repository type
        repository_type = classify_repository(
            languages,
            file_paths,
        )

        # 6. Persist enriched metadata
        repository.languages_json = languages
        repository.latest_commit_sha = commit["sha"]
        repository.manifest_files_json = manifests
        repository.repository_type = repository_type
        repository.metadata_synced_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(repository)

        return {
            "repository": repository.full_name,
            "languages": languages,
            "latest_commit_sha": commit["sha"],
            "total_files": len(file_paths),
            "total_tree_entries": len(entries),
            "tree_truncated": tree_response.get("truncated", False),
            "manifest_files": manifests,
            "repository_type": repository_type,
        }
