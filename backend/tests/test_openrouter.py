import json

import httpx
import pytest
from app.drift.remap import (
    OpenRouterLLM,
    RemapError,
    RemapOutput,
    default_proposer,
    strict_schema,
)

REPLY = {"mappings": [{"field": "total_amount", "label": "Amount Due", "confidence": 0.9, "reason": "money, largest"}],
         "summary": "Total relabelled"}


def llm_with(handler) -> OpenRouterLLM:
    llm = OpenRouterLLM(model="test/model:free", api_key="k", backoff=())
    llm.client = httpx.Client(transport=httpx.MockTransport(handler), headers=llm.client.headers)
    return llm


def test_parses_structured_reply_and_sends_schema():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content), auth=req.headers["authorization"])
        return httpx.Response(200, json={"model": "test/model-2026", "choices": [
            {"message": {"content": json.dumps(REPLY)}, "finish_reason": "stop"}]})

    llm = llm_with(handler)
    out = llm.complete("sys", "user")
    assert out.mappings[0].label == "Amount Due"
    assert llm.model == "test/model-2026"
    assert seen["auth"] == "Bearer k"
    assert seen["response_format"]["json_schema"]["strict"] is True
    assert seen["provider"] == {"require_parameters": True}


def test_strict_schema_closes_every_object():
    def objects(n):
        if isinstance(n, dict):
            if n.get("type") == "object":
                yield n
            for v in n.values():
                yield from objects(v)
        elif isinstance(n, list):
            for v in n:
                yield from objects(v)

    schema = strict_schema(RemapOutput)
    for obj in objects(schema):
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])
    assert "maximum" not in json.dumps(schema)


@pytest.mark.parametrize("status,body,msg", [
    (401, {"error": {"message": "bad key"}}, "credentials invalid"),
    (402, {"error": {"message": "no credits"}}, "needing payment"),
    (429, {"error": {"message": "slow down"}}, "rate limited"),
    (400, {"error": {"message": "schema unsupported"}}, "schema unsupported"),
    (200, {"choices": [{"message": {"content": "not json"}, "finish_reason": "stop"}]}, "does not fit"),
    (200, {"choices": [{"message": {"content": None}, "finish_reason": "length"}]}, "finish_reason=length"),
])
def test_failures_become_remap_errors(status, body, msg):
    llm = llm_with(lambda req: httpx.Response(status, json=body))
    with pytest.raises(RemapError, match=msg):
        llm.complete("s", "u")


def test_paid_openrouter_models_are_refused():
    with pytest.raises(RemapError, match="paid"):
        OpenRouterLLM(model="anthropic/claude-sonnet-5", api_key="k")


def test_openrouter_without_key_means_no_proposer(monkeypatch):
    monkeypatch.setenv("TDQ_LLM_PROVIDER", "openrouter")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("TDQ_REMAP_DISABLED", raising=False)
    assert default_proposer() is None


def test_default_provider_is_local_ollama(monkeypatch):
    from app.drift.remap import ChatLLM
    for var in ("TDQ_LLM_PROVIDER", "TDQ_LLM_BASE_URL", "TDQ_REMAP_MODEL"):
        monkeypatch.delenv(var, raising=False)
    llm = ChatLLM()
    assert llm.base_url == "http://localhost:11434/v1" and llm.model == "qwen2.5:7b"


def test_rate_limit_is_retried():
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "slow"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(REPLY)}, "finish_reason": "stop"}]})

    llm = llm_with(handler)
    llm.backoff = (0,)
    assert llm.complete("s", "u").summary == "Total relabelled"
    assert len(calls) == 2


def test_graph_retries_malformed_output():
    from app.drift.remap import (
        FieldMapping,
        GraphProposer,
        MalformedOutput,
        RemapContext,
    )

    class Flaky:
        model = "flaky"
        n = 0

        def complete(self, system, user):
            self.n += 1
            if self.n == 1:
                raise MalformedOutput("bad json")
            return RemapOutput(summary="ok", mappings=[
                FieldMapping(field="total_amount", label="Total", confidence=1, reason="same label")])

    ctx = RemapContext("invoice", [{"field": "total_amount"}], [{"label": "Total"}], [])
    llm = Flaky()
    res = GraphProposer(llm).propose(ctx)
    assert llm.n == 2 and res.summary == "ok"


def test_constrained_output_only_allows_document_labels():
    from app.drift.remap import RemapContext, constrained_output

    ctx = RemapContext("invoice", [{"field": "total_amount"}, {"field": "tax"}],
                       [{"label": "Amount Due"}, {"label": "GST"}], [])
    model = constrained_output(ctx)
    schema = json.dumps(strict_schema(model))
    assert '"Amount Due"' in schema and '"GST"' in schema
    ok = {"mappings": [{"field": "tax", "label": "GST", "confidence": 1, "reason": "r"}], "summary": "s"}
    assert model.model_validate(ok)
    with pytest.raises(ValueError):
        model.model_validate({**ok, "mappings": [{**ok["mappings"][0], "label": "INV-123"}]})


def test_schema_rejection_by_provider_falls_back_to_plain_json():
    """Groq answers 400 json_validate_failed when the model misses the schema; ask again in JSON mode."""
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        if len(bodies) == 1:
            return httpx.Response(400, json={"error": {"message": "Failed to validate JSON.", "code": "json_validate_failed"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(REPLY)}, "finish_reason": "stop"}]})

    out = llm_with(handler).complete("sys", "user")
    assert out.summary == "Total relabelled" and len(bodies) == 2
    assert bodies[1]["response_format"] == {"type": "json_object"}
    assert "JSON schema" in bodies[1]["messages"][0]["content"]
