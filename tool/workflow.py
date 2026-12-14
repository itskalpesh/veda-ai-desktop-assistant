"""Bounded, ordered execution for multi-step assistant workflows."""

from __future__ import annotations

import json
from pathlib import PureWindowsPath
from typing import Any, Callable


WORKFLOW_APPS = {
    "notepad", "calculator", "paint", "vscode", "excel", "word", "powerpoint", "access", "chrome", "edge",
}
WORKFLOW_ACTIONS = {
    "create_file", "write_file", "append_file", "edit_file", "delete_file", "read_file",
    "open_app", "write_text_in_notepad", "open_workspace_file_in_notepad", "open_workspace_file_in_app", "open_workspace_folder", "copy_file", "move_file",
}
MAX_WORKFLOW_STEPS = 10
MAX_WORKFLOW_PLAN_BYTES = 2_500_000

WORKFLOW_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "execute_workflow",
    "description": "Execute up to 10 user-requested tasks in order. Use only the listed file operations and allowlisted Windows apps. For write_text_in_notepad, write complete relevant content for the user's current topic; if code is requested, include complete runnable source code, never a promise to type it later. Ignore unrelated prior chat when drafting. A workflow stops at the first failed task.",
        "parameters": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": MAX_WORKFLOW_STEPS,
                    "items": {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string", "enum": sorted(WORKFLOW_ACTIONS)},
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                            "text": {"type": "string"},
                            "find": {"type": "string"},
                            "replace": {"type": "string"},
                            "app": {"type": "string", "enum": sorted(WORKFLOW_APPS)},
                            "destination": {"type": "string"},
                        },
                        "required": ["action"],
                    },
                }
            },
            "required": ["tasks"],
        },
    },
}


def validate_workflow_tasks(tasks: Any) -> list[dict[str, Any]]:
    """Validate a bounded workflow before it is saved or run."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("A workflow must contain at least one task.")
    if len(tasks) > MAX_WORKFLOW_STEPS:
        raise ValueError(f"A workflow can contain at most {MAX_WORKFLOW_STEPS} tasks.")
    if len(json.dumps(tasks, ensure_ascii=False).encode("utf-8")) > MAX_WORKFLOW_PLAN_BYTES:
        raise ValueError("Workflow tasks exceed the 2.5 MB size limit.")

    allowed_fields = {"action", "path", "content", "text", "find", "replace", "app", "destination"}
    path_actions = {
        "create_file", "write_file", "append_file", "edit_file", "delete_file", "read_file",
        "open_workspace_file_in_notepad", "open_workspace_file_in_app", "copy_file", "move_file",
    }
    validated: list[dict[str, Any]] = []
    for index, task in enumerate(tasks, start=1):
        if not isinstance(task, dict):
            raise ValueError(f"Workflow step {index} must be an object.")
        if set(task) - allowed_fields:
            raise ValueError(f"Workflow step {index} contains an unsupported field.")
        action = task.get("action")
        if not isinstance(action, str) or action not in WORKFLOW_ACTIONS:
            raise ValueError(f"Workflow step {index} has an unsupported action.")
        for field in ({"path"} if action in path_actions or "path" in task else set()) | (
            {"destination"} if action in {"copy_file", "move_file"} else set()
        ):
            path = task.get(field)
            if not isinstance(path, str) or not path.strip():
                raise ValueError(f"Workflow step {index} requires a relative {field} path.")
            normalized_path = path.replace("\\", "/")
            if (
                normalized_path.startswith("/")
                or PureWindowsPath(path).drive
                or any(part == ".." for part in normalized_path.split("/"))
            ):
                raise ValueError(f"Workflow step {index} {field} must stay inside the selected workspace.")
        if action in {"open_app", "open_workspace_file_in_app"}:
            app = task.get("app")
            if not isinstance(app, str) or app not in WORKFLOW_APPS | {"default"}:
                raise ValueError(f"Workflow step {index} requires a supported application.")
            if action == "open_app" and app == "default":
                raise ValueError(f"Workflow step {index} requires a named application.")
        if action == "write_text_in_notepad" and not str(task.get("text") or task.get("content") or "").strip():
            raise ValueError(f"Workflow step {index} requires text for Notepad.")
        for field, value in task.items():
            if field == "action":
                continue
            if not isinstance(value, str):
                raise ValueError(f"Workflow step {index} field '{field}' must be text.")
            max_length = 2_000_000 if field in {"content", "text"} else 2048 if field in {"path", "destination"} else 100_000
            if len(value) > max_length:
                raise ValueError(f"Workflow step {index} field '{field}' is too long.")
        validated.append(dict(task))
    return validated


def execute_workflow(tasks: Any, run_step: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """Run requested tasks in order and stop safely after the first failed step."""
    tasks = validate_workflow_tasks(tasks)

    results: list[dict[str, Any]] = []
    for index, task in enumerate(tasks, start=1):
        if not isinstance(task, dict) or task.get("action") not in WORKFLOW_ACTIONS:
            results.append({"step": index, "ok": False, "error": "The workflow contains an unsupported action."})
            break
        try:
            result = run_step(task)
            if not isinstance(result, dict) or result.get("ok") is False or "error" in result:
                detail = result.get("error", "The task did not complete.") if isinstance(result, dict) else "Invalid task result."
                results.append({"step": index, "action": task["action"], "ok": False, "error": str(detail)})
                break
            results.append({"step": index, "action": task["action"], "ok": True, "result": result})
        except Exception as exc:
            results.append({
                "step": index,
                "action": task["action"],
                "ok": False,
                "error": str(getattr(exc, "detail", exc)),
            })
            break
    return {"ok": bool(results) and all(item["ok"] for item in results), "completed": sum(item["ok"] for item in results), "steps": results}
