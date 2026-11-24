"""Admin → Agents shows the Chief of Staff and its team with rights, model, use and feedback (product owner, 19 Nov 2026)."""

from __future__ import annotations

from auto_ontology.harness.sidekick import settings, team


def test_every_agent_shows_its_rights_model_use_and_feedback(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(team, "_stats", lambda t: {"cos.planning_forecasting": {"runs": 3, "tokens": 9000, "cost": 0.12}})
    monkeypatch.setattr(team, "_feedback", lambda t: {"planning_forecasting": {"up": 2, "down": 1, "comments": ["ok"]}})
    monkeypatch.setattr(team, "_skills", lambda: {"budgeting_fpa": ["Budgeting fpa · budgeting"]})
    cfg = {s.key: s.default for s in settings.CATALOGUE} | {"team.budget_control": False}
    rows = {r["id"]: r for r in team.admin_view("t", cfg)}
    assert set(rows) == {"chief_of_staff", *(m.id for m in team.TEAM)}
    pf = rows["planning_forecasting"]
    assert pf["module_title"] == "Budgeting & FP&A" and pf["figure"] and pf["instructions"]
    assert all(t["action"] == "read" for t in pf["tools"]) and pf["data_rights"]
    assert (pf["runs_30d"], pf["tokens_30d"], pf["cost_30d_usd"]) == (3, 9000, 0.12)
    assert pf["feedback"]["up"] == 2 and pf["skills"] == ["Budgeting fpa · budgeting"]
    assert rows["budget_control"]["enabled"] is False
    assert any(t["action"] == "propose" for t in rows["chief_of_staff"]["tools"])  # only the lead proposes
    text = rows["chief_of_staff"]["instructions"]
    assert not any(p in text for p in ("{org}", "{lang}", "{agents}", "{{"))  # no raw placeholders
    assert "at most 2" in rows["chief_of_staff"]["instructions"]


# --- edit rights (owner, 19 Nov 2026: "more edit rights"): skills, tools (narrowed only) and the organisation's
# instructions per team agent, validated and applied where the agent runs


def _skills_lib(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(team, "_skills", lambda: {"budgeting_fpa": ["Budgeting fpa · budgeting"]})
    monkeypatch.setattr(
        team,
        "skill_texts",
        lambda: {f"Skill {i}": f"Rule {i}." for i in range(7)} | {"Budgeting fpa · budgeting": "Plan by driver."},
    )


def test_an_agent_is_run_as_the_organisation_set_it(monkeypatch) -> None:  # noqa: ANN001
    _skills_lib(monkeypatch)
    m = team.BY_ID["planning_forecasting"]
    keep = m.tools[:2]
    cfg = {
        "team.planning_forecasting.tools": [*keep, "draft_task"],  # an unknown tool never sneaks in
        "team.planning_forecasting.skills": ["Skill 1", "Skill 2"],
        "team.planning_forecasting.instructions": "Quote figures in USD m.",
    }
    e = team.effective(m, cfg)
    assert e.tools == keep and e.skills == ("Skill 1", "Skill 2")
    assert e.instructions.startswith(m.instructions) and e.instructions.endswith("Quote figures in USD m.")
    # nothing set: its own tools, its module's skills, its own brief
    d = team.effective(m, {})
    assert d.tools == m.tools and d.skills == ("Budgeting fpa · budgeting",) and d.instructions == m.instructions
    # the team the Chief of Staff may call is the effective one
    assert {x.id: x for x in team.enabled(cfg)}["planning_forecasting"].tools == keep


def test_edits_are_validated_tools_only_narrowed_at_most_five_skills(monkeypatch) -> None:  # noqa: ANN001
    _skills_lib(monkeypatch)
    m = team.BY_ID["planning_forecasting"]
    assert settings.validate("team.planning_forecasting.tools", list(m.tools[:1])) == list(m.tools[:1])
    other = next(t for t in team.TOOL_RIGHTS if t not in m.tools)
    for bad_tools in ([other], ["draft_task"]):
        try:
            settings.validate("team.planning_forecasting.tools", bad_tools)
            raise AssertionError("a tool outside the agent's own was accepted")
        except settings.SettingError as exc:
            assert "only narrowed" in str(exc)
    assert settings.validate("team.planning_forecasting.skills", ["Skill 1", "Skill 1", "Skill 2"]) == ["Skill 1", "Skill 2"]
    for bad_skills in ([f"Skill {i}" for i in range(6)], ["No such skill"]):
        try:
            settings.validate("team.planning_forecasting.skills", bad_skills)
            raise AssertionError("too many or unknown skills were accepted")
        except settings.SettingError:
            pass
    assert settings.validate("team.planning_forecasting.instructions", "  Be brief.  ") == "Be brief."
    try:
        settings.validate("team.planning_forecasting.instructions", "x" * (settings.MAX_INSTRUCTIONS + 1))
        raise AssertionError("an overlong instruction was accepted")
    except settings.SettingError:
        pass


def test_admin_view_shows_what_may_be_edited_and_what_was(monkeypatch) -> None:  # noqa: ANN001
    _skills_lib(monkeypatch)
    monkeypatch.setattr(team, "_stats", lambda t: {})
    monkeypatch.setattr(team, "_feedback", lambda t: {})
    m = team.BY_ID["planning_forecasting"]
    cfg = {s.key: s.default for s in settings.CATALOGUE} | {
        "team.planning_forecasting.skills": ["Skill 3"],
        "team.planning_forecasting.tools": list(m.tools[:1]),
    }
    pf = {r["id"]: r for r in team.admin_view("t", cfg)}["planning_forecasting"]
    assert pf["skills"] == ["Skill 3"] and [t["name"] for t in pf["tools"]] == list(m.tools[:1])
    ed = pf["editable"]
    assert ed["skills"] == ["Skill 3"] and ed["default_skills"] == ["Budgeting fpa · budgeting"]
    assert ed["own_tools"] == list(m.tools) and ed["tools"] == list(m.tools[:1]) and ed["instructions"] == ""


# --- plugins (owner, 19 Nov 2026: "Outlook, SharePoint, other systems, maybe Bloomberg — think big")


def test_plugins_are_connected_only_where_the_platform_reaches_them(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.harness.sidekick import plugins

    monkeypatch.setattr(plugins, "_connected", lambda p, t, s: p.built and (p.id != "web" or s.get("web.enabled", True)))
    rows = {p["id"]: p for p in plugins.view("t", {"web.enabled": False, "plugins.requested": ["bloomberg"]})}
    assert {"outlook", "sharepoint", "bloomberg", "sap"} <= set(rows)
    assert rows["warehouse"]["status"] == "connected" and rows["web"]["status"] == "available"
    assert rows["bloomberg"]["status"] == "requested" and rows["outlook"]["status"] == "not_connected"
    # nothing outside the platform is ever shown as connected, and an agent may only draft, never send
    assert all(p["built"] or p["status"] != "connected" for p in rows.values())
    assert all(p["needs"] for p in rows.values())
    team_ids = {m.id for m in team.TEAM} | {"chief_of_staff"}
    assert all(set(p["agents"]) <= team_ids for p in rows.values())


def test_a_plugin_request_names_a_plugin_of_the_catalogue() -> None:
    assert settings.validate("plugins.requested", ["outlook", "outlook", "bloomberg"]) == ["outlook", "bloomberg"]
    try:
        settings.validate("plugins.requested", ["no_such_system"])
        raise AssertionError("an unknown plugin was accepted")
    except settings.SettingError:
        pass


# --- how an agent runs (owner, 19 Nov 2026: "cost limits, the LLM model, where hosted (Azure etc), plugins")


def test_an_agent_runs_on_the_model_its_organisation_chose() -> None:
    from auto_ontology.harness.sidekick import runtime

    cfg = {s.key: s.default for s in settings.CATALOGUE}
    assert runtime.model_name("noura", cfg) is None and runtime.model_name("planning_forecasting", cfg) is None
    assert runtime.recorded_model("planning_forecasting", cfg) == "sonnet-cli"  # nothing chosen: the gateway's default
    cfg |= {"agent.planning_forecasting.model": "opus", "agent.chief_of_staff.effort": "high"}
    assert runtime.model_name("planning_forecasting", cfg) == "openai/pick~claude~opus~medium"  # the organisation's effort
    assert runtime.model_name("chief_of_staff", cfg) == "openai/pick~claude~sonnet~high"
    assert "Claude Opus 5.5" in runtime.model_label("planning_forecasting", cfg)


def test_hosting_is_chosen_only_where_the_platform_runs_models(monkeypatch) -> None:  # noqa: ANN001
    import pytest

    from auto_ontology.harness.sidekick import runtime

    monkeypatch.setenv("REASONING_ENDPOINT", "http://gateway/v1")
    assert settings.validate("agent.data_config.hosting", "platform_gateway") == "platform_gateway"
    for host in ("azure_foundry", "aws_bedrock", "google_vertex", "anthropic_api", "self_hosted"):
        with pytest.raises(settings.SettingError, match="not configured"):
            settings.validate("agent.data_config.hosting", host)
    assert settings.validate("hosting.requested", ["azure_foundry", "azure_foundry"]) == ["azure_foundry"]
    with pytest.raises(settings.SettingError):
        settings.validate("hosting.requested", ["somewhere"])
    hosts = {h["id"]: h for h in runtime.options({"hosting.requested": ["aws_bedrock"]})["hosts"]}
    assert hosts["platform_gateway"]["status"] == "connected"
    assert hosts["aws_bedrock"]["status"] == "requested" and hosts["azure_foundry"]["status"] == "not_connected"


def test_a_plugin_switched_off_takes_its_tools_away() -> None:
    import pytest

    cfg = {s.key: s.default for s in settings.CATALOGUE} | {"agent.management_reporting.plugins_off": ["web"]}
    nour = team.effective(team.BY_ID["management_reporting"], cfg)
    assert "search_web" in team.BY_ID["management_reporting"].tools and "search_web" not in nour.tools
    with pytest.raises(settings.SettingError):
        settings.validate("agent.management_reporting.plugins_off", ["bloomberg"])  # not connected: nothing to switch off


def test_an_agent_at_its_daily_cost_limit_is_not_called(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.harness.sidekick import runtime

    cfg = {s.key: s.default for s in settings.CATALOGUE}
    monkeypatch.setattr(runtime, "spent_today_usd", lambda t, a: 3.5)
    assert runtime.over_limit("t", "budget_control", cfg) is None  # no limit of its own
    assert runtime.over_limit("t", "budget_control", cfg | {"agent.budget_control.daily_cost_usd": 5}) is None
    why = runtime.over_limit("t", "budget_control", cfg | {"agent.budget_control.daily_cost_usd": 3})
    assert why and "$3" in why and "00:00 UTC" in why


# --- the Chief of Staff calls the agents of the modules switched on (owner, 19 Nov 2026)


def test_module_agents_join_the_team_with_tools_that_do_their_work() -> None:
    members = {m.id: m for m in team.module_members(("budgeting_fpa",))}
    scen = members["budgeting_fpa.scenario_agent"]
    # the FP&A cockpit's scenario agent is Budgeting & FP&A's since the merge (20 Nov 2026)
    assert scen.tools == ("what_if", "read_forecast") and scen.module_title == "Budgeting & FP&A"
    # it is Youssef's, the Scenario Planning agent (owner, 20 Nov 2026: one agent per feature, one person)
    assert scen.figure == "youssef" and scen.model == "sonnet-cli"
    assert members["budgeting_fpa.work_preparer"].figure == "omar"
    # a writing tool of the module flow (a decision package) stays with the Chief of Staff, who drafts
    assert "decision_package" not in members["budgeting_fpa.work_preparer"].tools
    # an agent with nothing the harness can give it is not called; a module that is off brings no agent
    assert "budgeting_fpa.workflow_review" not in members
    assert team.module_members(()) == [] and not any(m.module == "credit_risk" for m in members.values())
    text = team.roster(list(members.values()))
    assert "budgeting_fpa.scenario_agent" in text and "call_agents" in text and team.roster([]) == ""


def test_the_lead_calls_a_module_agent_like_a_specialist(monkeypatch) -> None:  # noqa: ANN001
    import json
    from types import SimpleNamespace

    from auto_ontology.harness.sidekick import crew

    scen = next(m for m in team.module_members(("budgeting_fpa",)) if m.id == "budgeting_fpa.scenario_agent")
    called: list[str] = []

    def fake_run(lead, member, task, subtasks, model, emit, hints="", done=None, stop=None):  # noqa: ANN001, ANN202
        called.append(member.id)
        return {"agent": member.name, "task": task, "answer": "ok", "failed": False, "subtasks_done": []}

    monkeypatch.setattr(crew, "_run_member", fake_run)
    cfg = {s.key: s.default for s in settings.CATALOGUE} | {"sidekick.max_subagents": 2}
    lead = SimpleNamespace(settings=cfg, module_members={scen.id: scen}, turn=SimpleNamespace(tenant_id="t"))
    out = crew.run(lead, [{"agent": scen.id, "why": "method", "task": "Oil price slump effect", "subtasks": ["a", "b"]},
                          {"agent": "credit_risk.tile_analyst", "task": "x", "subtasks": []}], lambda a: None,
                   lambda e: None)
    assert called == [scen.id]
    assert json.loads(out.split(" Not available")[0])["agents"][0]["agent"] == scen.name
    assert "credit_risk.tile_analyst" in out  # a module the organisation does not have: refused, and said
    rows = {r["id"]: r for r in team.admin_view("t", cfg, ("budgeting_fpa",))}
    # Budgeting & FP&A's module agents that work with the Chief of Staff: the work preparer and the scenario agent
    assert scen.id in [m["id"] for m in rows["chief_of_staff"]["module_agents"]]
    off = {r["id"]: r for r in team.admin_view("t", cfg | {"sidekick.module_agents": False}, ("budgeting_fpa",))}
    assert off["chief_of_staff"]["module_agents"] == []
