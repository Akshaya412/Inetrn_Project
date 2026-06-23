from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from app.core.config import settings
from app.core.database import create_tables
from app.core.websocket import ws_manager
from app.api import auth, emails, calendar, contacts, tasks, agents, notifications, analytics, admin, webhooks

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown lifecycle."""
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")

    # Create DB tables (gracefully — won't crash if DB is unavailable)
    try:
        await create_tables()
    except Exception as e:
        logger.warning(f"⚠️  Database table creation skipped: {e}")

    # Warm up Redis connection (graceful — won't crash if Redis is unavailable)
    try:
        from app.core.redis_client import get_redis
        await get_redis()
    except Exception as e:
        logger.warning(f"⚠️  Redis warm-up skipped: {e}")

    logger.info("✅ AI Executive Assistant is ready!")
    yield
    logger.info("👋 Shutting down AI Executive Assistant")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered executive assistant with multi-agent intelligence",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routers
app.include_router(auth.router,          prefix="/api/auth",          tags=["Authentication"])
app.include_router(emails.router,        prefix="/api/emails",        tags=["Emails"])
app.include_router(calendar.router,      prefix="/api/calendar",      tags=["Calendar"])
app.include_router(contacts.router,      prefix="/api/contacts",      tags=["Contacts"])
app.include_router(tasks.router,         prefix="/api/tasks",         tags=["Tasks"])
app.include_router(agents.router,        prefix="/api/agents",        tags=["Agents"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["Notifications"])
app.include_router(analytics.router,     prefix="/api/analytics",     tags=["Analytics"])
app.include_router(admin.router,         prefix="/api/admin",         tags=["Admin"])
app.include_router(webhooks.router,      prefix="/api/webhooks",      tags=["Webhooks"])


@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    """WebSocket endpoint for real-time agent notifications."""
    await ws_manager.connect(websocket, user_id)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, user_id)
        logger.info(f"WebSocket disconnected: user={user_id}")


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    from app.core.redis_client import _redis_available
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "services": {
            "redis": "connected" if _redis_available else "unavailable (degraded mode)",
            "database": "connected (SQLite fallback if Postgres unavailable)",
        },
    }


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "docs": "/api/docs",
        "health": "/api/health",
    }
