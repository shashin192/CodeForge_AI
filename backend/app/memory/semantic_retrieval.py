
import logging
from uuid import UUID
import re
from sqlalchemy import select, or_

from app.models.repository_knowledge import RepositoryKnowledge
from app.models.repository_snapshot import RepositorySnapshot
from app.services.embedding_service import (
    EmbeddingService,
    EmbeddingServiceError,
)

logger = logging.getLogger("codeforge.semantic_retrieval")


class SemanticRetrievalError(Exception):
    """Raised when semantic knowledge retrieval fails."""


class SemanticRetrievalService:

    def __init__(self, db, embedding_service=None):
        self.db = db
        self.embedding_service = (
            embedding_service or EmbeddingService(db)
        )

    async def search(
        self,
        repository_id: UUID,
        snapshot_id: UUID,
        query: str,
        top_k: int = 5,
    ):
        """
        Retrieve semantically relevant knowledge from one
        repository snapshot using cosine similarity.
        """

        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if top_k < 1 or top_k > 20:
            raise ValueError("top_k must be between 1 and 20.")

        try:
            # 1. Verify that the snapshot belongs to this repository.
            snapshot = self.db.scalar(
                select(RepositorySnapshot).where(
                    RepositorySnapshot.id == snapshot_id,
                    RepositorySnapshot.repository_id == repository_id,
                )
            )

            if snapshot is None:
                raise SemanticRetrievalError(
                    "Repository snapshot not found."
                )

            # 2. Convert the user's question into an embedding.
            query_vector = (
                self.embedding_service.generate_embedding(query.strip())
            )

            if len(query_vector) != 384:
                raise SemanticRetrievalError(
                    "Query embedding must contain 384 dimensions."
                )

            # 3. Calculate cosine distance in PostgreSQL.
            distance = RepositoryKnowledge.embedding.cosine_distance(
                query_vector
            ).label("distance")

            # 4. Search only this repository and snapshot.
            statement = (
                select(RepositoryKnowledge, distance)
                .where(
                    RepositoryKnowledge.repository_id == repository_id,
                    RepositoryKnowledge.snapshot_id == snapshot_id,
                    RepositoryKnowledge.embedding.is_not(None),
                )
                .order_by(distance.asc())
                .limit(top_k)
            )

            rows = self.db.execute(statement).all()

            # 5. Format the retrieved knowledge.
            results = []

            for record, cosine_distance in rows:
                similarity = 1.0 - float(cosine_distance)

                results.append({
                    "id": str(record.id),
                    "knowledge_type": record.knowledge_type,
                    "title": record.title,
                    "content": record.content,
                    "source_paths": record.source_paths or [],
                    "confidence": record.confidence,
                    "similarity": round(similarity, 4),
                    "commit_sha": record.commit_sha,
                })

            logger.info(
                "Retrieved %s knowledge records for repository %s",
                len(results),
                repository_id,
            )

            return {
                "success": True,
                "repository_id": str(repository_id),
                "snapshot_id": str(snapshot_id),
                "commit_sha": snapshot.commit_sha,
                "query": query,
                "total_results": len(results),
                "results": results,
            }

        except SemanticRetrievalError:
            raise

        except EmbeddingServiceError as exc:
            logger.exception("Query embedding generation failed")
            raise SemanticRetrievalError(
                "Unable to generate query embedding."
            ) from exc

        except Exception as exc:
            logger.exception("Semantic retrieval failed")
            raise SemanticRetrievalError(
                "Unable to retrieve repository knowledge."
            ) from exc

    async def search_keyword(
        self,
        repository_id: UUID,
        snapshot_id: UUID,
        query: str,
        top_k: int = 5,
    ):
        """
        Retrieve repository knowledge using keyword matching
        against knowledge titles and content.
        """

        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20.")

        # Remove common question words and retain useful terms.
        stop_words = {
            "how", "does", "do", "the", "is", "are",
            "what", "where", "which", "who", "when",
            "why", "can", "could", "would", "should",
            "a", "an", "in", "on", "of", "for", "to",
            "and", "or", "with", "this", "that",
            "application", "file", "files",
        }

        terms = [
            term.lower()
            for term in re.findall(r"[a-zA-Z0-9_]+", query)
            if len(term) >= 2 and term.lower() not in stop_words
        ]

        if not terms:
            return {
                "success": True,
                "repository_id": str(repository_id),
                "snapshot_id": str(snapshot_id),
                "query": query,
                "total_results": 0,
                "results": [],
            }

        # Verify snapshot ownership.
        snapshot = self.db.scalar(
            select(RepositorySnapshot).where(
                RepositorySnapshot.id == snapshot_id,
                RepositorySnapshot.repository_id == repository_id,
            )
        )

        if snapshot is None:
            raise SemanticRetrievalError(
                "Repository snapshot not found."
            )

        # Search titles and knowledge content.
        conditions = []

        for term in terms:
            pattern = f"%{term}%"

            conditions.extend([
                RepositoryKnowledge.title.ilike(pattern),
                RepositoryKnowledge.content.ilike(pattern),
            ])

        statement = (
            select(RepositoryKnowledge)
            .where(
                RepositoryKnowledge.repository_id == repository_id,
                RepositoryKnowledge.snapshot_id == snapshot_id,
                or_(*conditions),
            )
            .limit(min(top_k * 5, 100))
        )

        records = self.db.scalars(statement).all()

        results = []

        for record in records:
            searchable_text = (
                f"{record.title or ''} "
                f"{record.content or ''}"
            ).lower()

            matched_terms = sum(
                1 for term in terms if term in searchable_text
            )

            keyword_score = matched_terms / len(terms)

            results.append({
                "id": str(record.id),
                "knowledge_type": record.knowledge_type,
                "title": record.title,
                "content": record.content,
                "source_paths": record.source_paths or [],
                "confidence": record.confidence,
                "keyword_score": round(keyword_score, 4),
                "commit_sha": record.commit_sha,
            })

        results.sort(
            key=lambda item: item["keyword_score"],
            reverse=True,
        )

        results = results[:top_k]

        return {
            "success": True,
            "repository_id": str(repository_id),
            "snapshot_id": str(snapshot_id),
            "commit_sha": snapshot.commit_sha,
            "query": query,
            "total_results": len(results),
            "results": results,
        }

    
    async def hybrid_search(
        self,
        repository_id: UUID,
        snapshot_id: UUID,
        query: str,
        top_k: int = 5,
        semantic_weight: float = 1.0,
        keyword_weight: float = 1.0,
        rrf_constant: int = 60,
    ):
        """
        Combine semantic and keyword retrieval using
        Reciprocal Rank Fusion (RRF).
        """

        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20.")

        if semantic_weight < 0 or keyword_weight < 0:
            raise ValueError("Retrieval weights cannot be negative.")

        if semantic_weight == 0 and keyword_weight == 0:
            raise ValueError("At least one retrieval weight must be positive.")

        if rrf_constant < 0:
            raise ValueError("RRF constant cannot be negative.")

        candidate_k = min(top_k * 3, 20)

        # 1. Execute both retrieval methods.
        semantic_result = await self.search(
            repository_id=repository_id,
            snapshot_id=snapshot_id,
            query=query,
            top_k=candidate_k,
        )

        keyword_result = await self.search_keyword(
            repository_id=repository_id,
            snapshot_id=snapshot_id,
            query=query,
            top_k=candidate_k,
        )

        # 2. Combine records using their unique knowledge IDs.
        fused_results = {}

        retrieval_sources = [
            ("semantic", semantic_result["results"], semantic_weight),
            ("keyword", keyword_result["results"], keyword_weight),
        ]

        for source_name, records, weight in retrieval_sources:

            for rank, record in enumerate(records, start=1):

                record_id = record["id"]

                if record_id not in fused_results:
                    fused_results[record_id] = {
                        **record,
                        "rrf_score": 0.0,
                        "retrieval_sources": [],
                    }

                # RRF score contribution.
                contribution = weight / (rrf_constant + rank)

                fused_results[record_id]["rrf_score"] += contribution

                fused_results[record_id]["retrieval_sources"].append(
                    source_name
                )

        # 3. Sort by the combined RRF score.
        ranked_results = sorted(
            fused_results.values(),
            key=lambda item: item["rrf_score"],
            reverse=True,
        )

        # 4. Format final results.
        final_results = []

        for item in ranked_results[:top_k]:

            item["rrf_score"] = round(item["rrf_score"], 6)

            # Remove method-specific score fields that may not
            # exist in both retrieval result formats.
            item.pop("similarity", None)
            item.pop("keyword_score", None)

            final_results.append(item)

        return {
            "success": True,
            "repository_id": str(repository_id),
            "snapshot_id": str(snapshot_id),
            "commit_sha": semantic_result["commit_sha"],
            "query": query,
            "retrieval_method": "hybrid_rrf",
            "semantic_results": len(semantic_result["results"]),
            "keyword_results": len(keyword_result["results"]),
            "total_unique_results": len(fused_results),
            "total_results": len(final_results),
            "rrf_constant": rrf_constant,
            "results": final_results,
        }

