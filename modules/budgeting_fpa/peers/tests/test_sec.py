"""SEC adapter: User-Agent, rate limit, retries, cache, parsing - all offline (httpx mocked)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from modules.budgeting_fpa.peers import sec


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


def _free_limiter() -> sec.RateLimiter:
    clock = FakeClock()
    return sec.RateLimiter(1000, 1.0, clock=clock.now, sleep=clock.sleep)


def _client(handler, tmp_path=None, **kw) -> sec.SecClient:
    delays: list[float] = []
    client = sec.SecClient(
        tmp_path,
        transport=httpx.MockTransport(handler),
        limiter=kw.pop("limiter", _free_limiter()),
        sleep=delays.append,
        **kw,
    )
    client.delays = delays  # type: ignore[attr-defined]
    return client


# ---------------------------------------------------------------- User-Agent


def test_default_user_agent_is_the_organisational_one() -> None:
    assert sec.DEFAULT_USER_AGENT == (
        "FrontierFinance-PeerBenchmark/0.1 (local demo; peer-benchmarking@frontier-finance.example)"
    )
    assert "@gmail" not in sec.DEFAULT_USER_AGENT
    assert not sec.is_personal_address(sec.DEFAULT_USER_AGENT)


def test_user_agent_default_and_configurable(monkeypatch) -> None:
    monkeypatch.delenv(sec.USER_AGENT_ENV, raising=False)
    assert sec.resolve_user_agent() == sec.DEFAULT_USER_AGENT
    monkeypatch.setenv(sec.USER_AGENT_ENV, "AcmeFPA/2.0 (finance-ops@acme.example)")
    assert sec.resolve_user_agent() == "AcmeFPA/2.0 (finance-ops@acme.example)"

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, json={})

    client = _client(handler)
    client.get("https://data.sec.gov/x.json")
    assert seen == ["AcmeFPA/2.0 (finance-ops@acme.example)"]
    assert client.user_agent_is_default is False


@pytest.mark.parametrize("ua", ["Me jane.doe@gmail.com", "x (someone@hotmail.co.uk)", "a b@yahoo.com", ""])
def test_personal_or_empty_user_agent_refused(monkeypatch, ua: str) -> None:
    monkeypatch.setenv(sec.USER_AGENT_ENV, ua)
    if ua:
        with pytest.raises(ValueError):
            sec.resolve_user_agent()
    with pytest.raises(ValueError):
        sec.validate_user_agent(ua)


# ---------------------------------------------------------------- rate limit


def test_rate_limiter_allows_at_most_five_per_second_with_fake_clock() -> None:
    clock = FakeClock()
    limiter = sec.RateLimiter(5, 1.0, clock=clock.now, sleep=clock.sleep)
    stamps = [limiter.acquire() for _ in range(23)]
    for i, t in enumerate(stamps):
        in_window = [s for s in stamps if t <= s < t + 1.0 - 1e-6]
        assert len(in_window) <= 5, (i, in_window)
    assert stamps[5] >= 1.0 - 1e-6  # the sixth call waited a full second
    assert stamps[-1] >= 4.0 - 1e-6  # 23 calls need at least 4 seconds
    assert clock.sleeps  # it slept instead of exceeding the limit


def test_process_limiter_is_shared_and_below_sec_limit() -> None:
    assert sec.MAX_REQUESTS_PER_SECOND == 5 < 10
    assert sec.PROCESS_RATE_LIMITER.max_calls == 5
    a, b = sec.SecClient(), sec.SecClient()
    assert a.limiter is b.limiter is sec.PROCESS_RATE_LIMITER


def test_every_request_goes_through_the_limiter() -> None:
    clock = FakeClock()
    limiter = sec.RateLimiter(5, 1.0, clock=clock.now, sleep=clock.sleep)
    client = _client(lambda r: httpx.Response(200, json={}), limiter=limiter)
    for i in range(12):
        client.get(f"https://data.sec.gov/{i}.json")
    assert client.request_count == 12
    assert clock.t >= 2.0 - 1e-6  # 12 requests at 5/s take more than 2 seconds


# ------------------------------------------------------------------- retries


def test_retries_on_429_and_5xx_then_succeeds() -> None:
    answers = iter([
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(503),
        httpx.Response(200, json={"ok": True}),
    ])
    client = _client(lambda r: next(answers))
    resp = client.get("https://data.sec.gov/a.json")
    assert resp.json() == {"ok": True}
    assert client.request_count == 3
    assert client.delays == [2.0, 2.0]  # Retry-After honoured, then backoff 1*2**1


def test_gives_up_after_three_retries() -> None:
    client = _client(lambda r: httpx.Response(503))
    with pytest.raises(sec.SecHttpError) as err:
        client.get("https://data.sec.gov/a.json")
    assert err.value.attempts == 4 and err.value.status_code == 503
    assert client.request_count == 4
    assert client.delays == [1.0, 2.0, 4.0]


def test_client_errors_are_not_retried() -> None:
    client = _client(lambda r: httpx.Response(404))
    with pytest.raises(sec.SecHttpError) as err:
        client.get("https://data.sec.gov/missing.json")
    assert err.value.attempts == 1 and client.request_count == 1


def test_timeouts_are_retried() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectTimeout("slow", request=request)
        return httpx.Response(200, json=[1])

    client = _client(handler)
    assert client.get("https://data.sec.gov/t.json").json() == [1]
    assert calls["n"] == 3


def test_retries_are_bounded_at_three() -> None:
    with pytest.raises(ValueError):
        sec.SecClient(max_retries=4)


# --------------------------------------------------------------------- cache


def test_cache_keyed_by_url_with_sha256_and_fetched_at(tmp_path) -> None:
    body = {"facts": {}}
    client = _client(lambda r: httpx.Response(200, json=body), tmp_path, now=lambda: "2026-11-12T00:00:00Z")
    first = client.get("https://data.sec.gov/c.json")
    assert first.from_cache is False and client.request_count == 1
    metas = list(tmp_path.glob("*.meta.json"))
    assert len(metas) == 1
    meta = json.loads(metas[0].read_text())
    assert meta["url"] == "https://data.sec.gov/c.json"
    assert meta["sha256"] == first.sha256 and len(first.sha256) == 64
    assert meta["fetched_at"] == "2026-11-12T00:00:00Z"

    def boom(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network used despite cache")

    second_client = _client(boom, tmp_path)
    second = second_client.get("https://data.sec.gov/c.json")
    assert second.from_cache is True and second.sha256 == first.sha256
    assert second.fetched_at == "2026-11-12T00:00:00Z"
    assert second_client.request_count == 0


def test_damaged_cache_entry_is_a_miss(tmp_path) -> None:
    client = _client(lambda r: httpx.Response(200, json={"v": 1}), tmp_path)
    client.get("https://data.sec.gov/d.json")
    body_file = next(tmp_path.glob("*.body"))
    body_file.write_bytes(b'{"v": 2}')
    again = _client(lambda r: httpx.Response(200, json={"v": 1}), tmp_path)
    assert again.get("https://data.sec.gov/d.json").json() == {"v": 1}
    assert again.request_count == 1


# ------------------------------------------------------------------- parsing


SAMPLE = {
    "cik": 1234,
    "entityName": "Example Corp",
    "facts": {
        "us-gaap": {
            "Revenues": {"units": {"USD": [
                {"start": "2023-01-01", "end": "2023-12-31", "val": 1000, "accn": "0001-24-000001",
                 "fy": 2023, "fp": "FY", "form": "10-K", "filed": "2024-02-20", "frame": "CY2023"},
                {"start": "2023-01-01", "end": "2023-03-31", "val": 240, "accn": "0001-23-000009",
                 "fy": 2023, "fp": "Q1", "form": "10-Q", "filed": "2023-05-01"},
            ]}},
            "Assets": {"units": {"USD": [
                {"end": "2023-12-31", "val": 5000.5, "accn": "0001-24-000001", "fy": 2023, "fp": "FY",
                 "form": "10-K", "filed": "2024-02-20"},
            ]}},
        },
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            {"end": "2024-02-01", "val": 10, "accn": "0001-24-000001", "fy": 2023, "fp": "FY",
             "form": "10-K", "filed": "2024-02-20"}]}}},
    },
}


def test_parse_company_facts_keeps_every_field_as_reported() -> None:
    facts = sec.parse_company_facts(SAMPLE, taxonomies={"us-gaap"}, forms={"10-K"})
    assert len(facts) == 2
    rev = next(f for f in facts if f.concept == "Revenues")
    assert (rev.taxonomy, rev.unit, rev.value, rev.start, rev.end) == ("us-gaap", "USD", 1000, "2023-01-01",
                                                                       "2023-12-31")
    assert (rev.fy, rev.fp, rev.form, rev.filed, rev.accn, rev.frame) == (
        2023, "FY", "10-K", "2024-02-20", "0001-24-000001", "CY2023")
    assets = next(f for f in facts if f.concept == "Assets")
    assert assets.start is None and assets.period_type == "instant" and assets.value == 5000.5
    assert sec.RawFact.from_dict(rev.to_dict()) == rev
    assert len(sec.parse_company_facts(SAMPLE)) == 4


def test_ticker_map_and_cik_helpers() -> None:
    doc = {"0": {"cik_str": 85961, "ticker": "R", "title": "RYDER SYSTEM INC"}}
    entry = sec.parse_ticker_map(doc)["R"]
    assert entry.cik == 85961 and entry.cik10 == "0000085961"
    assert sec.company_facts_url(85961) == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000085961.json"
    assert sec.cik10("CIK0000085961") == "0000085961"
    with pytest.raises(ValueError):
        sec.cik10("R")


def test_no_network_on_import_or_construction() -> None:
    root = Path(__file__).resolve().parents[4]
    code = (
        "import httpx\n"
        "def refuse(*a, **k):\n"
        "    raise SystemExit('network request on import')\n"
        "httpx.Client.send = refuse\n"
        "httpx.AsyncClient.send = refuse\n"
        "import modules.budgeting_fpa.peers.build_fixtures, modules.budgeting_fpa.peers.compute\n"
        "import modules.budgeting_fpa.peers.synthetic, modules.budgeting_fpa.peers.sec as sec\n"
        "c = sec.SecClient()\n"
        "assert c._client is None and c.request_count == 0\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.strip() == "ok", out.stderr
