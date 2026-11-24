"""The organisation's own vocabulary: the words that name its data (spec 1.1, closes D1 and H4).

``harness.intent`` decides whether a chat message is a question about the data. A fixed list of measures cannot know
that "oil production", "ECL", "LTIF" or "Zafran Field" are figures of *this* organisation. The vocabulary is built
per organisation, from what it already defines, and cached with its catalogue version:

* the metric registry (spec 1.2): every metric's name, id and synonyms (English, Dutch, French, Arabic), and the
  names of the dimensions it can be split by (field, product, region …);
* the data contracts of the organisation's modules: entity and column names;
* the catalogue of its own databases: business terms and their synonyms, column attributes, table and column names;
* dimension values: the distinct values of the registered metrics' dimensions (field names, products, regions,
  sectors, countries …), read through the binding, read-only and capped.

Generic words (id, name, date, status, …) are left out; a word only counts with a question form, a period, a
comparison or an aggregation word next to it (``intent.classify``). The vocabulary never contains figures.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

logger = logging.getLogger(__name__)

TTL_S = 600.0
MAX_VALUES_PER_DIMENSION = 300
_ARABIC = re.compile(r"[؀-ۿ]")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# words that name no business object on their own: never vocabulary
GENERIC = frozenset(
    """id ids key keys name names date dates time times type types status code codes value values description
    created updated modified number numbers flag flags source sources note notes comment comments label labels text
    year years month months day days week weeks start end from with version current active valid effective level
    unit units data table tables record records row rows column columns item items list detail details info first
    last other main base kind group groups class order hour hours minute utc local amount count total rate share
    percent pct ratio reason reasons method result results test owner user users person people email phone address
    city line lines file files report reports grain category categories link index point points flag system systems
    work reading direction priority cause event events daily monthly weekly yearly numerator denominator service
    services book books state states mean change model models policy definition schema""".split()
)
# ordinary words that begin many names ("North Africa", "United Arab Emirates", "Real estate"): never a name alone
COMMON = frozenset(
    """north south east west central upper lower united real personal trade food project internal individual new old
    great grand little small large high low middle inner outer greater saint royal national general public private
    first second third global local regional international""".split()
)


def normalize(text: str) -> str:
    """Case, accents, Arabic letter forms, tatweel and Arabic-Indic digits folded; punctuation to spaces."""
    t = unicodedata.normalize("NFKD", text or "").translate(_ARABIC_DIGITS)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("ـ", "").replace("ى", "ي").replace("ة", "ه").replace("ٱ", "ا")
    t = re.sub(r"[؟،؛«»\"“”‘’`´()\[\]{}<>:;!?.,/\\|_*#+=~^]", " ", t.casefold())
    return re.sub(r"\s+", " ", t).strip()


_AR_PREFIX = re.compile(r"^(?:و|ف)?(?:ب|ل|ك)?(?:ال|لل)?")


def arabic_core(word: str) -> str:
    """An Arabic word without its attached conjunction, preposition and article (والإيرادات → ايرادات)."""
    core = _AR_PREFIX.sub("", word)
    return core if len(core) >= 2 else word


def _phrase_key(text: str) -> str:
    """How a phrase is compared: normalized words, Arabic words without their prefixes, English plural folded."""
    out = []
    for w in normalize(text).split():
        if _ARABIC.search(w):
            out.append(arabic_core(w))
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            out.append(w[:-1])
        else:
            out.append(w)
    return " ".join(out)


@dataclass(frozen=True)
class Vocabulary:
    """The phrases that name an organisation's data (normalized), and the names it splits figures by."""

    tenant_id: str
    version: str
    phrases: frozenset[str]
    dimensions: frozenset[str] = frozenset()
    sources: dict[str, int] = field(
        default_factory=dict, compare=False
    )  # where the phrases came from (counts)

    def matches(self, text: str, limit: int = 8) -> list[str]:
        """The vocabulary phrases the text names (longest first), at most ``limit``."""
        words = [_phrase_key(w) for w in normalize(text).split()]
        words = [w for w in words if w]
        found: list[str] = []
        for n in (4, 3, 2, 1):
            for i in range(0, len(words) - n + 1):
                p = " ".join(words[i : i + n])
                if p in self.phrases and not any(p in f for f in found):
                    found.append(p)
                    if len(found) >= limit:
                        return found
        return found

    def names_dimension(self, text: str) -> bool:
        """'by field', 'per region', 'حسب المنطقة', 'par produit': a split by one of the organisation's dimensions."""
        t = normalize(text)
        for d in self.dimensions:
            k = _phrase_key(d)
            if re.search(
                rf"(?<![a-z0-9])(?:by|per|naar|par|across|for each|each) (?:the )?{re.escape(k)}s?(?![a-z0-9])",
                t,
            ):
                return True
        return False


