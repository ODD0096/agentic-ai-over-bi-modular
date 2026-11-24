"""Admin → Widgets says why a preview cannot be drawn, by the same rule as can_read (owner, 19 Nov 2026)."""

from auto_ontology.server.widgets import access

DEF = {"requires_module": "budgeting_fpa", "permission_policy": {"require": ["fpa:read"], "hr_restricted": False}}


def test_a_missing_module_is_named_by_its_title() -> None:
    why = access.why_not_readable(DEF, "t", "u", have={"fpa:read"}, modules=("credit_risk",))
    assert why is not None and "module, which your organisation does not use" in why
    assert "budgeting fpa" not in why
    assert access.can_read(DEF, "t", "u", have={"fpa:read"}, modules=("credit_risk",)) is False


def test_a_missing_permission_and_hr_detail_are_named() -> None:
    assert access.why_not_readable(DEF, "t", "u", have=set(), modules=("budgeting_fpa",)) == (
        "needs the permission fpa:read, which you do not have"
    )
    hr = {**DEF, "permission_policy": {"require": [], "hr_restricted": True}}
    assert access.HR_PERMISSION in (access.why_not_readable(hr, "t", "u", have=set(), modules=("budgeting_fpa",)) or "")


def test_readable_means_no_reason() -> None:
    assert access.why_not_readable(DEF, "t", "u", have={"fpa:read"}, modules=("budgeting_fpa",)) is None
    assert access.can_read(DEF, "t", "u", have={"fpa:read"}, modules=("budgeting_fpa",)) is True
