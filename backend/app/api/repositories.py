
import logging
from uuid import UUID
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.github.client import GitHubClient, GitHubAPIError
from app.github.repository_service import RepositoryService
from app.models.user import User
from app.models.repository import Repository
from app.services.repository_knowledge_service import (
    RepositoryKnowledgeService
)
from app.services.repository_refresh_service import (
    RepositoryRefreshService,
)
from app.models.repository_snapshot import RepositorySnapshot
from app.services.repository_memory_service import (
    RepositoryMemoryService,
)
from app.services.repository_semantic_analysis_service import (
    RepositorySemanticAnalysisService,
)
from pydantic import BaseModel, Field

from app.services.llm_service import LLMService
from app.graph.workflow import build_supervisor_workflow

class AgentAnalysisRequest(BaseModel):
    snapshot_id: UUID
    user_request: str = Field(
        min_length=5,
        max_length=2000,
    )

logger = logging.getLogger("codeforge.repositories")

router = APIRouter(
    prefix="/api/repositories",
    tags=["Repositories"],
)

security = HTTPBearer(auto_error=False)


async def get_or_create_github_user(
    credentials: HTTPAuthorizationCredentials,
    db: Session,
):
    token = credentials.credentials

    github = GitHubClient(access_token=token)


    try:
        github_user = await github.get_authenticated_user()

    except GitHubAPIError as exc:
        logger.warning("GitHub authentication failed")

        if exc.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="GitHub rejected the access token. Reconnect with a valid token.",
            ) from exc

        if exc.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="GitHub denied access. Check token permissions or organization SSO authorization.",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="Unable to verify GitHub account because GitHub is unavailable.",
        ) from exc
    
    user = db.scalar(
        select(User).where(
            User.github_id == github_user["github_id"]
        )
    )

    if user is None:
        user = User(
            github_id=github_user["github_id"],
            username=github_user["username"],
            email=github_user.get("email"),
            avatar_url=github_user.get("avatar_url"),
            is_active=True,
        )
        db.add(user)
    else:
        user.username = github_user["username"]
        user.email = github_user.get("email")
        user.avatar_url = github_user.get("avatar_url")

    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        logger.exception("Failed to save GitHub user")
        raise HTTPException(
            status_code=500,
            detail="Unable to save GitHub account.",
        )

    return user, github


