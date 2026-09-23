"""FastAPI entry point.

For now this only serves the temporary build-progress dashboard. The drift
pipeline (baseline learner, drift scorer, quarantine gate, remap proposals)
will mount its own routers here as it gets built.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .progress.broadcast import Broadcaster
from .progress.router import build_router

broadcaster = Broadcaster()


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(broadcaster.run())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Template-Drift Quarantine", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.include_router(build_router(broadcaster))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
