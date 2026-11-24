"""Step forms: the JSON Schema subset the server checks (ADR-WORK-005).

The browser renders a step form with rjsf from the template's schema; the server validates the same schema on
submit, so a changed widget cannot bypass a rule (AC-57). Only the keywords in :data:`KEYWORDS` are supported:
a template whose form uses any other is refused at publication (:func:`check_schema`), so the browser can never accept
something the server cannot check.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

KEYWORDS = frozenset({"type", "properties", "required", "enum", "minimum", "maximum", "minLength", "maxLength",
                      "pattern", "format", "title", "description", "default", "items", "minItems", "maxItems",
                      "enumNames", "examples", "x-order"})
TYPES = frozenset({"object", "string", "number", "integer", "boolean", "array"})
FORMATS = frozenset({"date", "textarea"})


def check_schema(schema: Any, path: str = "form") -> list[str]:
    """Problems with a form schema (empty when the server can check every rule in it)."""
    errs: list[str] = []
    if not isinstance(schema, dict):
        return [f"{path}: a form schema is an object"]
    for k in schema:
        if k not in KEYWORDS:
            errs.append(f"{path}: the keyword '{k}' is not supported by the server's validator")
    t = schema.get("type")
    if t not in TYPES:
        errs.append(f"{path}: type must be one of {', '.join(sorted(TYPES))}")
    if schema.get("format") and schema["format"] not in FORMATS:
        errs.append(f"{path}: format must be one of {', '.join(sorted(FORMATS))}")
    if "pattern" in schema:
        try:
            re.compile(schema["pattern"])
        except (re.error, TypeError):
            errs.append(f"{path}: pattern is not a valid regular expression")
    if t == "object":
        props = schema.get("properties") or {}
        order = schema.get("x-order")
        if order is not None and (not isinstance(order, list) or not all(o in props for o in order)):
            errs.append(f"{path}: x-order lists the properties in their display order")
        if not isinstance(props, dict):
            errs.append(f"{path}: properties must be an object")
            props = {}
        for name, sub in props.items():
            errs += check_schema(sub, f"{path}.{name}")
        for r in schema.get("required") or []:
            if r not in props:
                errs.append(f"{path}: required field '{r}' is not among the properties")
    if t == "array":
        errs += check_schema(schema.get("items") or {"type": "string"}, f"{path}[]")
    return errs


def validate(schema: dict[str, Any], value: Any, path: str = "") -> list[str]:
    """What is wrong with ``value`` under ``schema`` (empty when it is valid)."""
    errs: list[str] = []
    label = path or "the form"
    t = schema.get("type")
    if t == "object":
        if not isinstance(value, dict):
            return [f"{label} must be an object"]
        props = schema.get("properties") or {}
        for r in schema.get("required") or []:
            v = value.get(r)
            if v is None or (isinstance(v, str) and not v.strip()):
                errs.append(f"{(props.get(r) or {}).get('title') or r} is required")
        for k, v in value.items():
            if k not in props:
                errs.append(f"'{k}' is not a field of this form")
            elif v is not None:
                errs += validate(props[k], v, (props[k] or {}).get("title") or k)
        return errs
    if t == "string":
        if not isinstance(value, str):
            return [f"{label} must be text"]
        if "minLength" in schema and len(value.strip()) < schema["minLength"]:
            errs.append(f"{label} needs at least {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errs.append(f"{label} takes at most {schema['maxLength']} characters")
        if "pattern" in schema and value and not re.fullmatch(schema["pattern"], value):
            errs.append(f"{label} is not in the expected form")
        if schema.get("format") == "date" and value:
            try:
                date.fromisoformat(value)
            except ValueError:
                errs.append(f"{label} must be a date (YYYY-MM-DD)")
    elif t in ("number", "integer"):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or (t == "integer" and not isinstance(value, int)):
            return [f"{label} must be {'a whole number' if t == 'integer' else 'a number'}"]
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{label} must be at least {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{label} must be at most {schema['maximum']}")
    elif t == "boolean":
        if not isinstance(value, bool):
            return [f"{label} must be yes or no"]
    elif t == "array":
        if not isinstance(value, list):
            return [f"{label} must be a list"]
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{label} needs at least {schema['minItems']} entries")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{label} takes at most {schema['maxItems']} entries")
        for i, v in enumerate(value):
            errs += validate(schema.get("items") or {"type": "string"}, v, f"{label} {i + 1}")
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{label} must be one of the listed choices")
    return errs
