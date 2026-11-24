"""The one effective-prompt resolver (Step 03 §2.1, §4.2, §8.4; S03-A3-01, -07, -18).

``resolve_bundle(tenant_id, agent_id, ...)`` composes a logical agent's instructions on the server, in the order of
§4.2, from the catalog's ``prompt_layers`` (``agents_registry.CATALOG``):

1. the locked platform security policy (``platform/ff_core_governance``) -- never overridable, always present;
2. the agent's role template (e.g. ``work/prepare``, the prompt Work ran on before Step 03: unchanged semantics);
3. the domain policy of the module whose work it is (e.g. ``budgeting_fpa/work_prepare``), when the module has one;
4. the workflow/task rules -- the trusted, per-run context the caller assembles (routes, evidence ids, candidate
   hash). It is hashed separately (``context_hash``), not part of the bundle;
5. the organisation's customisation: its *active, approved* revision of a layer-2/3 key replaces that layer's body
   (activation already refused anything that conflicts with the locked policy, ``policy.check_prompt_text``);
6. the presentation locale (a language line; never changes figures, units or route keys).

The bundle's hash covers every layer's key, revision id and body hash; the run records it with every revision id
(``pin()``) in ``agent_work_run``, ``gate_review_request`` and ``ai_agent_run``. A pinned run is resolved again from
exactly those revision rows (``pinned=...``), so a prompt activated meanwhile does not change it (AR-13).

Failure: for a decision-critical agent the resolver never substitutes another prompt -- a store it cannot read, an
alias pointing at something that is not an approved intact revision, a pinned revision that is missing or whose hash
does not match: :class:`BundleUnavailable` (the run becomes UNAVAILABLE/retryable). A pinned revision revoked for
safety raises :class:`BundleRevoked` so the caller re-pins on the current bundle and records it. For a non-critical
prompt (``prompt_text``) a store error falls back to the shipped text, as before.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from typing import Any

from auto_ontology.server import agents_registry

from . import policy, revisions

logger = logging.getLogger(__name__)

LAYER_NAMES = {
    1: "locked platform policy",
    2: "agent role template",
    3: "domain policy",
    4: "workflow and task rules",
    5: "organisation customisation",
    6: "presentation locale",
}


class BundleUnavailable(RuntimeError):
    """The approved prompt bundle cannot be resolved exactly: the critical run must not call the model."""

    code = "PROMPT_BUNDLE_UNAVAILABLE"


class BundleRevoked(BundleUnavailable):
    """A revision the run was pinned to was revoked for safety: re-pin on the current bundle (never continue)."""

    code = "PROMPT_REVOKED"


@dataclass(frozen=True)
class Layer:
    layer: int
    key: str
    revision_id: str
    origin: str  # shipped | author | legacy_import
    body_sha256: str
    body: str

    def ref(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "key": self.key,
            "revision_id": self.revision_id,
            "origin": self.origin,
            "body_sha256": self.body_sha256,
        }


@dataclass(frozen=True)
class Bundle:
    agent_id: str
    tenant_id: str
    module_id: str | None
    mode: str
    layers: tuple[Layer, ...]
    language: str | None
    bundle_hash: str
    critical: bool

    @property
    def template(self) -> str:
        parts = [x.body.strip() for x in self.layers]
        if self.language and self.language.lower() not in ("en", "english"):
            parts.append(
                f"Write the human-readable text in {self.language}. Never change figures, units, signs, "
                "evidence ids or route keys."
            )
        return "\n\n".join(p for p in parts if p)

    def text(self, **variables: Any) -> str:
        """The system prompt with the trusted server variables filled in (only the §4.5 set)."""
        out = self.template
        for k, v in variables.items():
            if k not in policy.ALLOWED_VARIABLES:
                raise ValueError(f"{k} is not a trusted prompt variable")
            out = out.replace("{" + k + "}", str(v))
        return out

    def revisions(self) -> list[dict[str, Any]]:
        return [x.ref() for x in self.layers]

    def pin(self, origin: str | None = None) -> dict[str, Any]:
        a = agents_registry.logical_for(self.agent_id)
        return {
            "agent_id": self.agent_id,
            "agent_version": a.version if a else None,
            "mode": self.mode,
            "module_id": self.module_id,
            "bundle_hash": self.bundle_hash,
            "revisions": self.revisions(),
            "language": self.language,
            "model_profile": a.model_profile if a else None,
            "tool_policy_version": policy.POLICY_VERSION,
            "critical": self.critical,
            "origin": origin,
        }

    def version_label(self, prefix: str) -> str:
        return f"{prefix}@{self.bundle_hash[:12]}"


def bundle_hash(refs: list[dict[str, Any]], language: str | None) -> str:
    canon = json.dumps(
        {
            "layers": [
                {k: r[k] for k in ("layer", "key", "revision_id", "body_sha256")}
                for r in refs
            ],
            "language": language,
        },
        sort_keys=True,
    )
    return hashlib.sha256(canon.encode()).hexdigest()


def context_hash(context: Any) -> str:
    """The hash of the trusted per-run context (layer 4)."""
    return hashlib.sha256(
        json.dumps(context, sort_keys=True, default=str).encode()
    ).hexdigest()


# Modes: a logical agent can run more than one task on the same accountable profile (the decision preparer's
# alternative route). A mode swaps the role and domain layer keys; the locked layer stays.
MODES: dict[tuple[str, str], tuple[tuple[int, str], ...]] = {
    ("ff.work.decision_preparer", "alternative"): (
        (1, "platform/ff_core_governance"),
        (2, "work/alternative"),
        (3, "{module}/work_alternative"),
    ),
}


def _keys(
    agent: agents_registry.LogicalAgent, module_id: str | None, mode: str
) -> list[tuple[int, str]]:
    layers = MODES.get((agent.id, mode), agent.prompt_layers)
    files = revisions.prompt_files()
    out = []
    for n, k in layers:
        if "{module}" in k:
            if not module_id:
                continue
            k = k.replace("{module}", module_id)
            if k not in files:  # the module adds no domain policy for this task
                continue
        if k not in files:
            raise BundleUnavailable(f"the prompt {k} of {agent.id} is not shipped")
        out.append((n, k))
    return out


def resolve_bundle(
    tenant_id: str,
    agent_id: str,
    *,
    module_id: str | None = None,
    mode: str = "default",
    pinned: dict[str, Any] | None = None,
    language: str | None = None,
) -> Bundle:
    """The exact effective prompt bundle of a logical agent for an organisation (or of a pinned run)."""
    agent = agents_registry.logical_for(agent_id)
    if agent is None:
        raise BundleUnavailable(f"unknown agent {agent_id!r}")
    critical = agent.decision_critical
    if pinned:
        return _from_pin(tenant_id, agent, pinned)
    layers: list[Layer] = []
    try:
        for n, key in _keys(agent, module_id, mode):
            body = revisions.shipped_body(key)
            act = (
                None
                if key in revisions.LOCKED_KEYS
                else revisions.active(tenant_id, key)
            )
            if act is not None:
                layers.append(
                    Layer(
                        5 if n in (2, 3) else n,
                        key,
                        act["id"],
                        act["origin"],
                        act["body_sha256"],
                        act["body"],
                    )
                )
            else:
                snap = revisions.shipped_snapshot(key, body)
                layers.append(
                    Layer(n, key, snap["id"], "shipped", snap["body_sha256"], body)
                )
    except BundleUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 — a critical run never falls back to another prompt
        if critical:
            raise BundleUnavailable(
                f"the approved prompt bundle of {agent.id} could not be read: "
                f"{type(exc).__name__}"
            ) from exc
        logger.warning(
            "prompt bundle of %s unreadable; shipped text used", agent.id, exc_info=True
        )
        layers = [
            Layer(
                n,
                k,
                f"shipped:{k}@{revisions.sha256(revisions.shipped_body(k))[:12]}",
                "shipped",
                revisions.sha256(revisions.shipped_body(k)),
                revisions.shipped_body(k),
            )
            for n, k in _keys(agent, module_id, mode)
        ]
    refs = [x.ref() for x in layers]
    return Bundle(
        agent.id,
        tenant_id,
        module_id,
        mode,
        tuple(layers),
        language,
        bundle_hash(refs, language),
        critical,
    )


def _from_pin(
    tenant_id: str, agent: agents_registry.LogicalAgent, pin: dict[str, Any]
) -> Bundle:
    refs = pin.get("revisions") or []
    if not refs or not pin.get("bundle_hash"):
        raise BundleUnavailable("the run has no pinned prompt bundle")
    try:
        rows = revisions.by_ids([r["revision_id"] for r in refs])
    except Exception as exc:  # noqa: BLE001
        raise BundleUnavailable(
            f"the pinned prompt revisions could not be read: {type(exc).__name__}"
        ) from exc
    layers = []
    for r in refs:
        row = rows.get(r["revision_id"])
        if row is None or row["tenant_id"] not in (tenant_id, revisions.GLOBAL):
            raise BundleUnavailable(
                f"pinned revision {r['revision_id']} of {r['key']} is not available"
            )
        if row["revoked"]:
            raise BundleRevoked(
                f"pinned revision {row['id']} of {row['prompt_key']} was revoked for safety"
            )
        if (
            row["body_sha256"] != r["body_sha256"]
            or revisions.sha256(row["body"]) != row["body_sha256"]
        ):
            raise BundleUnavailable(
                f"pinned revision {row['id']} does not match its hash"
            )
        layers.append(
            Layer(
                int(r["layer"]),
                row["prompt_key"],
                row["id"],
                row["origin"],
                row["body_sha256"],
                row["body"],
            )
        )
    h = bundle_hash([x.ref() for x in layers], pin.get("language"))
    if h != pin["bundle_hash"]:
        raise BundleUnavailable("the pinned prompt bundle does not match its hash")
    return Bundle(
        agent.id,
        tenant_id,
        pin.get("module_id"),
        pin.get("mode") or "default",
        tuple(layers),
        pin.get("language"),
        h,
        agent.decision_critical,
    )


def effective_view(
    tenant_id: str, agent_id: str, module_id: str | None = None
) -> dict[str, Any]:
    """What Admin shows for an agent: its layers, the effective bundle hash, or why it cannot be resolved."""
    try:
        b = resolve_bundle(tenant_id, agent_id, module_id=module_id)
        return {
            "agent_id": agent_id,
            "module_id": module_id,
            "bundle_hash": b.bundle_hash,
            "critical": b.critical,
            "layers": [
                {**x.ref(), "name": LAYER_NAMES.get(x.layer, "")} for x in b.layers
            ],
            "error": None,
        }
    except BundleUnavailable as exc:
        return {
            "agent_id": agent_id,
            "module_id": module_id,
            "bundle_hash": None,
            "layers": [],
            "error": str(exc),
            "code": exc.code,
        }


def prompt_text(tenant_id: str | None, key: str, default: str) -> str | None:
    """A single non-critical pipeline prompt: the organisation's active approved revision, or None (the caller keeps
    its legacy path). A store error is None too: a style prompt may fall back (§4.2)."""
    if not tenant_id or key in revisions.LOCKED_KEYS:
        return None
    try:
        r = revisions.active(tenant_id, key)
    except Exception:  # noqa: BLE001
        logger.info(
            "prompt revision of %s unreadable; legacy path used", key, exc_info=True
        )
        return None
    return r["body"] if r else None
