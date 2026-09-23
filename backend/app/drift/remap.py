"""Step 4: LLM-proposed, one-off field remap for a quarantined document.

The model sees the learned baseline schema for the document's template, the
labelled lines observed in *this* document (labels, positions, values), and
the drift check's reasons. It returns an old-field -> observed-label
alignment for this document. Nothing is read from or written to any store of
past remaps; every proposal starts from scratch. A human approves or edits the
proposal before it is applied (see gate.Pipeline.decide).

Orchestrated as a small LangGraph graph: propose -> validate -> (retry with
the validation errors, at most MAX_ATTEMPTS) -> done.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .corpus import parse
from .doctypes import DOC_TYPES

MAX_ATTEMPTS = 3
DEFAULT_MODEL = "anthropic/claude-sonnet-5"  # any OpenRouter model id with structured outputs


class RemapError(RuntimeError):
    pass


class MalformedOutput(RemapError):
    """The model answered, but not in the required schema; worth another attempt."""


# ------------------------------------------------------------------ context

@dataclass
class RemapContext:
    doc_type: str
    schema: list[dict[str, Any]]  # one entry per template field, from the baseline
    observed: list[dict[str, Any]]  # every labelled line in this document
    drift_reasons: list[str]

    @classmethod
    def build(cls, doc_type: str, baseline: dict[str, Any], text: str, drift: dict[str, Any]) -> RemapContext:
        kinds = {f.name: f.kind for f in DOC_TYPES[doc_type].fields}
        schema = [
            {
                "field": name,
                "kind": kinds[name],
                "baseline_labels": list(b["labels"]),
                "baseline_section": b["section"],
                "formats": list(b["shapes"])[:3],
                "example_values": b["examples"],
                "usually_present": b["null_rate"] < 0.05,
            }
            for name, b in baseline["fields"].items()
        ]
        observed = [
            {"section": sec, "position": pos, "label": label, "value": value}
            for sec, lines in parse(text).sections
            for pos, (label, value) in enumerate(lines, 1)
        ]
        return cls(doc_type, schema, observed, drift.get("reasons", [])[:12])


# ------------------------------------------------------------------ output

class FieldMapping(BaseModel):
    field: str = Field(description="Template field name, exactly as given in the schema")
    label: str | None = Field(description="Label in THIS document that holds the field's value, copied exactly; null if the field is absent")
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(description="One short sentence citing the label and value evidence")


class RemapOutput(BaseModel):
    mappings: list[FieldMapping]
    summary: str = Field(description="One or two sentences describing what changed in this document's layout")


@dataclass
class RemapResult:
    mapping: dict[str, dict[str, Any]]
    summary: str
    model: str
    attempts: int = 1
    warnings: list[str] = field(default_factory=list)


class RemapProposer(Protocol):
    def propose(self, ctx: RemapContext) -> RemapResult: ...


class LLM(Protocol):
    """Anything that turns (system, user) prompts into a RemapOutput."""

    model: str

    def complete(self, system: str, user: str) -> RemapOutput: ...


# ------------------------------------------------------------------ prompts

SYSTEM = """You align the fields of a document-extraction template with the labels in one specific document whose layout has changed.

You get the template's learned schema (each field's usual labels, value kind, formats and examples) and every labelled line in the document. For each template field, pick the one label in this document that holds that field's value, or null if the document does not contain it.

