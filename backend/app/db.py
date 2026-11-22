"""Persistence: SQLite at data/tdq.sqlite3 (TDQ_DB_PATH overrides the file)."""

from __future__ import annotations

import enum
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.pool import StaticPool

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "tdq.sqlite3"


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class DocState(str, enum.Enum):
    PASSED = "PASSED"  # no drift; delivered downstream
    QUARANTINED = "QUARANTINED"  # drift detected; held, never delivered
    RELEASED = "RELEASED"  # remap approved; delivered with the corrected mapping
    REJECTED = "REJECTED"  # reviewer rejected; never delivered


class StoredFile(Base):
    """An uploaded original, kept so reviewers can open exactly what was checked.

    `text` is what was read from it (text layer or OCR) before normalising.
    Nothing in the drift check reads the bytes; they are for people only.
    """
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # sha256 prefix of the bytes
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(64))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    method: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    reader: Mapped[int | None] = mapped_column(Integer, nullable=True)  # reader version that produced `text`
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Baseline(Base):
    __tablename__ = "baselines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doc_type: Mapped[str] = mapped_column(String(64), index=True)
    fingerprint: Mapped[dict[str, Any]]
    threshold: Mapped[float] = mapped_column(Float)
    n_docs: Mapped[int] = mapped_column(Integer)
    calibration: Mapped[dict[str, Any]]
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    doc_type: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    state: Mapped[DocState] = mapped_column(Enum(DocState, native_enum=False), index=True)
    baseline_id: Mapped[int] = mapped_column(ForeignKey("baselines.id"))
    extraction: Mapped[dict[str, Any]]
    fingerprint: Mapped[dict[str, Any]]
    drift: Mapped[dict[str, Any]]
    # The approved one-off remap for this document only. Stored with the
    # document for audit; never looked up for any other document.
    patch: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Documents screened together share a batch; one drifted member can hold the rest.
    batch_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    hold_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)  # "drift" | "batch"
    file_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # the uploaded original, if any
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    proposals: Mapped[list[RemapProposal]] = relationship(back_populates="document", order_by="RemapProposal.created_at")


class RemapProposal(Base):
    __tablename__ = "remap_proposals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    mapping: Mapped[dict[str, Any]]  # field -> {"label": str | None, "confidence": float, "reason": str}
    summary: Mapped[str] = mapped_column(Text, default="")
    model: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|approved|edited|rejected
    final_mapping: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="proposals")


class DownstreamRecord(Base):
    """Stand-in for the downstream system. Only the gate writes here."""

    __tablename__ = "downstream_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), unique=True)
    doc_type: Mapped[str] = mapped_column(String(64))
    values: Mapped[dict[str, Any]]
    via: Mapped[str] = mapped_column(String(16))  # "pass" | "release"
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Template(Base):
    """A template a user uploaded (product mode): the inferred field layout and
    the sample documents its baseline was learned from."""
    __tablename__ = "templates"
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    spec: Mapped[dict[str, Any]]
    samples: Mapped[list[Any]]  # [{"filename": ..., "text": ...}]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Setting(Base):
    """A choice made in the console that must outlive a backend restart (e.g. which model fixes documents)."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]]


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"), index=True, nullable=True)
    event: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict[str, Any]]
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


def make_engine(url: str | None = None):
    """SQLite engine; `url` is for tests (e.g. sqlite:///:memory:)."""
    url = url or f"sqlite:///{os.environ.get('TDQ_DB_PATH', DEFAULT_PATH)}"
    if not url.startswith("sqlite"):
        raise ValueError("storage is SQLite only")
    kwargs: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
    if ":memory:" in url:
        kwargs["poolclass"] = StaticPool
    else:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    return engine


def _add_missing_columns(engine) -> None:
    """SQLite has no migrations here; add nullable columns introduced after a database was created."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have and col.nullable:
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}'))


def make_sessionmaker(url: str | None = None) -> sessionmaker:
    return sessionmaker(make_engine(url), expire_on_commit=False)
