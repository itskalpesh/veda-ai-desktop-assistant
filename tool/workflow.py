"""Bounded, ordered execution for multi-step assistant workflows."""

from __future__ import annotations

from typing import Any, Callable


WORKFLOW_ACTIONS = {
    "create_file", "write_file", "append_file", "edit_file", "delete_file", "read_file",
    "open_app", "write_text_in_notepad", "open_workspace_file_in_notepad", "open_workspace_file_in_app", "open_workspace_folder", "copy_file", "move_file",
}
MAX_WORKFLOW_STEPS = 10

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
                            "app": {"type": "string", "enum": ["notepad", "calculator", "paint", "vscode", "excel", "word", "powerpoint", "access", "chrome", "edge"]},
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


def execute_workflow(tasks: Any, run_step: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """Run requested tasks in order and stop safely after the first failed step."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("A workflow must contain at least one task.")
    if len(tasks) > MAX_WORKFLOW_STEPS:
        raise ValueError(f"A workflow can contain at most {MAX_WORKFLOW_STEPS} tasks.")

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
