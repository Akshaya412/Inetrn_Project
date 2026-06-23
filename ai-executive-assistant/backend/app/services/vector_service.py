"""
Vector / semantic search service — stub implementation.

Intended to use ChromaDB for storing email embeddings and enabling semantic
search across the user's email history. Full implementation is pending; all
public functions return safe empty results so that the rest of the
application can import this module without errors.
"""
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


async def upsert_email_embedding(
    user_id: str,
    email_id: str,
    text: str,
    metadata: Dict[str, Any] | None = None,
) -> bool:
    """Store (or update) an email embedding in the vector database.

    Returns False until the ChromaDB integration is implemented.
    """
    logger.warning("vector_service.upsert_email_embedding called but ChromaDB integration is not yet implemented.")
    return False


async def search_similar_emails(
    user_id: str,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Retrieve emails semantically similar to *query*.

    Returns an empty list until the ChromaDB integration is implemented.
    """
    logger.warning("vector_service.search_similar_emails called but ChromaDB integration is not yet implemented.")
    return []
