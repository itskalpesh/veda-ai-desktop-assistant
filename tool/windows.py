"""Allowlisted Windows desktop operations used by VEDA workflows."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable


WINDOWS_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "vscode": "Code.exe",
    "excel": "EXCEL.EXE",
    "word": "WINWORD.EXE",
    "powerpoint": "POWERPNT.EXE",
    "access": "MSACCESS.EXE",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
}


def _resolve_executable(app_name: str) -> str:
    executable = WINDOWS_APPS[app_name]
    if app_name in {"notepad", "calculator", "paint"}:
        return executable
    located = shutil.which(executable)
    if located:
        return located
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
    candidates: dict[str, list[Path]] = {
        "vscode": [local / "Programs/Microsoft VS Code/Code.exe", program_files / "Microsoft VS Code/Code.exe"],
        "chrome": [program_files / "Google/Chrome/Application/chrome.exe", program_files_x86 / "Google/Chrome/Application/chrome.exe", local / "Google/Chrome/Application/chrome.exe"],
        "edge": [program_files_x86 / "Microsoft/Edge/Application/msedge.exe", program_files / "Microsoft/Edge/Application/msedge.exe", local / "Microsoft/Edge/Application/msedge.exe"],
    }
    if app_name in {"excel", "word", "powerpoint", "access"}:
        office_exe = WINDOWS_APPS[app_name]
        candidates[app_name] = [
            base / "Microsoft Office/root/Office16" / office_exe
            for base in (program_files, program_files_x86)
        ] + [
            base / "Microsoft Office/Office16" / office_exe
            for base in (program_files, program_files_x86)
        ]
    candidate = next((item for item in candidates.get(app_name, []) if item.is_file()), None)
    if candidate:
        return str(candidate)
    raise FileNotFoundError(f"{app_name.title()} was not found on this computer.")


def open_windows_app(
    app: str,
    file_path: str | Path | None = None,
    *,
    is_windows: bool | None = None,
    popen: Callable[..., Any] = subprocess.Popen,
    startfile: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    if is_windows is None:
        is_windows = os.name == "nt"
    if not is_windows:
        raise RuntimeError("Desktop actions are available on Windows only.")
    app_name = str(app).casefold().strip()
    executable = WINDOWS_APPS.get(app_name) or ("default" if app_name == "default" else None)
    if not executable:
        raise ValueError("Available apps: Notepad, Calculator, Paint, VS Code, Excel, Word, PowerPoint, Access, Chrome, and Edge.")
    resolved_file: Path | None = None
    if file_path:
        resolved_file = Path(file_path).resolve()
        if not resolved_file.exists():
            raise FileNotFoundError("The file or folder to open does not exist.")
    if app_name == "default":
        if not resolved_file:
            raise ValueError("Choose a file path to open with its default app.")
        opener = startfile or getattr(os, "startfile", None)
        if not opener:
            raise RuntimeError("Opening a file with its default app is supported on Windows only.")
        opener(str(resolved_file))
        return {"ok": True, "app": app_name, "file_path": str(resolved_file)}
    args = [_resolve_executable(app_name)]
    if resolved_file:
        args.append(str(resolved_file))
    popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"ok": True, "app": app_name, "file_path": str(resolved_file) if resolved_file else None}


def open_windows_folder(path: str | Path, *, is_windows: bool | None = None, popen: Callable[..., Any] = subprocess.Popen) -> dict[str, Any]:
    if is_windows is None:
        is_windows = os.name == "nt"
    if not is_windows:
        raise RuntimeError("Desktop actions are available on Windows only.")
    folder = Path(path).resolve()
    if not folder.is_dir():
        raise FileNotFoundError("Folder not found.")
    popen(["explorer.exe", str(folder)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"ok": True, "path": str(folder)}