def _add(
    out: dict[str, str], text: Any, source: str, *, generic_ok: bool = False
) -> None:
    if not isinstance(text, str):
        return
    key = _phrase_key(text)
    words = key.split()
    if not words or len(words) > 4 or len(key) < 2 or re.fullmatch(r"[\d\s.,-]+", key):
        return
    if (
        len(words) == 1
        and not generic_ok
        and (
            key in GENERIC
            or f"{key}s" in GENERIC  # "status" is folded to "statu" like a plural
            or (len(key) < 4 and not _ARABIC.search(key))
        )
    ):
        return
    out.setdefault(key, source)


def _words_of(identifier: str, *, single: bool = True) -> list[str]:
    """total_outstanding_balance_usd → ['total outstanding balance', 'outstanding', 'balance'] minus generic words: the
    business nouns an identifier carries. ``single``: also its words alone (for curated names such as contract
    entities; a warehouse's column names give phrases only — "weather", "mean" or "policy" alone name nothing)."""
    parts = [
        p
        for p in re.split(r"[_\s]+", identifier.lower())
        if p and p not in {"usd", "aed", "sar", "omr", "eur", "id"}
    ]
    out = [" ".join(parts)] if 1 < len(parts) <= 4 else []
    if single:
        out += [p for p in parts if len(p) >= 4 and p not in GENERIC]
    return out


# --------------------------------------------------------------------------- building


def from_registry(org: Any) -> tuple[dict[str, str], set[str]]:
    """Phrases and dimension names from the organisation's metric registry (every version, drafts included: a
    draft's name is still a word of the organisation's data)."""
    out: dict[str, str] = {}
    dims: set[str] = set()
    for versions in org.versions.values():
        for v in versions:
            m = v.metric
            _add(out, m.name, "metric", generic_ok=True)
            _add(out, m.id.replace("_", " "), "metric", generic_ok=True)
            for s in m.synonyms:
                _add(out, s, "metric", generic_ok=True)
            for d in m.dimensions:
                dims.add(d)
                _add(out, d, "dimension")
    return out, dims


