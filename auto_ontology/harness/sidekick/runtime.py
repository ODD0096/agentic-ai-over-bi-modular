"""How each agent of the Chief of Staff's team runs (owner, 19 Nov 2026: "edit much more, like the cost limits, the LLM
model, where it is hosted (Azure etc.), plugins"), set per agent in Admin → Agents (the Agent Studio's edit):

* **model and effort** — one of the models this platform's model gateway serves (Claude Opus, Sonnet or Haiku 5.5),
  sent the way the chat box's model pick is (``openai/pick~claude~<model>~<effort>``); "default" keeps the gateway's own;
* **hosting** — where the model runs. Only a host this platform calls is chosen; every other one (Anthropic API,
  Microsoft Foundry on Azure, Amazon Bedrock, Google Vertex AI, Azure OpenAI, self-hosted) is listed with what
  connecting it needs and can be **requested** (``hosting.requested``), never shown as connected;
* **a daily cost limit** — in US dollars, estimated like the rest of the AI accounting (``ai_budget._cost`` over the
  agent's recorded runs today, UTC); at the limit the agent is not called and the lead is told why;
* **plugins** — the connected plugins it may use; a plugin switched off takes its tools away from that agent.

Every value is an audited setting (``agent.<id>.*`` in ``settings.py``, changed with a reason).
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from typing import Any

LEAD_ID = "chief_of_staff"

MODELS: tuple[tuple[str, str], ...] = (
    ("default", "The gateway's default (Claude Sonnet 5.5)"),
    ("opus", "Claude Opus 5.5"),
    ("sonnet", "Claude Sonnet 5.5"),
    ("haiku", "Claude Haiku 5.5"),
)
EFFORTS: tuple[str, ...] = ("default", "low", "medium", "high")
MAX_DAILY_COST_USD = 10_000

# the tools a connected plugin gives an agent (a plugin switched off for an agent takes these away from it)
PLUGIN_TOOLS: dict[str, tuple[str, ...]] = {
    "warehouse": ("query_data", "look_up_definitions", "read_metrics", "read_variance", "read_forecast", "read_plan",
                  "read_brain"),
    "documents": ("search_documents", "open_passage"),
    "web": ("search_web",),
}


@dataclass(frozen=True)
class Host:
    id: str
    name: str
    vendor: str
    models: str
    residency: str
    needs: tuple[str, ...]
    built: bool = False  # this platform calls it today


HOSTS: tuple[Host, ...] = (
    Host("platform_gateway", "This platform's model gateway", "Anthropic, through the Claude CLI",
         "Claude Opus, Sonnet and Haiku 5.5",
         "Prompts go from the gateway to Anthropic; no region is pinned on this platform",
         ("Nothing more: the gateway is configured (REASONING_ENDPOINT)",), True),
    Host("anthropic_api", "Anthropic API", "Anthropic", "Claude Opus, Sonnet and Haiku",
         "Anthropic's own regions", ("An Anthropic API key held in the platform's secret store",
                                     "A client in the platform for the Messages API")),
    Host("azure_foundry", "Microsoft Foundry (Azure)", "Microsoft", "Claude models in the organisation's Azure",
         "The Azure region the organisation chooses", ("An Azure subscription and a Foundry resource",
                                                       "A deployment of the Claude model in the chosen region",
                                                       "Entra ID or a key held in the platform's secret store")),
    Host("aws_bedrock", "Amazon Bedrock", "Amazon Web Services", "Claude models in the organisation's AWS account",
         "The AWS region the organisation chooses", ("Model access granted in Bedrock for the region",
                                                     "An IAM role the platform assumes")),
    Host("google_vertex", "Google Cloud Vertex AI", "Google Cloud", "Claude models in the organisation's Google Cloud",
         "The Google Cloud region the organisation chooses", ("A Vertex AI project with the Claude models enabled",
                                                              "A service account for the platform")),
    Host("azure_openai", "Azure OpenAI", "Microsoft", "OpenAI GPT models",
         "The Azure region the organisation chooses", ("An Azure OpenAI resource and deployment",
                                                       "The agents' prompts tested on that model first")),
    Host("self_hosted", "Self-hosted (NVIDIA NIM, vLLM)", "The organisation", "Open-weight models on its own GPUs",
         "The organisation's own data centre", ("GPU servers and an OpenAI-compatible endpoint",
                                                "The agents' prompts tested on that model first")),
)
HOSTS_BY_ID = {h.id: h for h in HOSTS}


def agent_ids() -> list[str]:
    from auto_ontology.harness.sidekick.team import TEAM  # noqa: PLC0415

    return [LEAD_ID, *(m.id for m in TEAM)]


def host_connected(h: Host) -> bool:
    return h.built and bool(os.environ.get("REASONING_ENDPOINT") or os.environ.get("DEFAULT_MODELS_ENDPOINT"))


def options(settings: dict[str, Any]) -> dict[str, Any]:
    """What the edit offers: the models, the efforts and every host with its status for this organisation."""
    requested = set(settings.get("hosting.requested") or [])
    hosts = []
    for h in HOSTS:
        on = host_connected(h)
        hosts.append({**asdict(h), "status": "connected" if on else "requested" if h.id in requested else "not_connected"})
    return {"models": [{"id": i, "label": label} for i, label in MODELS], "efforts": list(EFFORTS), "hosts": hosts,
            "max_daily_cost_usd": MAX_DAILY_COST_USD, "lead_effort": settings.get("sidekick.effort", "medium"),
            "plugin_tools": {p: list(ts) for p, ts in PLUGIN_TOOLS.items()}}


def model_name(agent_id: str, settings: dict[str, Any]) -> str | None:
    """The gateway model name the agent runs on; None keeps the gateway's default (nothing chosen)."""
    model = settings.get(f"agent.{agent_id}.model", "default")
    effort = settings.get(f"agent.{agent_id}.effort", "default")
    if model == "default" and effort == "default":
        return None
    m = "sonnet" if model == "default" else model
    e = settings.get("sidekick.effort", "medium") if effort == "default" else effort
    return f"openai/pick~claude~{m}~{e}"


