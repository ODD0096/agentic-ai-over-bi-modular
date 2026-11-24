"""An organisation's colours (Admin → Brand): a fixed palette ("linear", the default, or "classic", the original
violet and lime of Frontier Finance) or its own design system made from screenshots.

From screenshots: the dominant colours are measured in code (no model looks at pixels); the model only assigns
roles to those measured colours by index (prompts/brand_roles.md); the shades the app needs (deep, hi, pale, text on
dark and light) are derived in code. The result is a proposal shown as a preview; an administrator applies it with a
reason."""

from __future__ import annotations

import colorsys
import io
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from . import admin, library

router = APIRouter()
PROMPT = Path(__file__).parent / "prompts" / "brand_roles.md"
PALETTES = {
    "linear": {"name": "Linear", "tokens": {"accent": "#5e6ad2", "accent_deep": "#4c55b8", "accent_hi": "#6e79d6",
                                             "accent_pale": "#c4c9f2", "lime": "#4cb782", "accent_text_dark": "#8b95f5",
                                             "accent_text_light": "#4f5ac0"}},
    "classic": {"name": "Frontier classic", "tokens": {"accent": "#5a00db", "accent_deep": "#4300a6", "accent_hi": "#6d14f2",
                                                       "accent_pale": "#d9cbfb", "lime": "#b6f23a", "accent_text_dark": "#a98bff",
                                                       "accent_text_light": "#5a00db"}},
}
MAX_FILES, MAX_BYTES = 6, 8_000_000


# ----------------------------------------------------------------------------------------------- colours


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _shade(h: str, lightness: float | None = None, delta: float = 0.0, sat: float | None = None) -> str:
    r, g, b = (c / 255 for c in _rgb(h))
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    ll = lightness if lightness is not None else max(0.0, min(1.0, ll + delta))
    ss = sat if sat is not None else ss
    return _hex(tuple(c * 255 for c in colorsys.hls_to_rgb(hh, ll, ss)))


def tokens_from(accent: str, positive: str) -> dict[str, str]:
    """The shades the app needs, derived from two brand colours."""
    return {"accent": accent, "accent_deep": _shade(accent, delta=-0.09), "accent_hi": _shade(accent, delta=0.06),
            "accent_pale": _shade(accent, lightness=0.85), "lime": positive,
            "accent_text_dark": _shade(accent, lightness=0.72), "accent_text_light": _shade(accent, lightness=0.4)}


def measure(images: list[bytes]) -> list[dict[str, Any]]:
    """The dominant colours of the screenshots: each with its share of the pixels and its lightness and saturation."""
    from PIL import Image

    counts: dict[str, int] = {}
    total = 0
    for raw in images:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img.thumbnail((200, 200))
        q = img.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette() or []
        for count, idx in q.getcolors() or []:
            rgb = tuple(pal[idx * 3: idx * 3 + 3])
            h = _hex(rgb)  # type: ignore[arg-type]
            counts[h] = counts.get(h, 0) + count
            total += count
    # brand colours are often small (a logo, a button): the saturated pixels are measured on their own as well
    vivid: dict[str, int] = {}
    for raw in images:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img.thumbnail((240, 240))
        hsv = img.convert("HSV")
        mask = Image.eval(hsv.getchannel("S"), lambda v: 255 if v > 90 else 0)
        mask = Image.composite(mask, Image.new("L", img.size, 0), Image.eval(hsv.getchannel("V"), lambda v: 255 if v > 60 else 0))
        if not mask.getbbox():
            continue
        only = Image.new("RGB", img.size, (0, 0, 0))
        only.paste(img, mask=mask)
        q = only.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette() or []
        for count, idx in q.getcolors() or []:
            rgb = tuple(pal[idx * 3: idx * 3 + 3])
            if max(rgb) < 30:  # the black backdrop of the masked-out pixels
                continue
            h = _hex(rgb)  # type: ignore[arg-type]
            vivid[h] = vivid.get(h, 0) + count
    for h, n in sorted(vivid.items(), key=lambda kv: -kv[1])[:5]:
        if h not in counts:
            counts[h] = n
            total += 0  # shares stay those of the whole picture: a small brand colour keeps its small share
    out = []
    for h, n in sorted(counts.items(), key=lambda kv: -kv[1])[:20]:
        r, g, b = (c / 255 for c in _rgb(h))
        _, light, sat = colorsys.rgb_to_hls(r, g, b)
        out.append({"hex": h, "share": round(n / max(total, 1), 4), "lightness": round(light, 2), "saturation": round(sat, 2)})
    return out


