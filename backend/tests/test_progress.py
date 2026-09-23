import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from app.progress import store  # noqa: E402
from app.progress.broadcast import Broadcaster  # noqa: E402

import progress as cli  # noqa: E402


@pytest.fixture
def tracker_file(tmp_path: Path) -> Path:
    path = tmp_path / "progress.json"
    store.save(cli.seed(), path)
    return path


def test_phase_status_rollup():
    assert store.phase_status([]) == "todo"
    assert store.phase_status(["todo", "todo"]) == "todo"
    assert store.phase_status(["done", "todo"]) == "active"
    assert store.phase_status(["done", "done"]) == "done"
    assert store.phase_status(["done", "blocked"]) == "blocked"


def test_snapshot_percentages(tracker_file: Path):
    tracker, rev = store.load(tracker_file)
    tracker.phases[0].tasks[0].status = "done"
    tracker.phases[0].tasks[1].status = "active"
    snap = store.snapshot(tracker, rev)
    total = sum(len(p.tasks) for p in tracker.phases)
    assert snap.tasks_total == total
    assert snap.tasks_done == 1
    assert snap.overall_percent == round(100 / total, 1)
    assert snap.active_phase == "p0"
    assert snap.phases[0].percent == 20.0


def test_active_phase_falls_through_finished_phases(tracker_file: Path):
    tracker, rev = store.load(tracker_file)
    for task in tracker.phases[0].tasks:
        task.status = "done"
    assert store.snapshot(tracker, rev).active_phase == "p1"


def test_broadcaster_pushes_changes_and_keeps_last_good(tracker_file: Path):
    b = Broadcaster(tracker_file)
    queue = b.subscribe()
    assert b.refresh()
    event, data = queue.get_nowait()
    assert event == "snapshot"
    assert json.loads(data)["tracker"]["focus"]

    # No change on disk -> nothing pushed.
    assert not b.refresh()

    good = b.latest
    tracker_file.write_text("{ not json")
    os.utime(tracker_file, ns=(1, 1))
    assert b.refresh()
    event, data = queue.get_nowait()
    assert event == "tracker_error"
    assert b.latest == good

    tracker = cli.seed()
    tracker.focus = "Recovered"
    store.save(tracker, tracker_file)
    assert b.refresh()
    event, data = queue.get_nowait()
    assert event == "snapshot"
    assert json.loads(data)["tracker"]["focus"] == "Recovered"
    assert b.error is None


def test_new_subscriber_gets_current_state(tracker_file: Path):
    b = Broadcaster(tracker_file)
    b.refresh()
    event, _ = b.subscribe().get_nowait()
    assert event == "snapshot"


def test_get_endpoint(tracker_file: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main.broadcaster, "path", tracker_file)
    monkeypatch.setattr(main.broadcaster, "_mtime", None)
    with TestClient(main.app) as client:
        body = client.get("/api/progress").json()
    assert body["tasks_total"] > 0
    assert body["tracker"]["project"]["name"] == "Template-Drift Quarantine"
