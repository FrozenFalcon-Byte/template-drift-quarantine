"""Read, write and roll up the tracker file."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from .models import PhaseSummary, Snapshot, Status, Tracker

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "progress" / "progress.json"


def tracker_path() -> Path:
    return Path(os.environ.get("TDQ_PROGRESS_FILE", DEFAULT_PATH))


def load(path: Path | None = None) -> tuple[Tracker, str]:
    """Return the tracker and a revision hash of the file's bytes."""
    raw = (path or tracker_path()).read_bytes()
    return Tracker.model_validate_json(raw), hashlib.sha1(raw).hexdigest()[:12]


def save(tracker: Tracker, path: Path | None = None) -> None:
    """Write atomically so the watcher never reads a half-written file."""
    target = path or tracker_path()
    data = tracker.model_dump_json(indent=2, exclude_none=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".progress-", suffix=".json")
    with os.fdopen(fd, "w") as fh:
        fh.write(data)
    os.replace(tmp, target)


def phase_status(statuses: list[Status]) -> Status:
    if not statuses:
        return "todo"
    if "blocked" in statuses:
        return "blocked"
    if all(s == "done" for s in statuses):
        return "done"
    if any(s in ("active", "done") for s in statuses):
        return "active"
    return "todo"


def snapshot(tracker: Tracker, revision: str) -> Snapshot:
    summaries: list[PhaseSummary] = []
    for phase in tracker.phases:
        statuses = [t.status for t in phase.tasks]
        done = statuses.count("done")
        total = len(statuses)
        summaries.append(
            PhaseSummary(
                id=phase.id,
                status=phase_status(statuses),
                done=done,
                total=total,
                percent=round(100 * done / total, 1) if total else 0.0,
            )
        )

    tasks_done = sum(s.done for s in summaries)
    tasks_total = sum(s.total for s in summaries)
    active = next((s.id for s in summaries if s.status in ("active", "blocked")), None)
    if active is None:
        active = next((s.id for s in summaries if s.status != "done"), None)

    return Snapshot(
        tracker=tracker,
        overall_percent=round(100 * tasks_done / tasks_total, 1) if tasks_total else 0.0,
        tasks_done=tasks_done,
        tasks_total=tasks_total,
        active_phase=active,
        phases=summaries,
        revision=revision,
    )
