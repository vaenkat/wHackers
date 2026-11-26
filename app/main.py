"""FastAPI application entry point with REST API and Streamable HTTP MCP server."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    DomainError,
    NotFoundError,
    StaleVersionError,
    ValidationError,
)
from app.db.seed import ensure_demo_user
from app.db.session import SessionLocal, get_db
from app.mcp.server import mcp

# Build Streamable HTTP Starlette app before entering lifespan so session_manager is initialized.
mcp_http_app = mcp.streamable_http_app(streamable_http_path="/")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Seed demo user on startup and manage MCP Streamable HTTP session lifecycle."""
    db = SessionLocal()
    try:
        ensure_demo_user(db)
    finally:
        db.close()

    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Procrastination Bouncer",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    """Map domain exceptions to consistent HTTP error responses."""
    if isinstance(exc, NotFoundError):
        status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, ValidationError):
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    elif isinstance(exc, (StaleVersionError, ConflictError)):
        status_code = status.HTTP_409_CONFLICT
    else:
        status_code = status.HTTP_400_BAD_REQUEST

    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify API and PostgreSQL database connectivity."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "connected",
    }


app.include_router(api_router)
app.mount("/mcp", mcp_http_app)
