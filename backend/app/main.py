"""FastAPI entrypoint.

Run locally with:

    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000

If `frontend/dist` exists (after `npm run build` in `frontend/`), the built
React Native Web UI is served at http://localhost:8000/ — a single process
serves the whole demo. During development the Vite dev server (port 5173)
proxies API/WS calls here instead.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import get_settings
from .rag.seed_data import seed
from .rag.store import store

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Seed the multi-source business context (idempotent per process).
    if not store.categories():
        seed(store)
    settings = get_settings()
    logging.getLogger(__name__).info(
        "model backend: %s",
        "openai-compatible gateway" if settings.has_llm_credentials else "mock (no API key)",
    )
    # Optionally load the custom Snowflake MCP tools (no-op unless enabled).
    from .mcp.client import startup_load_mcp_tools

    await startup_load_mcp_tools()
    yield


app = FastAPI(title="LangGraph Agentic Runtime", version="0.1.0", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

# Serve the built frontend when available (production-style single process).
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