def recorded_model(agent_id: str, settings: dict[str, Any]) -> str:
    """The model as a run records it."""
    name = model_name(agent_id, settings)
    return name.removeprefix("openai/") if name else "sonnet-cli"


def plugins_for(tools: tuple[str, ...] | list[str]) -> list[str]:
    """The connected plugins that give an agent with these tools something (the ones its edit may switch off)."""
    return [p for p, ts in PLUGIN_TOOLS.items() if set(ts) & set(tools)]


def tools_off(agent_id: str, settings: dict[str, Any]) -> set[str]:
    """The tools the agent loses because a plugin is switched off for it."""
    out: set[str] = set()
    for p in settings.get(f"agent.{agent_id}.plugins_off") or []:
        out |= set(PLUGIN_TOOLS.get(p, ()))
    return out


def spent_today_usd(tenant_id: str, agent_id: str) -> float:
    """The agent's estimated cost today (UTC), from its recorded runs (0 when the run store cannot be read)."""
    try:
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415
        from auto_ontology.server.ai_budget import _cost  # noqa: PLC0415

        with reg.STORE._conn() as c:  # noqa: SLF001 — the registry's own connection
            r = c.execute(
                "SELECT coalesce(sum(input_tokens),0) AS tin, coalesce(sum(output_tokens),0) AS tout FROM ai_agent_run "
                "WHERE tenant_id=%s AND agent_id=%s AND started_at >= date_trunc('day', now() AT TIME ZONE 'UTC') "
                "AT TIME ZONE 'UTC'",
                (tenant_id, f"cos.{agent_id}"),
            ).fetchone()
        tin, tout = (r["tin"], r["tout"]) if isinstance(r, dict) else tuple(r)
        return round(_cost(int(tin), int(tout)), 4)
    except Exception:  # noqa: BLE001
        return 0.0


def over_limit(tenant_id: str, agent_id: str, settings: dict[str, Any]) -> str | None:
    """Why the agent may not run now (its daily cost limit is reached), or None."""
    limit = int(settings.get(f"agent.{agent_id}.daily_cost_usd") or 0)
    if limit <= 0:
        return None
    spent = spent_today_usd(tenant_id, agent_id)
    if spent < limit:
        return None
    return (f"its daily cost limit of ${limit} is reached (${spent:.2f} estimated today); it resets at 00:00 UTC "
            "(Admin → Agents)")


def editable(agent_id: str, tools: tuple[str, ...] | list[str], settings: dict[str, Any], tenant_id: str) -> dict[str, Any]:
    """The runtime part of an agent's edit: what the organisation set, and what it spent today."""
    return {
        "model": settings.get(f"agent.{agent_id}.model", "default"),
        "effort": settings.get(f"agent.{agent_id}.effort", "default"),
        "hosting": settings.get(f"agent.{agent_id}.hosting", "platform_gateway"),
        "daily_cost_usd": int(settings.get(f"agent.{agent_id}.daily_cost_usd") or 0),
        "plugins_off": list(settings.get(f"agent.{agent_id}.plugins_off") or []),
        "data_objects": list(settings.get(f"agent.{agent_id}.data_objects") or []),
        "plugins": plugins_for(tools),
        "spent_today_usd": spent_today_usd(tenant_id, agent_id),
    }


def model_label(agent_id: str, settings: dict[str, Any]) -> str:
    """The model as Admin shows it."""
    model = settings.get(f"agent.{agent_id}.model", "default")
    effort = settings.get(f"agent.{agent_id}.effort", "default")
    label = dict(MODELS).get("sonnet" if model == "default" else model, "Claude Sonnet 5.5")
    e = settings.get("sidekick.effort", "medium") if effort == "default" else effort
    host = HOSTS_BY_ID.get(settings.get(f"agent.{agent_id}.hosting", "platform_gateway"), HOSTS[0]).name
    return f"{label}, effort {e} · {host}"
