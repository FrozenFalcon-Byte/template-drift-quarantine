"""Watch the tracker file and fan changes out to SSE subscribers."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from pydantic import ValidationError

from . import store

log = logging.getLogger(__name__)


class Broadcaster:
    def __init__(self, path: Path | None = None, interval: float = 0.4) -> None:
        self.path = path or store.tracker_path()
        self.interval = interval
        self.latest: str | None = None  # last good snapshot, as JSON
        self.error: str | None = None  # set while the file on disk is invalid
        self._mtime: float | None = None
        self._subscribers: set[asyncio.Queue[tuple[str, str]]] = set()

    def refresh(self) -> bool:
        """Re-read the file if it changed. Returns True when subscribers were notified."""
        try:
            mtime = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            return self._fail(f"{self.path.name} not found")
        if mtime == self._mtime:
            return False
        self._mtime = mtime

        try:
            tracker, revision = store.load(self.path)
        except (ValidationError, ValueError) as exc:
            # Keep serving the last good snapshot; tell the dashboard why it's stale.
            return self._fail(f"{self.path.name} is invalid: {str(exc).splitlines()[0]}")

        payload = store.snapshot(tracker, revision).model_dump_json()
        if payload == self.latest and self.error is None:
            return False
        self.latest, self.error = payload, None
        self._publish("snapshot", payload)
        return True

    def _fail(self, message: str) -> bool:
        if message == self.error:
            return False
        log.warning(message)
        self.error = message
        self._publish("tracker_error", json.dumps({"message": message}))
        return True

    def _publish(self, event: str, data: str) -> None:
        for queue in self._subscribers:
            # Each subscriber only needs the newest state; drop anything unread.
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait((event, data))

    async def run(self) -> None:
        while True:
            self.refresh()
            await asyncio.sleep(self.interval)

    def subscribe(self) -> asyncio.Queue[tuple[str, str]]:
        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        if self.latest is not None:
            queue.put_nowait(("snapshot", self.latest))
        if self.error is not None:
            queue.put_nowait(("tracker_error", json.dumps({"message": self.error})))
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[tuple[str, str]]) -> None:
        self._subscribers.discard(queue)