- Use only labels that appear in the document, copied exactly.
- Match on meaning and on value evidence: kind, format, magnitude, and arithmetic between related fields (for example subtotal + tax = total).
- Lines that match no template field are new fields; leave them unmapped.
- Use each document label for at most one field.
- Map every template field, including ones that did not move.
- Report lower confidence when the evidence is thin or two labels are plausible."""


def build_prompt(ctx: RemapContext, feedback: list[str] | None = None) -> str:
    parts = [
        f"Document type: {ctx.doc_type}",
        "Template schema (learned baseline):",
        json.dumps(ctx.schema, indent=1, ensure_ascii=False),
        "Labelled lines in this document, in order:",
        json.dumps(ctx.observed, indent=1, ensure_ascii=False),
        "Why the drift check quarantined it:",
        "\n".join(f"- {r}" for r in ctx.drift_reasons) or "- (none recorded)",
    ]
    if feedback:
        parts += ["Your previous answer had these problems; fix them:", "\n".join(f"- {f}" for f in feedback)]
    return "\n\n".join(parts)


def validate(ctx: RemapContext, out: RemapOutput) -> list[str]:
    errors = []
    fields = {s["field"] for s in ctx.schema}
    labels = {o["label"] for o in ctx.observed}
    seen: dict[str, str] = {}
    got = set()
    for m in out.mappings:
        if m.field not in fields:
            errors.append(f"'{m.field}' is not a template field")
            continue
        got.add(m.field)
        if m.label is None:
            continue
        if m.label not in labels:
            errors.append(f"{m.field}: label '{m.label}' does not appear in the document")
        elif m.label in seen:
            errors.append(f"label '{m.label}' is used for both {seen[m.label]} and {m.field}")
        else:
            seen[m.label] = m.field
    for missing in sorted(fields - got):
        errors.append(f"no mapping given for field '{missing}'")
    return errors


# ------------------------------------------------------------------ graph

class _State(TypedDict, total=False):
    ctx: RemapContext
    output: RemapOutput | None
    errors: list[str]
    attempts: int
    malformed: str | None


def build_graph(llm: LLM):
    def propose(state: _State) -> _State:
        user = build_prompt(state["ctx"], state.get("errors") or None)
        attempts = state.get("attempts", 0) + 1
        try:
            return {"output": llm.complete(SYSTEM, user), "attempts": attempts}
        except MalformedOutput as exc:
            if attempts >= MAX_ATTEMPTS and state.get("output") is None:
                raise
            return {"attempts": attempts, "malformed": str(exc)[:300]}

    def check(state: _State) -> _State:
        if state.get("malformed"):
            return {"errors": ["your answer was not valid JSON for the required schema; return only that JSON"],
                    "malformed": None}
        return {"errors": validate(state["ctx"], state["output"])}

    def route(state: _State) -> str:
        return "propose" if state["errors"] and state["attempts"] < MAX_ATTEMPTS else END

    g = StateGraph(_State)
    g.add_node("propose", propose)
    g.add_node("validate", check)
    g.add_edge(START, "propose")
    g.add_edge("propose", "validate")
    g.add_conditional_edges("validate", route, ["propose", END])
    return g.compile()


class GraphProposer:
    def __init__(self, llm: LLM) -> None:
        self.llm = llm
        self.graph = build_graph(llm)

    def propose(self, ctx: RemapContext) -> RemapResult:
        state = self.graph.invoke({"ctx": ctx, "errors": [], "attempts": 0})
        out: RemapOutput | None = state.get("output")
        if out is None:
            raise MalformedOutput(f"no usable answer after {state['attempts']} attempts")
        errors = state["errors"]
        valid_labels = {o["label"] for o in ctx.observed}
        mapping = {
            m.field: {"label": m.label if m.label in valid_labels else None, "confidence": m.confidence, "reason": m.reason}
            for m in out.mappings if m.field in {s["field"] for s in ctx.schema}
        }
        for s in ctx.schema:  # never leave a field out of the patch
            mapping.setdefault(s["field"], {"label": None, "confidence": 0.0, "reason": "not mapped by the model"})
        return RemapResult(mapping, out.summary, self.llm.model, state["attempts"], errors)


# ------------------------------------------------------------------ OpenRouter

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The model's JSON schema in the strict-mode subset: every property
    required, no extra keys, no numeric bounds (pydantic re-checks those)."""
    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            node = {k: walk(v) for k, v in node.items()
                    if k not in ("minimum", "maximum", "title", "default")}
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            return node
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node
    return walk(model.model_json_schema())


class OpenRouterLLM:
    """Any OpenRouter model with structured (JSON schema) output.

    Routing is restricted to providers that honour the response schema, and
    the reply is validated with pydantic before it reaches the graph.
    """

    def __init__(self, model: str | None = None, api_key: str | None = None, timeout: float = 180,
                 backoff: tuple[float, ...] = (5, 20, 60)) -> None:
        import httpx

        key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise RemapError("no OpenRouter credentials; set OPENROUTER_API_KEY")
        self.model = model or os.environ.get("TDQ_REMAP_MODEL", DEFAULT_MODEL)
        self.client = httpx.Client(timeout=timeout, headers={
            "Authorization": f"Bearer {key}",
            "X-Title": "Template-Drift Quarantine",
        })
        self.schema = strict_schema(RemapOutput)
        self.backoff = backoff

    def complete(self, system: str, user: str) -> RemapOutput:
        import httpx

        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "remap", "strict": True, "schema": self.schema}},
            "provider": {"require_parameters": True},
            "max_tokens": int(os.environ.get("TDQ_REMAP_MAX_TOKENS", "4000")),
        }
        for wait in (*self.backoff, None):
            try:
                r = self.client.post(OPENROUTER_URL, json=body)
            except httpx.HTTPError as exc:
                raise RemapError(f"could not reach OpenRouter: {exc}") from exc
            if r.status_code != 429 or wait is None:
                break
            time.sleep(float(r.headers.get("retry-after") or wait))
        if r.status_code == 401:
            raise RemapError("OpenRouter credentials invalid")
        if r.status_code == 402:
            raise RemapError("OpenRouter account is out of credits")
        if r.status_code == 429:
            raise RemapError("rate limited by OpenRouter; retry shortly")
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400 or "error" in data:
            msg = (data.get("error") or {}).get("message") or r.text[:200]
            raise RemapError(f"OpenRouter error {r.status_code}: {msg}")
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content")
        if not content:
            raise RemapError(f"no output from {self.model} (finish_reason={choice.get('finish_reason')})")
        self.model = data.get("model", self.model)  # the model OpenRouter actually served
        try:
            return RemapOutput.model_validate_json(_strip_fences(content))
        except ValueError as exc:
            raise MalformedOutput(f"{self.model} returned output that does not fit the schema: {exc}") from exc


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return text


def default_proposer() -> RemapProposer | None:
    """An OpenRouter-backed proposer, or None when OPENROUTER_API_KEY is not set."""
    if os.environ.get("TDQ_REMAP_DISABLED"):
        return None
    try:
        return GraphProposer(OpenRouterLLM())
    except RemapError:
        return None
