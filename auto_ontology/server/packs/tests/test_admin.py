"""Who sees which dashboard: published pushes, module defaults, administrators and people without a function.
The database reads are replaced; no database needed."""

from types import SimpleNamespace

from auto_ontology.server.packs import admin

T = SimpleNamespace(tenant_id="t1")


def _setup(monkeypatch, is_admin=False, mine=(), assigned=None):
    monkeypatch.setattr(admin.tenancy, "is_org_admin", lambda uid, tenant_id: is_admin)
    monkeypatch.setattr(admin, "person_functions", lambda t, uid: list(mine))
    monkeypatch.setattr(admin, "assignments", lambda t: assigned or {})
    # the person was granted every module (Admin → Modules → Access, deny-default since B-04): these tests are about
    # which of a module's dashboards reach a function, not about the module grant
    monkeypatch.setattr(admin, "module_settings", lambda t: {})
    monkeypatch.setattr(admin, "module_access", lambda t, m: (["u"], []))
    monkeypatch.setattr(admin, "_is_cfo", lambda t, uid: False)


def test_module_default_until_published(monkeypatch) -> None:
    _setup(monkeypatch, mine=["risk"])
    assert admin.sees(T, "u", "credit-risk", "credit_risk")       # credit risk serves risk
    assert not admin.sees(T, "u", "hse", "hse")                   # hse does not
    _setup(monkeypatch, mine=["risk"], assigned={"hse": {"version": 1, "published_functions": ["risk"]}})
    assert admin.sees(T, "u", "hse", "hse")                       # pushed to risk


def test_draft_is_not_visible(monkeypatch) -> None:
    _setup(monkeypatch, mine=["hse"], assigned={"credit-risk": {"version": 0, "published_functions": None,
                                                                "draft_functions": ["hse"]}})
    assert not admin.sees(T, "u", "credit-risk", "credit_risk")


def test_admins_and_people_without_a_function_see_all(monkeypatch) -> None:
    _setup(monkeypatch, is_admin=True, mine=["hse"])
    assert admin.sees(T, "u", "credit-risk", "credit_risk")
    _setup(monkeypatch, mine=[])
    assert admin.sees(T, "u", "credit-risk", "credit_risk")


def test_shared_dashboards_reach_everyone_until_pushed(monkeypatch) -> None:
    _setup(monkeypatch, mine=["finance"])
    assert admin.sees(T, "u", "mine:7", None, custom=True)
    _setup(monkeypatch, mine=["finance"], assigned={"mine:7": {"version": 2, "published_functions": ["hse"]}})
    assert not admin.sees(T, "u", "mine:7", None, custom=True)
