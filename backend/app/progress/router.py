"""HTTP + Server-Sent Events endpoints for the progress dashboard."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from .broadcast import Broadcaster

HEARTBEAT_SECONDS = 15


def build_router(broadcaster: Broadcaster) -> APIRouter:
    router = APIRouter(prefix="/api/progress", tags=["progress"])

    @router.get("")
    def get_progress() -> Response:
        broadcaster.refresh()
        if broadcaster.latest is None:
            raise HTTPException(503, broadcaster.error or "tracker not loaded")
        return Response(broadcaster.latest, media_type="application/json")

    @router.get("/stream")
    async def stream(request: Request) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            queue = broadcaster.subscribe()
            try:
                yield "retry: 2000\n\n"
                while not await request.is_disconnected():
                    try:
                        event, data = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    yield f"event: {event}\ndata: {data}\n\n"
            finally:
                broadcaster.unsubscribe(queue)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
