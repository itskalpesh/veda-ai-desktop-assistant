"""Validated chart payloads for rendering user-provided numeric data in chat."""

from __future__ import annotations

import math
import re
from typing import Any


VISUALIZATION_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "visualize_data",
        "description": (
            "Render a bar chart from numeric data supplied by the user or read from their files. "
            "Never invent or estimate values. If no numeric dataset is available, ask the user to provide it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "unit": {"type": "string"},
                "items": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 24,
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string"},
                            "value": {"type": "number"},
                        },
                        "required": ["label", "value"],
                    },
                },
            },
            "required": ["title", "items"],
        },
    },
}


def build_chart_payload(arguments: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Validate chart values against the request so the model cannot fabricate data."""
    raw_items = arguments.get("items")
    if not isinstance(raw_items, list) or not 2 <= len(raw_items) <= 24:
        raise ValueError("Provide at least two and at most 24 data points to draw a chart.")

    source_folded = source_text.casefold()
    items: list[dict[str, Any]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            raise ValueError("Each chart item needs a label and numeric value.")
        label = " ".join(str(raw.get("label") or "").split())[:80]
        try:
            value = float(raw.get("value"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Chart values must be numeric.") from exc
        if not label or not math.isfinite(value):
            raise ValueError("Each chart item needs a label and a finite numeric value.")
        label_at = source_folded.find(label.casefold())
        nearby = source_text[max(0, label_at - 100):label_at + len(label) + 100] if label_at >= 0 else ""
        nearby_numbers = {
            _number_key(match.group(0))
            for match in re.finditer(r"(?<![\w.])-?\d+(?:[,.]\d+)*(?:\.\d+)?%?", nearby)
        }
        if label_at < 0 or _number_key(str(value)) not in nearby_numbers:
            raise ValueError("Chart labels and values must come from the user's supplied data. Paste the dataset as rows like `Item, Value`.")
        items.append({"label": label, "value": value})

    return {
        "title": " ".join(str(arguments.get("title") or "Data chart").split())[:120],
        "subtitle": " ".join(str(arguments.get("subtitle") or "").split())[:160],
        "unit": " ".join(str(arguments.get("unit") or "").split())[:20],
        "items": items,
    }


def _number_key(value: str) -> str:
    value = value.strip().replace(",", "").removesuffix("%")
    try:
        number = float(value)
    except ValueError:
        return value
    return str(number)
