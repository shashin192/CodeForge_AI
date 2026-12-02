import logging
import threading
from typing import Any
from uuid import UUID

from sentence_transformers import SentenceTransformer
from sqlalchemy import func, select

from app.config import settings
from app.models.repository_knowledge import RepositoryKnowledge
from app.models.repository_snapshot import RepositorySnapshot


logger = logging.getLogger("codeforge.embedding")


class EmbeddingServiceError(Exception):
    """Raised when repository embedding generation fails."""


class EmbeddingService:
    """
    Generate and persist repository-knowledge embeddings.

    The SQLAlchemy session remains instance-scoped. The expensive
    SentenceTransformer model is shared process-wide so that constructing
    multiple specialist agents does not load one model per agent.

    Model loading is lazy: creating an EmbeddingService does not load the
    model. The model is initialized on the first embedding operation.
    """

    EMBEDDING_DIMENSION = 384
    DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

    # Process-wide model cache. Do not put a SQLAlchemy session or an
    # EmbeddingService instance in this cache.
    _shared_model: SentenceTransformer | None = None
    _shared_model_name: str | None = None
    _model_lock = threading.Lock()

    def __init__(self, db: Any):
        self.db = db

    @classmethod
    def _configured_model_name(cls) -> str:
        model_name = settings.EMBEDDING_MODEL or cls.DEFAULT_MODEL

        if not isinstance(model_name, str) or not model_name.strip():
            raise EmbeddingServiceError(
                "The configured embedding model name is invalid."
            )

        return model_name.strip()

    @classmethod
    def _load_model(cls) -> SentenceTransformer:
        """
        Return the process-wide model, loading it once when first required.

        A lock prevents concurrent requests or agent construction from
        attempting to load duplicate copies of the model.
        """

        model_name = cls._configured_model_name()

        if (
            cls._shared_model is not None
            and cls._shared_model_name == model_name
        ):
            return cls._shared_model

        with cls._model_lock:
            # Check again after acquiring the lock. Another thread may have
            # completed model initialization while this thread was waiting.
            if (
                cls._shared_model is not None
                and cls._shared_model_name == model_name
            ):
                return cls._shared_model

            if (
                cls._shared_model is not None
                and cls._shared_model_name != model_name
            ):
                raise EmbeddingServiceError(
                    "A different embedding model is already loaded in this "
                    "backend process. Restart the backend before changing "
                    "EMBEDDING_MODEL."
                )

            try:
                logger.info(
                    "Loading shared embedding model: %s",
                    model_name,
                )

                # Explicit CPU placement avoids accidental GPU allocation and
                # keeps behavior predictable on the current Windows setup.
                model = SentenceTransformer(
                    model_name,
                    device="cpu",
                )

                dimension = model.get_embedding_dimension()

                if dimension != cls.EMBEDDING_DIMENSION:
                    raise EmbeddingServiceError(
                        f"Expected {cls.EMBEDDING_DIMENSION} dimensions, "
                        f"but model returned {dimension}."
                    )

                # Publish the model only after successful initialization and
                # dimension validation. A failed load is not cached.
                cls._shared_model = model
                cls._shared_model_name = model_name

                logger.info(
                    "Shared embedding model loaded successfully. "
                    "Model=%s | Dimensions=%s",
                    model_name,
                    dimension,
                )

                return model

            except EmbeddingServiceError:
                raise

            except Exception as exc:
                logger.exception(
                    "Failed to load embedding model '%s'.",
                    model_name,
                )
                raise EmbeddingServiceError(
                    "Unable to initialize embedding model. "
                    "Check available system memory and Windows virtual "
                    "memory (paging file), then inspect the preceding "
                    "embedding-model traceback."
                ) from exc

    @property
    def model(self) -> SentenceTransformer:
        """Get the shared model, initializing it on first use."""
        return self._load_model()

    @classmethod
    def reset_model_cache(cls) -> None:
        """
        Clear the process-wide model reference.

        Intended for controlled tests or application shutdown only.
        Do not call this while embedding operations are running.
        """

        with cls._model_lock:
            cls._shared_model = None
            cls._shared_model_name = None

    def _build_embedding_text(self, record: RepositoryKnowledge) -> str:
        """Build meaningful text from a repository knowledge record."""

        source_paths = record.source_paths or []

        text_parts = [
            f"Knowledge type: {record.knowledge_type}",
            f"Title: {record.title}",
            f"Source files: {', '.join(source_paths)}",
            f"Content: {record.content}",
        ]

        return "\n".join(text_parts)

    def generate_embedding(self, text: str) -> list[float]:
        """Generate a normalized embedding for one text."""

        if not isinstance(text, str) or not text.strip():
            raise EmbeddingServiceError(
                "Cannot generate embedding for empty text."
            )

        try:
            vector = self.model.encode(
                text,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )

            if len(vector) != self.EMBEDDING_DIMENSION:
                raise EmbeddingServiceError(
                    "Generated embedding has an unexpected dimension."
                )

            return vector.tolist()

        except EmbeddingServiceError:
            raise

        except Exception as exc:
            logger.exception("Embedding generation failed.")
            raise EmbeddingServiceError(
                "Unable to generate embedding."
            ) from exc

    def embed_repository_knowledge(
        self,
        repository_id: UUID,
        snapshot_id: UUID,
        batch_size: int = 32,
        force: bool = False,
    ) -> dict:
        """
        Generate and persist embeddings for repository knowledge.

        When force=False, records that already have embeddings are skipped.

        When force=True, all records are re-embedded. Offset pagination is
        used so the same first batch is not selected repeatedly.
        """

        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("batch_size must be greater than zero.")

        snapshot = self.db.scalar(
            select(RepositorySnapshot).where(
                RepositorySnapshot.id == snapshot_id,
                RepositorySnapshot.repository_id == repository_id,
            )
        )

        if snapshot is None:
            raise EmbeddingServiceError(
                "Repository snapshot not found."
            )

        total_processed = 0
        offset = 0

        try:
            # Resolve the shared model once before entering the batch loop.
            model = self.model

            while True:
                query = select(RepositoryKnowledge).where(
                    RepositoryKnowledge.repository_id == repository_id,
                    RepositoryKnowledge.snapshot_id == snapshot_id,
                )

                if not force:
                    query = query.where(
                        RepositoryKnowledge.embedding.is_(None)
                    )

                records = self.db.scalars(
                    query
                    .order_by(
                        RepositoryKnowledge.created_at.asc(),
                        RepositoryKnowledge.id.asc(),
                    )
                    .offset(offset if force else 0)
                    .limit(batch_size)
                ).all()

                if not records:
                    break

                texts = [
                    self._build_embedding_text(record)
                    for record in records
                ]

                vectors = model.encode(
                    texts,
                    batch_size=batch_size,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )

                if len(vectors) != len(records):
                    raise EmbeddingServiceError(
                        "Embedding count does not match record count."
                    )

                for record, vector in zip(records, vectors):
                    if len(vector) != self.EMBEDDING_DIMENSION:
                        raise EmbeddingServiceError(
                            "Generated vector has an unexpected dimension."
                        )

                    record.embedding = vector.tolist()

                self.db.commit()

                processed_in_batch = len(records)
                total_processed += processed_in_batch

                # With force=True, embeddings remain in the query result.
                # Advance the offset so the next iteration processes the
                # next records rather than repeating the first batch.
                if force:
                    offset += processed_in_batch

                logger.info(
                    "Persisted embeddings | Repository=%s | "
                    "Snapshot=%s | Batch=%s | Total=%s",
                    repository_id,
                    snapshot_id,
                    processed_in_batch,
                    total_processed,
                )

            if force:
                total_skipped = 0
            else:
                embedded_count = self.db.scalar(
                    select(func.count())
                    .select_from(RepositoryKnowledge)
                    .where(
                        RepositoryKnowledge.repository_id == repository_id,
                        RepositoryKnowledge.snapshot_id == snapshot_id,
                        RepositoryKnowledge.embedding.is_not(None),
                    )
                ) or 0

                total_skipped = max(
                    int(embedded_count) - total_processed,
                    0,
                )

            return {
                "success": True,
                "repository_id": str(repository_id),
                "snapshot_id": str(snapshot_id),
                "processed": total_processed,
                "skipped": total_skipped,
                "embedding_dimension": self.EMBEDDING_DIMENSION,
                "model": self._configured_model_name(),
            }

        except Exception as exc:
            self.db.rollback()
            logger.exception(
                "Repository embedding generation failed. "
                "Repository=%s | Snapshot=%s",
                repository_id,
                snapshot_id,
            )

            if isinstance(exc, EmbeddingServiceError):
                raise

            raise EmbeddingServiceError(
                "Failed to generate repository knowledge embeddings."
            ) from exc
