"""Small deterministic formatter for VEDA replies and workflow summaries."""

from __future__ import annotations

import re
from typing import Any


RESPONSE_FORMATTER_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "format_response",
        "description": "Format user-provided or tool-produced text as clean Markdown or plain text without changing its meaning.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "style": {"type": "string", "enum": ["markdown", "plain"]},
            },
            "required": ["text"],
        },
    },
}


def format_response(text: str, style: str = "markdown") -> str:
    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    value = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", value)
    if style == "plain":
        value = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", value)
        value = re.sub(r"(?m)^\s*[-*+]\s+", "• ", value)
        value = re.sub(r"(?<!`)`([^`\n]+)`(?!`)", r"\1", value)
    elif style != "markdown":
        raise ValueError("Response style must be markdown or plain.")
    if value.count("```") % 2:
        value += "\n```"
    return value


def format_workflow_result(result: dict[str, Any]) -> str:
    steps = result.get("steps") or []
    lines = ["### Workflow results"]
    for item in steps:
        action = str(item.get("action") or "task").replace("_", " ").capitalize()
        if item.get("ok"):
            data = item.get("result") or {}
            detail = data.get("path") or data.get("file_path") or data.get("app") or data.get("message")
            lines.append(f"- ✅ {action}" + (f": `{detail}`" if detail else ""))
        else:
            lines.append(f"- ❌ {action}: {item.get('error', 'Task failed.')}")
    if not steps:
        lines.append("- No workflow steps were run.")
    return format_response("\n".join(lines))
