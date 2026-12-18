from contextlib import asynccontextmanager  # Async lifespan manager for startup/shutdown hooks
from fastapi import FastAPI, Request  # Core FastAPI app & Request object
from fastapi.middleware.cors import CORSMiddleware  # Enables cross-origin requests from Vercel/localhost
from fastapi.responses import JSONResponse  # Structured JSON error response builder

from app.api.routes import router as api_router  # All /api/* endpoints
from app.config import settings  # Environment settings
from app.db.database import init_db  # DB schema initializer


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup initialization before serving HTTP traffic."""
    init_db()  # Ensure SQLite/Postgres tables and migrations are ready
    yield  # Hand control back to FastAPI to serve requests


app = FastAPI(
    title="CodeAudit AI",
    description="AI-Assisted Codebase Debugger & Syntax Auditor (C++ & Python AST + FAISS + LangChain + Groq)",
    version="1.0.0",
    lifespan=lifespan,
)

# Split exact origins (e.g. http://localhost:5173) from wildcard origins (e.g. https://*.vercel.app)
exact_origins = [o for o in settings.cors_origin_list if "*" not in o]
wildcard_patterns = [
    o.replace(".", r"\.").replace("*", ".*")  # Escape literal dots and convert * to regex .*
    for o in settings.cors_origin_list
    if "*" in o
]
# Combine wildcards into a single anchored regex pattern for Starlette CORSMiddleware
origin_regex = "|".join(f"^{p}$" for p in wildcard_patterns) if wildcard_patterns else None

app.add_middleware(
    CORSMiddleware,
    allow_origins=exact_origins or ["http://localhost:5173"],  # Explicit trusted origins
    allow_origin_regex=origin_regex,  # Supports dynamic Vercel preview/prod domains
    allow_credentials=True,  # Allow Authorization headers/cookies
    allow_methods=["*"],  # Allow GET, POST, PUT, DELETE, OPTIONS
    allow_headers=["*"],  # Allow Content-Type, Authorization, etc.
)

app.include_router(api_router)  # Register all CodeAudit REST endpoints


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    """Return JSON 500 inside CORSMiddleware so browsers see the real error instead of 'Failed to fetch'."""
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {exc}"},
    )


@app.get("/health")
def health_check():
    """Lightweight readiness probe reporting server status, demo mode, and Groq key state."""
    return {
        "status": "ok",
        "service": "codeaudit-ai",
        "demo_mode": settings.demo_mode,
        "groq_configured": bool(
            settings.groq_api_key and not settings.groq_api_key.startswith("gsk_your_")
        ),
    }
