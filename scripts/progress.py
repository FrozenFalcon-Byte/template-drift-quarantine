#!/usr/bin/env python3
"""Update the build tracker that drives the live progress dashboard.

Every command rewrites progress/progress.json atomically; the backend picks
the change up within half a second and pushes it to open dashboards.

    scripts/progress.py show
    scripts/progress.py task p2.1 active
    scripts/progress.py task p2.1 done --note "fingerprints stored per template"
    scripts/progress.py log note "Picked Jaccard for field-set overlap" --phase p3
    scripts/progress.py focus "Writing the drift scorer"
    scripts/progress.py metric detection_rate 94.2
    scripts/progress.py guardrail no_ocr_primary at_risk --note "..."
    scripts/progress.py question add llm "Which LLM provider?"
    scripts/progress.py question answer llm "Azure OpenAI"
    scripts/progress.py add p8 "Draft claims" --phase-title "Patent readiness"
    scripts/progress.py init [--force]
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.progress import store  # noqa: E402
from app.progress.models import (  # noqa: E402
    Guardrail,
    LogEntry,
    Metric,
    Phase,
    Project,
    Question,
    Task,
    Tracker,
)

LOG_LIMIT = 200


def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def seed() -> Tracker:
    def phase(pid: str, title: str, summary: str, tasks: list[str], step: int | None = None) -> Phase:
        return Phase(
            id=pid,
            title=title,
            summary=summary,
            mechanism_step=step,
            tasks=[Task(id=f"{pid}.{i}", title=t) for i, t in enumerate(tasks, 1)],
        )

    return Tracker(
        project=Project(
            name="Template-Drift Quarantine",
            tagline=(
                "Catch document layouts that drift, hold the document back, "
                "and propose a field remap for a human to approve."
            ),
            started_at=now(),
        ),
        focus="Setting up the repo and the live build dashboard",
        updated_at=now(),
        phases=[
            phase("p0", "Foundations", "Repo, build tracker and this live dashboard.", [
                "Scaffold repo (backend, dashboard, tracker)",
                "Tracker file + CLI for updates",
                "FastAPI progress API with live SSE stream",
                "Live dashboard UI",
                "Verify end-to-end live updates",
            ]),
            phase("p1", "Synthetic corpus", "2–3 document types, clean samples, injected layout drift, ground truth.", [
                "Choose document types and field variants",
                "Generator for normal documents",
                "Drift injector (renames, reorders, section splits, format swaps)",
                "Base extraction layer with per-template mapping and confidence scores",
                "Ground-truth labels for every injected silent error",
            ]),
            phase("p2", "Baseline fingerprint", "Learn each template's structure from normal documents.", [
                "Field set and field identifiers",
                "Data types and value patterns (regex / format)",
                "Null rates",
                "Relative ordering and section structure",
                "Persist fingerprints in SQLite",
            ], step=1),
            phase("p3", "Drift scorer", "Distance between a document's fingerprint and the template baseline.", [
                "Field-set overlap score",
                "Type-consistency score",
                "Pattern-conformance score",
                "Ordering / section distance",
                "Combined score and threshold calibration",
            ], step=2),
            phase("p4", "Quarantine gate", "A real PASS / QUARANTINED pipeline state, not a lowered score.", [
                "Document state machine (PASS / QUARANTINED / RELEASED)",
                "Downstream sink only reads PASS or RELEASED",
                "Quarantine queue and audit trail",
            ], step=3),
            phase("p5", "LLM remap proposal", "LangGraph node proposes a one-off old-field to new-field patch.", [
                "LangGraph node: old schema + observed fields + sample values",
                "Structured mapping output with per-field rationale",
                "Apply approved patch to that document only",
                "Test: no patch is stored or reused across documents",
            ], step=4),
            phase("p6", "Approval UI", "Review quarantined documents and approve, edit or reject the remap.", [
                "Quarantine queue view",
                "Drift explanation and remap diff",
                "Approve / edit / reject actions",
                "Release downstream with the corrected mapping",
            ]),
            phase("p7", "Measurement", "The numbers behind the technical-effect claim.", [
                "Experiment harness over injected-drift corpus",
                "Silent-error rate with no detector",
                "Detection rate, latency and false-quarantine rate",
                "High-confidence silent errors vs. errors this system catches",
                "Remap acceptance / accuracy and final report",
            ]),
        ],
        metrics=[
            Metric(id="high_conf_share", label="High-confidence silent errors",
                   description="Share of injected silent errors that standard confidence routing would pass.",
                   higher_is_better=False, core=True),
            Metric(id="high_conf_caught", label="High-confidence errors caught",
                   description="Share of those high-confidence errors this system quarantines.",
                   core=True, target=95),
            Metric(id="silent_wrong_no_detector", label="Silent-wrong rate, no detector",
                   description="Wrong values reaching downstream on drifted documents without the gate.",
                   higher_is_better=False),
            Metric(id="detection_rate", label="Drift detection rate",
                   description="Drifted documents flagged by the fingerprint check.", target=95),
            Metric(id="detection_latency", label="Detection latency", unit="ms",
                   description="Median time to fingerprint and score one document.",
                   higher_is_better=False, target=50),
            Metric(id="residual_silent", label="Residual silent errors",
                   description="Wrong values still reaching downstream with the gate on.",
                   higher_is_better=False, target=1),
            Metric(id="false_quarantine", label="False-quarantine rate",
                   description="Clean documents held back by mistake.",
                   higher_is_better=False, target=5),
            Metric(id="remap_acceptance", label="Remap acceptance",
                   description="LLM remap patches approved without edits.", target=80),
        ],
        guardrails=[
            Guardrail(id="no_ocr_primary", rule="Text and field-schema signals only",
                      why="OCR or visual layout as the main drift signal overlaps Xerox, Intuit and Hyperscience."),
            Guardrail(id="no_template_regen", rule="Remap patch, never template regeneration",
                      why="Generating a new template on drift is covered by US 12,463,819."),
            Guardrail(id="no_patch_library", rule="Each patch is one-off, never reused",
                      why="A reusable library or graph of transformations is covered by Tamr, US 11,003,636."),
            Guardrail(id="not_confidence_routing", rule="Catch high-confidence wrong values",
                      why="Low-confidence review routing misses the errors this system exists to catch."),
        ],
        questions=[
            Question(id="location", text="Where should the project live?", status="answered",
                     answer="A separate repo next to Portfolio"),
            Question(id="llm", text="Which LLM provider should the remap step use?"),
            Question(id="postgres", text="Postgres: local Docker or the existing Azure instance?"),
        ],
        log=[LogEntry(ts=now(), kind="start", message="Project kicked off", phase="p0")],
    )


def find_task(tracker: Tracker, task_id: str) -> tuple[Phase, Task]:
    for phase in tracker.phases:
        for task in phase.tasks:
            if task.id == task_id:
                return phase, task
    sys.exit(f"unknown task {task_id!r}")


def add_log(tracker: Tracker, kind: str, message: str, phase: str | None = None) -> None:
    tracker.log.append(LogEntry(ts=now(), kind=kind, message=message, phase=phase))
    del tracker.log[:-LOG_LIMIT]


def cmd_task(tracker: Tracker, args: argparse.Namespace) -> None:
    phase, task = find_task(tracker, args.id)
    task.status = args.status
    task.updated_at = now()
    if args.note is not None:
        task.note = args.note or None
    kind = {"active": "start", "done": "done", "blocked": "blocker"}.get(args.status, "note")
    verb = {"active": "Started", "done": "Finished", "blocked": "Blocked on", "todo": "Reopened"}[args.status]
    message = f"{verb}: {task.title}"
    if args.note:
        message += f" — {args.note}"
    add_log(tracker, kind, message, phase.id)


def cmd_add(tracker: Tracker, args: argparse.Namespace) -> None:
    """Add a task to a phase, creating the phase when --phase-title is given."""
    phase = next((ph for ph in tracker.phases if ph.id == args.phase), None)
    if phase is None:
        if not args.phase_title:
            sys.exit(f"unknown phase {args.phase!r}; pass --phase-title to create it")
        phase = Phase(id=args.phase, title=args.phase_title, summary=args.summary or "")
        tracker.phases.append(phase)
    task = Task(id=f"{phase.id}.{len(phase.tasks) + 1}", title=args.title, updated_at=now())
    phase.tasks.append(task)
    add_log(tracker, "note", f"Planned: {task.title}", phase.id)
    print(task.id)


def cmd_log(tracker: Tracker, args: argparse.Namespace) -> None:
    add_log(tracker, args.kind, args.message, args.phase)


def cmd_focus(tracker: Tracker, args: argparse.Namespace) -> None:
    tracker.focus = args.text


def cmd_metric(tracker: Tracker, args: argparse.Namespace) -> None:
    metric = next((m for m in tracker.metrics if m.id == args.id), None)
    if metric is None:
        sys.exit(f"unknown metric {args.id!r}; known: {', '.join(m.id for m in tracker.metrics)}")
    metric.value = None if args.value == "clear" else float(args.value)
    metric.updated_at = now()
    if metric.value is not None:
        unit = "" if metric.unit == "count" else metric.unit
        add_log(tracker, "metric", f"{metric.label}: {metric.value:g}{unit}")


def cmd_guardrail(tracker: Tracker, args: argparse.Namespace) -> None:
    rail = next((g for g in tracker.guardrails if g.id == args.id), None)
    if rail is None:
        sys.exit(f"unknown guardrail {args.id!r}")
    rail.status = args.status
    rail.note = args.note
    if args.status != "held":
        add_log(tracker, "blocker", f"Guardrail {args.status.replace('_', ' ')}: {rail.rule}")


def cmd_question(tracker: Tracker, args: argparse.Namespace) -> None:
    existing = next((q for q in tracker.questions if q.id == args.id), None)
    if args.action == "add":
        if existing:
            sys.exit(f"question {args.id!r} exists")
        tracker.questions.append(Question(id=args.id, text=args.text))
    else:
        if existing is None:
            sys.exit(f"unknown question {args.id!r}")
        existing.status, existing.answer = "answered", args.text
        add_log(tracker, "decision", f"{existing.text} → {args.text}")


def cmd_show(tracker: Tracker, _: argparse.Namespace) -> None:
    snap = store.snapshot(tracker, "-")
    print(f"{tracker.project.name}: {snap.overall_percent:.0f}% ({snap.tasks_done}/{snap.tasks_total} tasks)")
    print(f"Focus: {tracker.focus}\n")
    marks = {"todo": " ", "active": ">", "done": "x", "blocked": "!"}
    for phase, summary in zip(tracker.phases, snap.phases):
        print(f"{phase.id}  {phase.title}  [{summary.status}] {summary.done}/{summary.total}")
        for task in phase.tasks:
            print(f"   [{marks[task.status]}] {task.id}  {task.title}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("--force", action="store_true")
    sub.add_parser("show")

    p = sub.add_parser("task")
    p.add_argument("id")
    p.add_argument("status", choices=["todo", "active", "done", "blocked"])
    p.add_argument("--note")

    p = sub.add_parser("add")
    p.add_argument("phase")
    p.add_argument("title")
    p.add_argument("--phase-title")
    p.add_argument("--summary")

    p = sub.add_parser("log")
    p.add_argument("kind", choices=["note", "decision", "blocker", "test", "start", "done"])
    p.add_argument("message")
    p.add_argument("--phase")

    p = sub.add_parser("focus")
    p.add_argument("text")

    p = sub.add_parser("metric")
    p.add_argument("id")
    p.add_argument("value", help="a number, or 'clear'")

    p = sub.add_parser("guardrail")
    p.add_argument("id")
    p.add_argument("status", choices=["held", "at_risk", "violated"])
    p.add_argument("--note")

    p = sub.add_parser("question")
    p.add_argument("action", choices=["add", "answer"])
    p.add_argument("id")
    p.add_argument("text")

    args = parser.parse_args()
    path = store.tracker_path()

    if args.cmd == "init":
        if path.exists() and not args.force:
            sys.exit(f"{path} exists; pass --force to overwrite")
        path.parent.mkdir(parents=True, exist_ok=True)
        store.save(seed(), path)
        print(f"wrote {path}")
        return

    tracker, _ = store.load(path)
    handler = globals()[f"cmd_{args.cmd}"]
    handler(tracker, args)
    if args.cmd != "show":
        tracker.updated_at = now()
        store.save(tracker, path)


if __name__ == "__main__":
    main()