@router.post("/sync")
async def sync_repositories(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, github = await get_or_create_github_user(
        credentials,
        db,
    )

    service = RepositoryService(
        db=db,
        github=github,
    )

    try:
        result = await service.sync_repositories(
            owner_id=user.id,
        )

        return {
            "success": True,
            "github_username": user.username,
            **result,
        }

    except GitHubAPIError as exc:
        logger.exception("GitHub repository synchronization failed")
        raise HTTPException(
            status_code=502,
            detail="GitHub repository synchronization failed.",
        ) from exc

    except Exception as exc:
        logger.exception("Repository synchronization failed")
        raise HTTPException(
            status_code=500,
            detail="Repository synchronization failed.",
        ) from exc


@router.get("")
async def get_repositories(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, _ = await get_or_create_github_user(
        credentials,
        db,
    )

    repositories = db.scalars(
        select(Repository)
        .where(Repository.owner_id == user.id)
        .order_by(Repository.updated_at.desc())
    ).all()

    return {
        "total": len(repositories),
        "repositories": [
            {
                "id": str(repo.id),
                "github_repo_id": repo.github_repo_id,
                "name": repo.name,
                "full_name": repo.full_name,
                "description": repo.description,
                "html_url": repo.html_url,
                "language": repo.language,
                "size_kb": repo.size_kb,
                "default_branch": repo.default_branch,
                "is_private": repo.is_private,
                "is_indexed": repo.is_indexed,
                "last_pushed_at": repo.last_pushed_at,
                "metadata_synced_at": repo.metadata_synced_at,
            }
            for repo in repositories
        ],
    }



@router.get("/{repository_id}/knowledge")
async def get_repository_knowledge(
    repository_id: UUID,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    # 1. Validate GitHub authentication
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, github = await get_or_create_github_user(
        credentials,
        db,
    )

    # 2. Verify repository ownership
    repository = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found.",
        )

    # 3. Retrieve saved repository knowledge
    service = RepositoryKnowledgeService(db)

    result = service.get_repository_knowledge(repository_id)

    if not result["success"]:
        raise HTTPException(
            status_code=404,
            detail=result["message"],
        )

    # 4. Fetch the latest commit directly from GitHub
    try:
        owner, repo_name = repository.full_name.split("/", 1)

        remote_commit = await github.get_latest_commit(
            owner=owner,
            repo=repo_name,
            branch=repository.default_branch or "main",
        )

        remote_sha = remote_commit["sha"]

    except GitHubAPIError as exc:
        logger.exception("Unable to verify remote repository commit")

        raise HTTPException(
            status_code=502,
            detail="Unable to verify the latest GitHub commit.",
        ) from exc

    # 5. Compare GitHub commit with saved snapshot
    snapshot_sha = result["snapshot"]["commit_sha"]

    is_fresh = remote_sha == snapshot_sha

    # 6. Update latest known commit in PostgreSQL
    repository.latest_commit_sha = remote_sha

    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to update repository commit SHA")

        raise HTTPException(
            status_code=500,
            detail="Unable to update repository commit information.",
        ) from exc

    # 7. Return verified freshness information
    result["freshness"] = {
        "is_fresh": is_fresh,
        "snapshot_commit": snapshot_sha,
        "latest_known_commit": remote_sha,
        "requires_refresh": not is_fresh,
        "verification_source": "github_api",
    }

    return result

@router.post("/{repository_id}/refresh")
async def refresh_repository(
    repository_id: UUID,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    # 1. Authenticate GitHub user
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, github = await get_or_create_github_user(
        credentials,
        db,
    )

    # 2. Verify repository ownership
    repository = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found.",
        )

    # 3. Execute refresh workflow
    service = RepositoryRefreshService(db)

    try:
        return await service.refresh_if_needed(
            repository=repository,
            github=github,
        )

    except GitHubAPIError as exc:
        logger.exception("GitHub refresh operation failed")

        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve repository data from GitHub.",
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.exception("Repository refresh failed")

        raise HTTPException(
            status_code=500,
            detail="Repository refresh failed.",
        ) from exc


@router.get("/{repository_id}/memory")
async def get_repository_memory(
    repository_id: UUID,
    knowledge_type: str | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    # 1. Validate GitHub authentication
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, _ = await get_or_create_github_user(
        credentials,
        db,
    )

    # 2. Verify repository ownership
    repository = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found.",
        )

    # 3. Retrieve the latest persisted snapshot
    snapshot = db.scalar(
        select(RepositorySnapshot)
        .where(
            RepositorySnapshot.repository_id == repository_id
        )
        .order_by(RepositorySnapshot.created_at.desc())
        .limit(1)
    )

    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="No repository snapshot found. Scan the repository first.",
        )

    # 4. Retrieve persisted RAPMM knowledge
    memory_service = RepositoryMemoryService(db)

    records = memory_service.get_snapshot_knowledge(
        repository_id=repository_id,
        snapshot_id=snapshot.id,
    )

    # 5. Apply optional knowledge-type filtering
    if knowledge_type:
        records = [
            record
            for record in records
            if record["knowledge_type"] == knowledge_type
        ]

    # 6. Group knowledge records by category
    grouped_knowledge = {}

    for record in records:
        category = record["knowledge_type"]

        if category not in grouped_knowledge:
            grouped_knowledge[category] = []

        grouped_knowledge[category].append(record)

    # 7. Return repository memory
    return {
        "success": True,
        "repository": {
            "id": str(repository.id),
            "name": repository.full_name,
        },
        "snapshot": {
            "id": str(snapshot.id),
            "commit_sha": snapshot.commit_sha,
            "branch": snapshot.branch_name,
            "created_at": snapshot.created_at,
        },
        "knowledge": grouped_knowledge,
        "total_records": len(records),
        "available_categories": sorted({
            record["knowledge_type"]
            for record in memory_service.get_snapshot_knowledge(
                repository_id=repository_id,
                snapshot_id=snapshot.id,
            )
        }),
    }


@router.post("/{repository_id}/analyze")
async def analyze_repository_semantics(
    repository_id: UUID,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    # 1. Validate GitHub authentication
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, github = await get_or_create_github_user(
        credentials,
        db,
    )

    # 2. Verify repository ownership
    repository = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found.",
        )

    # 3. Retrieve the latest repository snapshot
    snapshot = db.scalar(
        select(RepositorySnapshot)
        .where(
            RepositorySnapshot.repository_id == repository_id
        )
        .order_by(RepositorySnapshot.created_at.desc())
        .limit(1)
    )

    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="No repository snapshot found. Scan the repository first.",
        )

    # 4. Execute semantic analysis on pending files
    service = RepositorySemanticAnalysisService(db)

    try:
        result = await service.analyze_pending_files(
            repository=repository,
            snapshot=snapshot,
            github=github,
        )

        return result

    except GitHubAPIError as exc:
        db.rollback()
        logger.exception("GitHub file retrieval failed during semantic analysis")

        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve repository files from GitHub.",
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.exception("Repository semantic analysis failed")

        raise HTTPException(
            status_code=500,
            detail="Repository semantic analysis failed.",
        ) from exc


