from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleAuthRequest
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from app.core.config import settings, get_google_oauth_credentials
from app.core.security import decrypt_google_tokens
import asyncio
import base64
import email as email_lib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


def _build_google_credentials(tokens: dict) -> Credentials:
    """Build Google credentials from stored tokens with auto-refresh support."""
    client_id, client_secret = get_google_oauth_credentials()
    creds = Credentials(
        token=tokens.get("access_token"),
        refresh_token=tokens.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=settings.GOOGLE_SCOPES,
    )

    # Auto-refresh if expired
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(GoogleAuthRequest())
            logger.info("Google credentials refreshed successfully")
        except Exception as e:
            logger.error(f"Failed to refresh Google credentials: {e}")
            raise

    return creds


def _validate_credentials(tokens: dict) -> None:
    """Validate that essential token fields are present."""
    if not tokens:
        raise ValueError("No Google tokens found — user must re-authenticate")
    if not tokens.get("access_token"):
        if not tokens.get("refresh_token"):
            raise ValueError("No access_token or refresh_token — user must re-authenticate via Google OAuth")
        logger.info("No access_token but refresh_token present — will attempt refresh")


def get_gmail_service(google_tokens_json: str):
    """Build Gmail API service from stored user tokens."""
    tokens = decrypt_google_tokens(google_tokens_json)
    _validate_credentials(tokens)
    creds = _build_google_credentials(tokens)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def get_people_service(google_tokens_json: str):
    """Build Google People API service."""
    tokens = decrypt_google_tokens(google_tokens_json)
    _validate_credentials(tokens)
    creds = _build_google_credentials(tokens)
    return build("people", "v1", credentials=creds, cache_discovery=False)


def _sync_fetch_emails(
    google_tokens_json: str,
    max_results: int = 50,
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Synchronous Gmail fetch — runs in a thread via asyncio.to_thread."""
    service = get_gmail_service(google_tokens_json)
    params: Dict[str, Any] = {
        "userId": "me",
        "maxResults": max_results,
    }
    if label_ids:
        params["labelIds"] = label_ids
    if query:
        params["q"] = query

    logger.info(f"Gmail API: Listing messages with params {params}")
    result = service.users().messages().list(**params).execute()
    messages = result.get("messages", [])
    logger.info(f"Gmail API: Found {len(messages)} message IDs")

    emails = []
    for msg in messages:
        try:
            msg_detail = service.users().messages().get(
                userId="me", id=msg["id"], format="full"
            ).execute()
            emails.append(parse_email_message(msg_detail))
        except HttpError as e:
            logger.error(f"Error fetching email {msg['id']}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error fetching email {msg['id']}: {e}")

    return emails


async def fetch_emails(
    google_tokens_json: str,
    max_results: int = 50,
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch emails from Gmail API (non-blocking async wrapper)."""
    try:
        logger.info(f"Starting Gmail fetch: max_results={max_results}, query={query}")
        emails = await asyncio.to_thread(
            _sync_fetch_emails,
            google_tokens_json,
            max_results,
            label_ids,
            query,
        )
        logger.info(f"Gmail fetch complete: got {len(emails)} emails")
        return emails
    except ValueError as e:
        logger.error(f"Gmail credentials error: {e}")
        raise  # Re-raise so the caller knows auth is broken
    except HttpError as e:
        logger.error(f"Gmail API HTTP error: {e.status_code} - {e.error_details}")
        raise
    except Exception as e:
        logger.error(f"Gmail fetch error: {type(e).__name__}: {e}", exc_info=True)
        raise


def parse_email_message(msg: dict) -> Dict[str, Any]:
    """Parse Gmail API message into structured format."""
    headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}

    body_text = ""
    body_html = ""

    def extract_body(payload):
        nonlocal body_text, body_html
        mime_type = payload.get("mimeType", "")

        if "parts" in payload:
            for part in payload["parts"]:
                extract_body(part)
        else:
            data = payload.get("body", {}).get("data", "")
            if data:
                decoded = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")
                if mime_type == "text/plain":
                    body_text = decoded
                elif mime_type == "text/html":
                    body_html = decoded

    extract_body(msg.get("payload", {}))

    return {
        "gmail_id": msg["id"],
        "thread_id": msg.get("threadId"),
        "subject": headers.get("subject", "(No Subject)"),
        "sender": headers.get("from", ""),
        "recipients": headers.get("to", "").split(","),
        "body_text": body_text,
        "body_html": body_html,
        "snippet": msg.get("snippet", ""),
        "labels": msg.get("labelIds", []),
        "has_attachments": any(
            p.get("filename") for p in msg.get("payload", {}).get("parts", [])
        ),
        "received_at": int(msg.get("internalDate", 0)) / 1000,
    }