def from_contracts(org: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for mod in org.modules.values():
        for ent, spec in (mod.contract.get("entities") or {}).items():
            for p in _words_of(ent):
                _add(out, p, "contract")
            for col in (spec or {}).get("columns") or {}:
                for p in _words_of(col, single=False):
                    _add(out, p, "contract")
    return out


def from_catalog(databases: Iterable[str]) -> dict[str, str]:
    """Business terms (with synonyms), column attributes, table and column names of the organisation's databases."""
    from sqlalchemy import text  # noqa: PLC0415

    from auto_ontology.dal.session import store  # noqa: PLC0415

    dbs = list(databases)
    out: dict[str, str] = {}
    if not dbs:
        return out
    scope = (
        "FROM catalog_table t JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id "
        "WHERE d.name = ANY(:dbs)"
    )
    rows = store().query_read(
        text(f"SELECT DISTINCT t.name AS name {scope}"), {"dbs": dbs}
    )
    for r in rows:
        for p in _words_of(r["name"], single=False):
            _add(out, p, "table")
    rows = store().query_read(
        text(
            f"SELECT DISTINCT c.name AS name {scope.replace('FROM catalog_table t', 'FROM catalog_column c JOIN catalog_table t ON t.id = c.table_id')}"
        ),
        {"dbs": dbs},
    )
    for r in rows:
        for p in _words_of(r["name"], single=False):
            _add(out, p, "column")
    rows = store().query_read(
        text(
            "SELECT DISTINCT te.name AS name, te.synonyms AS synonyms FROM term te JOIN table__term tt ON tt.term_id = te.id "
            "JOIN catalog_table t ON t.id = tt.table_id JOIN catalog_schema s ON s.id = t.schema_id "
            "JOIN catalog_database d ON d.id = s.database_id WHERE d.name = ANY(:dbs)"
        ),
        {"dbs": dbs},
    )
    for r in rows:
        _add(out, r["name"], "term")
        for syn in r.get("synonyms") or []:
            _add(out, syn, "term")
    rows = store().query_read(
        text(
            "SELECT DISTINCT ca.name AS name FROM column_attribute ca JOIN catalog_table t ON t.id = ca.table_id "
            "JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id "
            "WHERE d.name = ANY(:dbs)"
        ),
        {"dbs": dbs},
    )
    for r in rows:
        _add(out, r["name"], "attribute")
    return out


def from_dimension_values(org: Any) -> dict[str, str]:
    """The distinct text values of the registered metrics' dimensions, through the binding (read-only, capped)."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    out: dict[str, str] = {}
    seen: set[tuple[str, str, str]] = set()
    for versions in org.versions.values():
        m = versions[-1].metric
        if m.derived:
            continue
        for d in m.dimensions.values():
            ent = d.via.entity if d.via else m.entity
            key = (m.module, ent or "", d.column or "")
            if key in seen or not d.column:
                continue
            seen.add(key)
            w = org.binding_with(m.module)
            sql = (f"WITH {w} " if w else "") + (
                f"SELECT DISTINCT {d.column}::text AS v FROM {ent} WHERE {d.column} IS NOT NULL "
                f"LIMIT {MAX_VALUES_PER_DIMENSION}"
            )
            try:
                for r in tenantdb.query(org.tenant.catalog_database, sql):
                    v = str(r.get("v") or "")
                    if 2 <= len(v) <= 60 and not re.fullmatch(r"[\d\s.,:-]+", v):
                        _add(out, v.replace("_", " "), "value")
                        # "Zafran Field" is also asked as "Zafran"
                        first = v.split()[0]
                        if (
                            len(v.split()) > 1
                            and len(first) >= 5
                            and first.lower() not in GENERIC | COMMON
                        ):
                            _add(out, first, "value")
            except Exception:  # noqa: BLE001 — a dimension that cannot be read adds no words
                logger.debug("dimension values unreadable: %s", key, exc_info=True)
    return out


def build(
    tenant: Any, *, catalog: bool = True, values: bool = True, org: Any = None
) -> Vocabulary:
    """The organisation's vocabulary. ``catalog`` / ``values``: include the parts read from the databases (off for a
    vocabulary built from the shipped definitions alone)."""
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    org = org if org is not None else registry.for_tenant(tenant)
    phrases, dims = from_registry(org)
    for k, v in from_contracts(org).items():
        phrases.setdefault(k, v)
    version = "shipped"
    if catalog:
        try:
            for k, v in from_catalog(tenant.databases()).items():
                phrases.setdefault(k, v)
        except Exception:  # noqa: BLE001
            logger.warning("catalogue unreadable for the vocabulary", exc_info=True)
        version = _catalog_version(tenant)
    if values:
        for k, v in from_dimension_values(org).items():
            phrases.setdefault(k, v)
    counts: dict[str, int] = {}
    for src in phrases.values():
        counts[src] = counts.get(src, 0) + 1
    digest = hashlib.sha256("\n".join(sorted(phrases)).encode()).hexdigest()[:12]
    return Vocabulary(
        tenant.tenant_id,
        f"{version}:{digest}",
        frozenset(phrases),
        frozenset(dims),
        counts,
    )


def _catalog_version(tenant: Any) -> str:
    try:
        from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

        return str(tenantdb.catalog_version(tenant.catalog_database))
    except Exception:  # noqa: BLE001
        return "unknown"


# --------------------------------------------------------------------------- cached per organisation

_cache: dict[str, tuple[float, str, Vocabulary]] = {}
_lock = threading.Lock()


def for_tenant(tenant: Any) -> Vocabulary | None:
    """The organisation's vocabulary, cached and rebuilt when its catalogue version changes (or after ten minutes).
    None when it cannot be built: the classifier then uses its generic words only."""
    if tenant is None or not getattr(tenant, "tenant_id", None):
        return None
    key = tenant.tenant_id
    with _lock:
        hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL_S:
        if hit[1] == _catalog_version(tenant):
            return hit[2]
    try:
        vocab = build(tenant)
    except Exception:  # noqa: BLE001
        logger.warning("vocabulary of %s could not be built", key, exc_info=True)
        return hit[2] if hit else None
    with _lock:
        _cache[key] = (time.time(), _catalog_version(tenant), vocab)
    return vocab


def for_user(user_id: str | None) -> Vocabulary | None:
    if not user_id:
        return None
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        return for_tenant(tenancy.for_user(user_id))
    except Exception:  # noqa: BLE001
        logger.warning("no vocabulary for this person", exc_info=True)
        return None


def invalidate(tenant_id: str | None = None) -> None:
    with _lock:
        if tenant_id is None:
            _cache.clear()
        else:
            _cache.pop(tenant_id, None)
