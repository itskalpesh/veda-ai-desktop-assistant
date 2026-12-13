"""Small, allowlisted local system and filesystem tools for natural-language actions."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from tool.windows import open_windows_app


def current_time() -> dict[str, str]:
    now = datetime.now().astimezone()
    return {"time": now.strftime("%I:%M:%S %p"), "date": now.strftime("%A, %B %d, %Y"), "timezone": now.tzname() or "local"}


def system_info() -> dict[str, Any]:
    result: dict[str, Any] = {
        "operating_system": platform.platform(),
        "architecture": platform.machine(),
        "processor": platform.processor() or "Unknown",
        "logical_cpu_count": os.cpu_count(),
        "drives": [],
    }
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        memory = MemoryStatus()
        memory.dwLength = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            result["memory_gb"] = round(memory.ullTotalPhys / (1024 ** 3), 1)
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            if bitmask & 1:
                drive = f"{letter}:\\"
                try:
                    usage = shutil.disk_usage(drive)
                    result["drives"].append({"drive": drive, "total_gb": round(usage.total / 1e9, 1), "free_gb": round(usage.free / 1e9, 1)})
                except OSError:
                    pass
            bitmask >>= 1
    return result


def resolve_local_path(path: str, workspace_root: str | Path | None) -> Path:
    raw = str(path or "").strip().strip('"')
    if not raw and not workspace_root:
        raise ValueError("Select a workspace or provide a full folder path.")
    candidate = Path(raw).expanduser() if raw else Path(workspace_root)
    if not candidate.is_absolute():
        if not workspace_root:
            raise ValueError("Give an absolute path or select a workspace first.")
        root = Path(workspace_root).resolve()
        candidate = (root / candidate).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("Relative paths must stay inside the selected workspace.")
    return candidate.resolve()


def list_local_directory(path: str, workspace_root: str | Path | None, recursive: bool = False, limit: int = 200) -> dict[str, Any]:
    root = resolve_local_path(path, workspace_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")
    limit = max(1, min(int(limit), 500))
    entries: list[dict[str, Any]] = []
    total = 0
    file_count = 0
    folder_count = 0
    truncated = False
    if recursive:
        def mark_scan_error(_: OSError) -> None:
            nonlocal truncated
            truncated = True

        for current, directories, filenames in os.walk(root, followlinks=False, onerror=mark_scan_error):
            directories[:] = [name for name in directories if name not in {"$Recycle.Bin", "System Volume Information"}]
            folder_count += len(directories)
            file_count += len(filenames)
            for name in [*directories, *filenames]:
                total += 1
                if len(entries) < limit:
                    item = Path(current) / name
                    entries.append({"name": name, "path": str(item), "type": "folder" if name in directories else "file"})
                if total >= 30000:
                    truncated = True
                    break
            if truncated:
                break
    else:
        children = list(root.iterdir())
        total = len(children)
        file_count = sum(1 for item in children if item.is_file())
        folder_count = total - file_count
        entries = [{"name": item.name, "path": str(item), "type": "folder" if item.is_dir() else "file"} for item in children[:limit]]
        truncated = total > limit
    return {"path": str(root), "recursive": recursive, "total_entries": total, "total_files": file_count, "total_folders": folder_count, "entries": entries, "truncated": truncated}


def find_local_files(name: str, path: str, workspace_root: str | Path | None, limit: int = 100, category: str = "all") -> dict[str, Any]:
    needle = str(name or "").strip().casefold()
    category = str(category or "all").strip().casefold()
    extensions = {
        "image": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".tif", ".tiff", ".ico", ".heic", ".avif"},
        "video": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv"},
        "audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"},
        "document": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv"},
        "code": {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".xml", ".sql", ".yaml", ".yml", ".toml", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".sh", ".bat"},
    }
    category_aliases = {"img": "image", "imgs": "image", "images": "image", "photo": "image", "photos": "image", "picture": "image", "pictures": "image", "videos": "video", "documents": "document", "docs": "document", "files": "all"}
    category = category_aliases.get(category, category)
    if category not in {"all", *extensions}:
        raise ValueError("Search category must be all, image, video, audio, document, or code.")
    extension_filter: set[str] = extensions.get(category, set())
    if needle.startswith("*."):
        extension_filter = {needle[1:]}
        needle = ""
    elif re.fullmatch(r"\.[a-z0-9]{1,10}", needle):
        extension_filter = {needle}
        needle = ""
    root = resolve_local_path(path, workspace_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")
    limit = max(1, min(int(limit), 100))
    matches: list[str] = []
    scanned = 0
    truncated = False
    def mark_scan_error(_: OSError) -> None:
        nonlocal truncated
        truncated = True

    for current, directories, filenames in os.walk(root, followlinks=False, onerror=mark_scan_error):
        directories[:] = [name for name in directories if name not in {"$Recycle.Bin", "System Volume Information"}]
        for filename in filenames:
            scanned += 1
            ext = Path(filename).suffix.casefold()
            if (not needle or needle in filename.casefold()) and (not extension_filter or ext in extension_filter):
                matches.append(str(Path(current) / filename))
                if len(matches) >= limit:
                    truncated = True
                    break
            if scanned >= 100000:
                truncated = True
                break
        if truncated:
            break
    return {"root": str(root), "query": name, "category": category, "matches": matches, "scanned_files": scanned, "truncated": truncated}


def get_system_volume() -> float:
    return _audio_endpoint_volume()


def adjust_system_volume(delta_percent: float) -> dict[str, float]:
    before = _audio_endpoint_volume()
    after = min(100.0, max(0.0, before + float(delta_percent)))
    _audio_endpoint_volume(after)
    verified = _audio_endpoint_volume()
    return {"before_percent": round(before, 1), "volume_percent": round(verified, 1), "requested_delta_percent": float(delta_percent)}


def _audio_endpoint_volume(value: float | None = None) -> float:
    if os.name != "nt":
        raise RuntimeError("Master volume control is available on Windows only.")
    import uuid

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    def parse_guid(value: str) -> GUID:
        parsed = uuid.UUID(value)
        guid = GUID()
        ole32.CLSIDFromString(ctypes.c_wchar_p("{" + str(parsed) + "}"), ctypes.byref(guid))
        return guid

    def method(pointer: ctypes.c_void_p, index: int, result: Any, *arguments: Any) -> Any:
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        call = ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *arguments)(table[index])
        return lambda *args: call(pointer, *args)

    def release(pointer: ctypes.c_void_p | None) -> None:
        if pointer and pointer.value:
            method(pointer, 2, ctypes.c_ulong)()

    ole32 = ctypes.windll.ole32
    ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
    ole32.CLSIDFromString.restype = ctypes.c_long
    ole32.CoInitialize.argtypes = [ctypes.c_void_p]
    ole32.CoInitialize.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoCreateInstance.restype = ctypes.c_long
    initialized = ole32.CoInitialize(None) in (0, 1)
    enumerator = ctypes.c_void_p()
    device = ctypes.c_void_p()
    endpoint = ctypes.c_void_p()
    try:
        clsid = parse_guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
        iid_enumerator = parse_guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
        iid_volume = parse_guid("5CDF2C82-841E-4546-9722-0CF74078229A")
        result = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid_enumerator), ctypes.byref(enumerator))
        if result < 0:
            raise OSError(f"Windows audio initialization failed (0x{result & 0xffffffff:08X}).")
        result = method(enumerator, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(0, 1, ctypes.byref(device))
        if result < 0:
            raise OSError("Windows could not find the default audio output device.")
        result = method(device, 3, ctypes.c_long, ctypes.POINTER(GUID), ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(iid_volume), 23, None, ctypes.byref(endpoint))
        if result < 0:
            raise OSError("Windows could not access master volume controls.")
        if value is None:
            current = ctypes.c_float()
            result = method(endpoint, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float),)(ctypes.byref(current))
            if result < 0:
                raise OSError("Windows could not read the current master volume.")
            return max(0.0, min(100.0, current.value * 100.0))
        normalized = ctypes.c_float(max(0.0, min(100.0, value)) / 100.0)
        result = method(endpoint, 7, ctypes.c_long, ctypes.c_float, ctypes.c_void_p)(normalized, None)
        if result < 0:
            raise OSError("Windows could not set master volume.")
        return normalized.value * 100.0
    finally:
        release(endpoint)
        release(device)
        release(enumerator)
        if initialized:
            ole32.CoUninitialize()


def set_quick_setting(target: str, state: str) -> dict[str, Any]:
    allowed = {"wifi", "bluetooth", "energy_saver", "mobile_hotspot"}
    target = str(target or "").casefold().strip()
    state = str(state or "").casefold().strip()
    if target not in allowed or state not in {"on", "off"}:
        raise ValueError("Choose Wi-Fi, Bluetooth, Energy Saver, or Mobile Hotspot and an on/off state.")
    if os.name != "nt":
        raise RuntimeError("Windows Quick Settings controls are available on Windows only.")
    script = Path(__file__).with_name("quick_settings.ps1")
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Target", target, "-State", state]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    try:
        result = json.loads(completed.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        detail = completed.stderr.strip() or completed.stdout.strip() or "Windows Quick Settings did not return a result."
        raise RuntimeError(detail[-1200:])
    if completed.returncode != 0 or not result.get("ok"):
        raise RuntimeError(str(result.get("error") or completed.stderr.strip() or "Windows could not change that Quick Settings control."))
    return result


def open_local_path(path: str, workspace_root: str | Path | None, app: str = "explorer") -> dict[str, Any]:
    target = resolve_local_path(path, workspace_root)
    if not target.exists():
        raise FileNotFoundError(f"Path not found: {target}")
    app = app.casefold().strip()
    if app in {"explorer", "file explorer"}:
        if os.name != "nt":
            raise RuntimeError("Opening desktop paths is supported on Windows only.")
        args = ["explorer.exe", str(target)]
    else:
        aliases = {"vs code": "vscode", "visual studio code": "vscode", "code": "vscode",
                   "ms word": "word", "power point": "powerpoint", "default app": "default"}
        app = aliases.get(app, app)
        return open_windows_app(app, target)
    subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"ok": True, "path": str(target), "app": app}


