"""The Automations page lists the jobs the platform runs on its own; the Morning brief's next run is derived here."""

from datetime import datetime, timezone

from auto_ontology.server.ecl_dashboard.automation import next_morning_brief


def test_next_morning_brief_today_before_the_hour() -> None:
    now = datetime(2026, 11, 20, 4, 30, tzinfo=timezone.utc)
    assert next_morning_brief(now, 6) == datetime(
        2026, 11, 20, 6, 0, tzinfo=timezone.utc
    )


def test_next_morning_brief_tomorrow_once_passed() -> None:
    now = datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc)
    assert next_morning_brief(now, 6) == datetime(
        2026, 11, 21, 6, 0, tzinfo=timezone.utc
    )
