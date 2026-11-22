"""FastAPI entry point.

Serves the drift pipeline API (baselines, ingestion, quarantine gate, remap
review) used by the review console in `ui/`.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import load_env
from .db import Setting, make_sessionmaker
from .drift.api import router as drift_router
from .drift.remap import default_proposer
from .drift.templates import load_registered

load_env()


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not hasattr(app.state, "sessionmaker"):
        app.state.sessionmaker = make_sessionmaker()
    with app.state.sessionmaker() as s:
        load_registered(s)  # templates users uploaded, so the pipeline knows them after a restart
        chosen = s.get(Setting, "llm")  # the model picked in the console, kept across restarts
    if not hasattr(app.state, "proposer"):
        app.state.proposer = default_proposer(chosen.value.get("provider") if chosen else None)
    yield


app = FastAPI(title="Template-Drift Quarantine", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(drift_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
