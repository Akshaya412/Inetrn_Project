"""
Google Drive service — stub implementation.

This module provides read-only access to Google Drive files for context
retrieval (e.g. attaching documents to meeting prep). Full implementation
is pending; all public functions return safe empty results so that the rest
of the application can import this module without errors.
"""
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


async def list_files(
    google_tokens_json: str,
    query: str = "",
    max_results: int = 20,
) -> List[Dict[str, Any]]:
    """List files from Google Drive matching an optional query.

    Returns an empty list until the full Drive integration is implemented.
    """
    logger.warning("drive_service.list_files called but Drive integration is not yet implemented.")
    return []


async def get_file_content(
    google_tokens_json: str,
    file_id: str,
) -> str:
    """Export a Google Drive document as plain text.

    Returns an empty string until the full Drive integration is implemented.
    """
    logger.warning("drive_service.get_file_content called but Drive integration is not yet implemented.")
    return ""