@router.post("/{repository_id}/agent/analyze")
async def analyze_repository_with_agents(
    repository_id: UUID,
    request: AgentAnalysisRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    """
    Execute the CodeForge AI supervisor workflow
    against a selected repository snapshot.
    """

    # -------------------------------------------------
    # 1. Validate GitHub authentication
    # -------------------------------------------------

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="GitHub Bearer token is required.",
        )

    user, github = await get_or_create_github_user(
        credentials,
        db,
    )

    # -------------------------------------------------
    # 2. Verify repository ownership
    # -------------------------------------------------

    repository = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=404,
            detail="Repository not found.",
        )

    # -------------------------------------------------
    # 3. Load the requested repository snapshot
    # -------------------------------------------------

    snapshot = db.scalar(
        select(RepositorySnapshot).where(
            RepositorySnapshot.id == request.snapshot_id,
            RepositorySnapshot.repository_id == repository.id,
        )
    )

    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="Requested repository snapshot not found.",
        )

    if not snapshot.commit_sha:
        raise HTTPException(
            status_code=400,
            detail="Selected snapshot does not contain a commit SHA.",
        )

    # -------------------------------------------------
    # 4. Initialize LLM service
    # -------------------------------------------------

    try:
        llm_service = LLMService()

    except ValueError as exc:
        logger.exception("LLM configuration error.")

        raise HTTPException(
            status_code=503,
            detail="LLM service is not configured.",
        ) from exc

    # -------------------------------------------------
    # 5. Build supervisor workflow
    # -------------------------------------------------

    try:
        workflow = build_supervisor_workflow(
            llm_service=llm_service,
            db=db,
            github_client=github,
            repository=repository,
            snapshot=snapshot,
        )

    except Exception as exc:
        logger.exception("Failed to build supervisor workflow.")

        raise HTTPException(
            status_code=500,
            detail="Unable to initialize the agent workflow.",
        ) from exc

    # -------------------------------------------------
    # 6. Prepare initial graph state
    # -------------------------------------------------

    initial_state = {
        "user_request": request.user_request,
        "repository_id": str(repository.id),
        "snapshot_id": str(snapshot.id),
        "commit_sha": snapshot.commit_sha,
        "status": "started",
        "error": "",
    }

    # -------------------------------------------------
    # 7. Execute LangGraph workflow
    # -------------------------------------------------

    try:
        result = await workflow.ainvoke(initial_state)

        logger.info(
            "Agent workflow completed for repository %s, commit %s",
            repository.full_name,
            snapshot.commit_sha,
        )

        return {
            "success": result.get("status") in {
                "completed",
                "completed_memory_failed",
                "clarification_required",
                "agent_pending",
            },
            "repository": {
                "id": str(repository.id),
                "name": repository.full_name,
            },
            "snapshot": {
                "id": str(snapshot.id),
                "commit_sha": snapshot.commit_sha,
                "branch": snapshot.branch_name,
            },
            "workflow": {
                "status": result.get("status"),
                "selected_agent": result.get("selected_agent"),
                "routing_reason": result.get("routing_reason"),
                "error": result.get("error"),
            },
            "agent_result": result.get("agent_result"),
            "clarification_question": result.get(
                "clarification_question"
            ),
        }

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Repository agent workflow execution failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Repository agent workflow execution failed.",
        ) from exc
