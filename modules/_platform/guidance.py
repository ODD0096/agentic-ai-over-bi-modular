"""A module's guidance for shared AI steps (canvas writing, report synthesis, tile analysis): the prompt files in
modules/<id>/prompts/ of the modules an organisation uses. Never chosen by an organisation's name."""

from __future__ import annotations

from typing import Any

from . import registry


def for_tenant(tenant: Any, name: str) -> str:
    """The text of prompts/<name>.md from the first module of the organisation that has one, else ""."""
    for mid in getattr(tenant, "modules", None) or ():
        m = registry.get(mid)
        if m is not None:
            p = m.path / "prompts" / f"{name}.md"
            if p.exists():
                try:  # the organisation's own version (Admin → Prompts) wins over the shipped prompt
                    from auto_ontology.server.packs import library  # noqa: PLC0415

                    return library.prompt_text(getattr(tenant, "tenant_id", None), f"{mid}/{name}", p.read_text().strip())
                except ImportError:
                    return p.read_text().strip()
    return ""
