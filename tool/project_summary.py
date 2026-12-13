"""Workspace source discovery for explicit, local project-summary tasks."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable


PROJECT_SUMMARY_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "create_workspace_summary",
        "description": (
            "Create a Markdown summary file in the selected workspace. Read relevant project files, including PDFs, "
            "and summarize only what those files support. Use this when the user asks to create a project or document summary."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Output path relative to the selected workspace; defaults to summary.md"},
                "source_paths": {"type": "array", "items": {"type": "string"}, "description": "Optional workspace files to summarize"},
            },
            "required": [],
        },
    },
}


def collect_summary_sources(
    root: Path,
    discovered_files: Iterable[Path],
    extract_text: Callable[[Path, bytes], str],
    requested_paths: list[str] | None = None,
    *,
    max_files: int = 10,
    max_chars: int = 14_000,
) -> str:
    """Extract bounded evidence from relevant workspace files without indexing RAG."""
    root = root.resolve()
    files: list[Path] = []
    by_relative = {
        path.resolve().relative_to(root).as_posix().casefold(): path.resolve()
        for path in discovered_files
        if path.is_file() and path.resolve().is_relative_to(root)
    }
    if requested_paths:
        for requested in requested_paths[:max_files]:
            candidate = (root / requested).resolve()
            if not candidate.is_relative_to(root):
                continue
            match = by_relative.get(candidate.relative_to(root).as_posix().casefold())
            if match and match not in files:
                files.append(match)
    else:
        def priority(path: Path) -> tuple[int, str]:
            name = path.name.casefold()
            suffix = path.suffix.casefold()
            if name in {"readme", "readme.md", "readme.txt", "readme.rst"}:
                rank = 0
            elif name.startswith(("project", "overview", "about", "architecture", "spec", "requirements")):
                rank = 1
            elif suffix == ".pdf":
                rank = 2
            elif suffix in {".md", ".rst", ".txt"}:
                rank = 3
            elif suffix in {".toml", ".yaml", ".yml", ".json"}:
                rank = 4
            else:
                rank = 5
            return rank, path.relative_to(root).as_posix().casefold()

        files = sorted(by_relative.values(), key=priority)[:max_files]

    excerpts: list[str] = []
    remaining = max_chars
    for path in files:
        if remaining <= 0:
            break
        try:
            if path.stat().st_size > 25 * 1024 * 1024:
                continue
            raw = path.read_bytes()
            content = extract_text(path, raw).strip()
        except (OSError, ValueError, UnicodeError, RuntimeError):
            continue
        if not content:
            continue
        excerpt = content[:remaining]
        relative = path.relative_to(root).as_posix()
        block = f"[Workspace file: {relative}]\n{excerpt}"
        excerpts.append(block)
        remaining -= len(excerpt)
    return "\n\n".join(excerpts)
