"""SEC EDGAR adapter: the ticker map and XBRL ``companyfacts``, within SEC fair access.

ADR-FPA-012 / spec K6. Every request carries an identifying User-Agent
(``SEC_EDGAR_USER_AGENT``, default :data:`DEFAULT_USER_AGENT`, never a personal
address), goes through one process-wide rate limiter (at most
:data:`MAX_REQUESTS_PER_SECOND`, below SEC's 10/s), is retried with backoff on
429/5xx and transport errors (at most :data:`MAX_RETRIES` retries) and is cached on
disk keyed by URL with the response sha256 and ``fetched_at``.

Nothing here touches the network on import: a client is created explicitly and
fetches only when a method is called (the fixture builder does; a page load never
does). Facts are parsed exactly as reported: the original value is kept and never
overwritten.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping

import httpx

DEFAULT_USER_AGENT = (
    "FrontierFinance-PeerBenchmark/0.1 "
    "(local demo; peer-benchmarking@frontier-finance.example)"
)
USER_AGENT_ENV = "SEC_EDGAR_USER_AGENT"

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
COMPANYFACTS_URL_TEMPLATE = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

#: SEC allows 10 requests/second per user across machines; we stay at half.
MAX_REQUESTS_PER_SECOND = 5
MAX_RETRIES = 3
RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
BACKOFF_SECONDS = 1.0
MAX_BACKOFF_SECONDS = 60.0

# Personal mailbox providers: an address at one of these is refused in the
# User-Agent, so a personal address is never sent to SEC from this module.
PERSONAL_MAIL_DOMAINS = frozenset(
    {
        "gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "hotmail.com",
        "outlook.com", "live.com", "msn.com", "icloud.com", "me.com", "mac.com",
        "aol.com", "protonmail.com", "proton.me", "gmx.com", "gmx.net",
        "mail.com", "yandex.com", "zoho.com",
    }
)
_PERSONAL_PREFIXES = ("gmail.", "yahoo.", "hotmail.", "outlook.", "live.", "gmx.")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")


class SecError(RuntimeError):
    """Base error of the SEC adapter."""


class SecHttpError(SecError):
    def __init__(self, url: str, status_code: int, attempts: int) -> None:
        super().__init__(f"SEC returned HTTP {status_code} for {url} after {attempts} attempt(s)")
        self.url = url
        self.status_code = status_code
        self.attempts = attempts


class SecFetchError(SecError):
    """Transport failure (timeout, connection) that outlived the retries."""


# --------------------------------------------------------------------------- UA


def is_personal_address(user_agent: str) -> bool:
    """True when the string contains an e-mail address at a personal mailbox provider."""
    for match in _EMAIL_RE.finditer(user_agent):
        domain = match.group(1).lower()
        if domain in PERSONAL_MAIL_DOMAINS or domain.startswith(_PERSONAL_PREFIXES):
            return True
    return False


def validate_user_agent(user_agent: str) -> str:
    ua = (user_agent or "").strip()
    if not ua:
        raise ValueError("SEC requires an identifying User-Agent; it may not be empty")
    if is_personal_address(ua):
        raise ValueError(
            "the SEC User-Agent contains a personal e-mail address; "
            "use an organisational contact (set SEC_EDGAR_USER_AGENT)"
        )
    return ua


def resolve_user_agent(env: Mapping[str, str] | None = None) -> str:
    """The configured User-Agent: ``SEC_EDGAR_USER_AGENT`` if set, else the default."""
    source = os.environ if env is None else env
    return validate_user_agent(source.get(USER_AGENT_ENV) or DEFAULT_USER_AGENT)


# ------------------------------------------------------------------ rate limit


class RateLimiter:
    """At most ``max_calls`` acquisitions in any window of ``period`` seconds.

    Thread-safe; the clock and sleep are injectable so the limit can be tested
    with a fake clock.
    """

    _EPSILON = 1e-9

    def __init__(
        self,
        max_calls: int = MAX_REQUESTS_PER_SECOND,
        period: float = 1.0,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_calls < 1:
            raise ValueError("max_calls must be at least 1")
        if period <= 0:
            raise ValueError("period must be positive")
        self.max_calls = max_calls
        self.period = period
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> float:
        """Block until a call is allowed; return the time it was granted."""
        with self._lock:
            while True:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.period - self._EPSILON:
                    self._calls.popleft()
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return now
                self._sleep(max(self.period - (now - self._calls[0]), self._EPSILON))


#: One limiter for the whole process: every SecClient shares it by default.
PROCESS_RATE_LIMITER = RateLimiter(MAX_REQUESTS_PER_SECOND, 1.0)


# ---------------------------------------------------------------------- client


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def cik10(cik: int | str) -> str:
    """Zero-padded 10-digit CIK as SEC uses it in URLs."""
    digits = str(cik).strip()
    if digits.upper().startswith("CIK"):
        digits = digits[3:]
    if not digits.isdigit():
        raise ValueError(f"not a CIK: {cik!r}")
    return digits.zfill(10)


def company_facts_url(cik: int | str) -> str:
    return COMPANYFACTS_URL_TEMPLATE.format(cik=cik10(cik))


@dataclass(frozen=True)
class SecResponse:
    url: str
    body: bytes
    sha256: str
    fetched_at: str
    from_cache: bool

    def json(self) -> Any:
        return json.loads(self.body)


class SecClient:
    """Fetches SEC JSON with the fair-access rules above and an optional disk cache."""

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        *,
        user_agent: str | None = None,
        limiter: RateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: httpx.Timeout | float = DEFAULT_TIMEOUT,
        max_retries: int = MAX_RETRIES,
        backoff_seconds: float = BACKOFF_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], str] = _utc_now,
    ) -> None:
        if max_retries < 0 or max_retries > MAX_RETRIES:
            raise ValueError(f"max_retries must be between 0 and {MAX_RETRIES}")
        self.user_agent = validate_user_agent(user_agent) if user_agent else resolve_user_agent()
        self.user_agent_is_default = self.user_agent == DEFAULT_USER_AGENT
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.limiter = limiter or PROCESS_RATE_LIMITER
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.request_count = 0  # network attempts actually sent
        self._transport = transport
        self._timeout = timeout
        self._sleep = sleep
        self._now = now
        self._client: httpx.Client | None = None

    # -- lifecycle -------------------------------------------------------------
    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"},
                timeout=self._timeout,
                transport=self._transport,
                follow_redirects=False,
            )
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> "SecClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- cache -----------------------------------------------------------------
    def _cache_paths(self, url: str) -> tuple[Path, Path] | None:
        if self.cache_dir is None:
            return None
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.body", self.cache_dir / f"{key}.meta.json"

    def _read_cache(self, url: str) -> SecResponse | None:
        paths = self._cache_paths(url)
        if paths is None or not paths[0].exists() or not paths[1].exists():
            return None
        meta = json.loads(paths[1].read_text("utf-8"))
        body = paths[0].read_bytes()
        digest = hashlib.sha256(body).hexdigest()
        if meta.get("url") != url or meta.get("sha256") != digest:
            return None  # damaged or foreign entry: treat as a miss
        return SecResponse(url, body, digest, meta["fetched_at"], True)

    def _write_cache(self, response: SecResponse) -> None:
        paths = self._cache_paths(response.url)
        if paths is None:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)  # type: ignore[union-attr]
        body_path, meta_path = paths
        tmp = body_path.with_suffix(".body.tmp")
        tmp.write_bytes(response.body)
        tmp.replace(body_path)
        meta = {
            "url": response.url,
            "sha256": response.sha256,
            "fetched_at": response.fetched_at,
            "bytes": len(response.body),
        }
        meta_path.write_text(json.dumps(meta, indent=2), "utf-8")

    # -- fetch -----------------------------------------------------------------
    def _retry_delay(self, attempt: int, response: httpx.Response | None) -> float:
        delay = self.backoff_seconds * (2**attempt)
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = float(retry_after)
                except ValueError:
                    try:
                        when = parsedate_to_datetime(retry_after)
                        delay = (when - datetime.now(timezone.utc)).total_seconds()
                    except (TypeError, ValueError):
                        pass
        return min(max(delay, 0.0), MAX_BACKOFF_SECONDS)

    def _fetch(self, url: str) -> bytes:
        attempt = 0
        while True:
            self.limiter.acquire()
            self.request_count += 1
            try:
                response = self._http().get(url)
            except httpx.TransportError as exc:  # includes timeouts
                if attempt >= self.max_retries:
                    raise SecFetchError(f"{url}: {type(exc).__name__} after {attempt + 1} attempt(s)") from exc
                self._sleep(self._retry_delay(attempt, None))
                attempt += 1
                continue
            if response.status_code == 200:
                return response.content
            if response.status_code in RETRY_STATUS_CODES and attempt < self.max_retries:
                self._sleep(self._retry_delay(attempt, response))
                attempt += 1
                continue
            raise SecHttpError(url, response.status_code, attempt + 1)

    def get(self, url: str) -> SecResponse:
        cached = self._read_cache(url)
        if cached is not None:
            return cached
        body = self._fetch(url)
        response = SecResponse(url, body, hashlib.sha256(body).hexdigest(), self._now(), False)
        self._write_cache(response)
        return response

    def company_tickers(self) -> SecResponse:
        return self.get(TICKERS_URL)

    def company_facts(self, cik: int | str) -> SecResponse:
        return self.get(company_facts_url(cik))


# --------------------------------------------------------------------- parsing


@dataclass(frozen=True)
class TickerEntry:
    ticker: str
    cik: int
    title: str

    @property
    def cik10(self) -> str:
        return cik10(self.cik)


def parse_ticker_map(doc: Mapping[str, Any]) -> dict[str, TickerEntry]:
    """``company_tickers.json`` -> {TICKER: entry}. The first row per ticker wins."""
    out: dict[str, TickerEntry] = {}
    for row in doc.values():
        ticker = str(row["ticker"]).upper()
        out.setdefault(ticker, TickerEntry(ticker, int(row["cik_str"]), str(row["title"])))
    return out


@dataclass(frozen=True)
class RawFact:
    """One XBRL fact exactly as ``companyfacts`` reports it (no adjustment)."""

    taxonomy: str
    concept: str
    unit: str
    value: int | float
    start: str | None  # None for an instant
    end: str
    fy: int | None
    fp: str | None
    form: str | None
    filed: str | None
    accn: str | None
    frame: str | None = None

    @property
    def period_type(self) -> str:
        return "instant" if self.start is None else "duration"

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["period_type"] = self.period_type
        return out

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "RawFact":
        return cls(
            taxonomy=row["taxonomy"],
            concept=row["concept"],
            unit=row["unit"],
            value=row["value"],
            start=row.get("start"),
            end=row["end"],
            fy=row.get("fy"),
            fp=row.get("fp"),
            form=row.get("form"),
            filed=row.get("filed"),
            accn=row.get("accn"),
            frame=row.get("frame"),
        )


def iter_company_facts(
    doc: Mapping[str, Any],
    *,
    taxonomies: Iterable[str] | None = None,
    concepts: Iterable[str] | None = None,
    forms: Iterable[str] | None = None,
) -> Iterator[RawFact]:
    """Yield the facts of a ``companyfacts`` document, optionally filtered."""
    tax_filter = set(taxonomies) if taxonomies is not None else None
    concept_filter = set(concepts) if concepts is not None else None
    form_filter = set(forms) if forms is not None else None
    for taxonomy, by_concept in (doc.get("facts") or {}).items():
        if tax_filter is not None and taxonomy not in tax_filter:
            continue
        for concept, body in by_concept.items():
            if concept_filter is not None and concept not in concept_filter:
                continue
            for unit, rows in (body.get("units") or {}).items():
                for row in rows:
                    if form_filter is not None and row.get("form") not in form_filter:
                        continue
                    yield RawFact(
                        taxonomy=taxonomy,
                        concept=concept,
                        unit=unit,
                        value=row["val"],
                        start=row.get("start"),
                        end=row["end"],
                        fy=row.get("fy"),
                        fp=row.get("fp"),
                        form=row.get("form"),
                        filed=row.get("filed"),
                        accn=row.get("accn"),
                        frame=row.get("frame"),
                    )


def parse_company_facts(doc: Mapping[str, Any], **filters: Any) -> list[RawFact]:
    return list(iter_company_facts(doc, **filters))
