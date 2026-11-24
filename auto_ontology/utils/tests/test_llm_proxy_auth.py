"""The Claude CLI proxy's shared secret is sent to the proxy, and only to the proxy."""

import importlib

import httpx
import pytest

from auto_ontology.utils import llm_invoke

PROXY = "http://host.docker.internal:8787/v1"
TOKEN = "proxy-secret-0123456789abcdef"


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr(llm_invoke, "LLM_PROXY_TOKEN", TOKEN)
    monkeypatch.setattr(llm_invoke, "LLM_PROXY_URL", "http://host.docker.internal:8787")


def test_header_only_for_the_proxy(token):
    assert llm_invoke._proxy_headers(PROXY) == {"Authorization": f"Bearer {TOKEN}"}
    assert llm_invoke._proxy_headers("https://integrate.api.nvidia.com/v1") is None
    assert llm_invoke._proxy_headers("https://api.openai.com/v1") is None
    assert llm_invoke._proxy_headers("http://host.docker.internal:9999/v1") is None
    assert llm_invoke._proxy_headers(None) is None


def test_no_header_without_a_token(monkeypatch):
    monkeypatch.setattr(llm_invoke, "LLM_PROXY_TOKEN", "")
    assert llm_invoke._proxy_headers(PROXY) is None


def _sent_authorization(client) -> str:
    """The Authorization header the client really sends (captured by a mock transport)."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]})

    root = client.root_client.with_options(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    root.chat.completions.create(model="m", messages=[{"role": "user", "content": "hi"}])
    return seen["auth"]


def test_openai_client_sends_the_proxy_token(token):
    client = llm_invoke._build_client(model="openai/sonnet-cli", api_key="some-api-key", base_url=PROXY,
                                      temperature=0.0, max_tokens=16)
    assert _sent_authorization(client) == f"Bearer {TOKEN}"


def test_openai_client_elsewhere_keeps_its_own_key(token):
    client = llm_invoke._build_client(model="openai/gpt-x", api_key="sk-real", base_url="https://api.openai.com/v1",
                                      temperature=0.0, max_tokens=16)
    assert _sent_authorization(client) == "Bearer sk-real"


@pytest.mark.parametrize("module", ["auto_ontology.server.packs.designed", "auto_ontology.server.ecl_dashboard.ai_deck"])
def test_deck_callers_send_the_token(monkeypatch, module):
    monkeypatch.setenv("LLM_PROXY_TOKEN", TOKEN)
    mod = importlib.reload(importlib.import_module(module))
    assert mod._RUNNER_AUTH == {"Authorization": f"Bearer {TOKEN}"}
    monkeypatch.delenv("LLM_PROXY_TOKEN")
    assert importlib.reload(mod)._RUNNER_AUTH == {}