def _sync_send_email(
    google_tokens_json: str,
    to: str,
    subject: str,
    body: str,
    thread_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronous email send — runs in a thread via asyncio.to_thread."""
    service = get_gmail_service(google_tokens_json)
    message = MIMEText(body, "html")
    message["to"] = to
    message["subject"] = subject

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    body_payload = {"raw": raw}
    if thread_id:
        body_payload["threadId"] = thread_id

    sent = service.users().messages().send(userId="me", body=body_payload).execute()
    return {"id": sent["id"], "threadId": sent.get("threadId")}


async def send_email(
    google_tokens_json: str,
    to: str,
    subject: str,
    body: str,
    thread_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Send an email via Gmail API (non-blocking)."""
    return await asyncio.to_thread(
        _sync_send_email, google_tokens_json, to, subject, body, thread_id
    )


async def mark_as_read(google_tokens_json: str, message_id: str) -> bool:
    """Mark a Gmail message as read."""
    try:
        def _sync_mark():
            service = get_gmail_service(google_tokens_json)
            service.users().messages().modify(
                userId="me",
                id=message_id,
                body={"removeLabelIds": ["UNREAD"]},
            ).execute()
        await asyncio.to_thread(_sync_mark)
        return True
    except Exception as e:
        logger.error(f"Mark as read error: {e}")
        return False


async def setup_gmail_watch(google_tokens_json: str, webhook_url: str) -> Dict:
    """Setup Gmail push notifications (webhook)."""
    def _sync_watch():
        service = get_gmail_service(google_tokens_json)
        request = {
            "labelIds": ["INBOX"],
            "topicName": f"projects/{settings.GOOGLE_CLIENT_ID.split('-')[0]}/topics/gmail-notifications",
        }
        return service.users().watch(userId="me", body=request).execute()
    return await asyncio.to_thread(_sync_watch)


def _sync_fetch_contacts(google_tokens_json: str, max_results: int = 500) -> List[Dict]:
    """Synchronous contacts fetch."""
    service = get_people_service(google_tokens_json)
    results = service.people().connections().list(
        resourceName="people/me",
        pageSize=max_results,
        personFields="names,emailAddresses,phoneNumbers,organizations,photos",
    ).execute()

    contacts = []
    for person in results.get("connections", []):
        names = person.get("names", [{}])
        emails = person.get("emailAddresses", [{}])
        phones = person.get("phoneNumbers", [{}])
        orgs = person.get("organizations", [{}])
        photos = person.get("photos", [{}])

        contacts.append({
            "google_contact_id": person.get("resourceName"),
            "name": names[0].get("displayName", "") if names else "",
            "email": emails[0].get("value", "") if emails else "",
            "phone": phones[0].get("value", "") if phones else "",
            "company": orgs[0].get("name", "") if orgs else "",
            "position": orgs[0].get("title", "") if orgs else "",
            "photo_url": photos[0].get("url", "") if photos else "",
        })
    return contacts


async def fetch_contacts(google_tokens_json: str, max_results: int = 500) -> List[Dict]:
    """Fetch contacts from Google People API (non-blocking)."""
    try:
        return await asyncio.to_thread(_sync_fetch_contacts, google_tokens_json, max_results)
    except Exception as e:
        logger.error(f"Contacts fetch error: {e}")
        return []