class Roles(BaseModel):
    accent: int = Field(description="Index of the main brand action colour")
    positive: int = Field(description="Index of the second brand colour for good news, or the accent's index")
    name: str = Field(description="The design system's name, at most 4 words")
    why: str = Field(description="One sentence naming the chosen colours by their hex")


def propose(tenant: tenancy.Tenant, images: list[bytes]) -> dict[str, Any]:
    if not images:
        raise HTTPException(422, "Add at least one screenshot.")
    colours = measure(images)
    if not colours:
        raise HTTPException(422, "No colours could be read from these images.")
    from langchain_core.messages import HumanMessage, SystemMessage  # noqa: PLC0415

    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    listing = "\n".join(f"{i}: {c['hex']} · {c['share'] * 100:.1f}% of pixels · lightness {c['lightness']} · saturation {c['saturation']}"
                        for i, c in enumerate(colours))
    roles = invoke_with_structured_output(get_llm_client(max_tokens=600), [
        SystemMessage(content=library.prompt_text(tenant.tenant_id, "platform/brand_roles", PROMPT.read_text())),
        HumanMessage(content=f"Organisation: {tenant.display_name}\nMeasured colours:\n{listing}"),
    ], Roles)
    # the model may only point at measured colours; otherwise the most saturated mid-light colour is the accent
    candidates = [i for i, c in enumerate(colours) if 0.2 <= c["lightness"] <= 0.75 and c["saturation"] >= 0.25]
    fallback = max(candidates or range(len(colours)), key=lambda i: colours[i]["saturation"])
    a = roles.accent if roles and 0 <= roles.accent < len(colours) else fallback
    p = roles.positive if roles and 0 <= roles.positive < len(colours) else a
    accent, positive = colours[a]["hex"], colours[p]["hex"]
    return {"name": (roles.name if roles else f"{tenant.display_name} brand")[:40], "why": roles.why if roles else
            "The most saturated colour of the screenshots is the accent.", "colours": colours,
            "tokens": tokens_from(accent, positive)}


# ----------------------------------------------------------------------------------------------- API


def view(tenant: tenancy.Tenant) -> dict[str, Any]:
    b = tenant.brand or {}
    return {"current": b.get("palette") or "linear", "custom": b.get("tokens") if b.get("palette") == "custom" else None,
            "custom_name": b.get("name"), "palettes": PALETTES}


@router.get("/packs/admin/brand")
async def brand_view(request: Request) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(admin._admin, request)
    return view(tenant)


@router.post("/packs/admin/brand/extract")
async def brand_extract(request: Request, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    """Administrators: screenshots of the organisation's own material → a proposed design system (not applied)."""
    tenant, _ = await run_in_threadpool(admin._admin, request)
    images = []
    for f in files[:MAX_FILES]:
        raw = await f.read()
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "A screenshot may be at most 8 MB.")
        images.append(raw)
    return await run_in_threadpool(propose, tenant, images)


class BrandIn(BaseModel):
    palette: str
    name: str | None = None
    tokens: dict[str, str] | None = None
    reason: str = ""


@router.put("/packs/admin/brand")
async def brand_apply(body: BrandIn, request: Request) -> dict[str, Any]:
    """Administrators: apply a palette (linear, classic) or the organisation's own (custom), with a reason."""
    tenant, uid = await run_in_threadpool(admin._admin, request)
    reason = admin._reason(body.reason)
    if body.palette not in (*PALETTES, "custom"):
        raise HTTPException(422, "Unknown palette.")
    brand: dict[str, Any] = {"palette": body.palette}
    if body.palette == "custom":
        t = body.tokens or {}
        import re  # noqa: PLC0415

        if not all(re.fullmatch(r"#[0-9a-fA-F]{6}", t.get(k, "")) for k in ("accent", "lime")):
            raise HTTPException(422, "A custom palette needs an accent and a positive colour.")
        brand.update({"name": (body.name or "Own brand")[:40], "tokens": tokens_from(t["accent"], t["lime"])})

    def save() -> None:
        tenancy.set_setup(tenant.tenant_id, uid, None, None, brand)
        admin._ensure()
        with admin._conn() as c:
            admin._audit(c, tenant.tenant_id, uid, "brand_changed", body.palette, brand, reason)

    await run_in_threadpool(save)
    return view(tenancy._load(tenant.tenant_id) or tenant)
