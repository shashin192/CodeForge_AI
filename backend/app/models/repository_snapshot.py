import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    String,
    DateTime,
    ForeignKey,
    Text,
    JSON,
    Integer,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class RepositorySnapshot(Base):
    __tablename__ = "repository_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    repository_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    commit_sha: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    branch_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    total_files: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    total_directories: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    structure_json: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    manifests_json: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
    )

    snapshot_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )   