"""VEDA assistant API and frontend host."""

from __future__ import annotations

import importlib.util
import base64
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.background import BackgroundTask
from tool.rag import (
    MAX_RAG_UPLOAD_BYTES,
    RAG_EXTENSIONS,
    RAG_MAX_FILE_BYTES,
    RAG_MAX_TOTAL_BYTES,
    RagTool,
)
from tool.response_formatter import RESPONSE_FORMATTER_TOOL_SCHEMA, format_response, format_workflow_result
from tool.windows import open_windows_app, open_windows_folder
from tool.workflow import WORKFLOW_ACTIONS, WORKFLOW_TOOL_SCHEMA, execute_workflow, validate_workflow_tasks
from tool.intent_router import route_user_request, should_use_workspace_rag
from tool.system_tools import adjust_system_volume, current_time, find_local_files, list_local_directory, open_local_path, set_quick_setting, system_info
from tool.visualization import VISUALIZATION_TOOL_SCHEMA, build_chart_payload
from tool.project_summary import PROJECT_SUMMARY_TOOL_SCHEMA, collect_summary_sources
from tool.math_tools import analyze as analyze_statistics_data, calculate as calculate_math_expression


ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT_DIR / "frontend"
DATA_DIR = Path(os.environ.get("VEDA_DATA_DIR", ROOT_DIR / "data")).expanduser().resolve()
DB_PATH = DATA_DIR / "veda.sqlite3"
DATABASE_EXISTED_AT_STARTUP = DB_PATH.is_file()
MODELS_DIR = Path(os.environ.get("VEDA_MODELS_DIR", ROOT_DIR / "models")).expanduser().resolve()
LLAMA_DIR = ROOT_DIR / "llama-server"
LLAMA_EXE = Path(os.environ.get("VEDA_LLAMA_SERVER", LLAMA_DIR / "llama-server.exe")).expanduser()
LLAMA_URL = os.environ.get("VEDA_LLAMA_URL", "http://127.0.0.1:8081").rstrip("/")
LLAMA_URL_PARTS = urlsplit(LLAMA_URL)
if LLAMA_URL_PARTS.scheme != "http" or LLAMA_URL_PARTS.hostname not in {"127.0.0.1", "localhost", "::1"}:
    raise RuntimeError("VEDA_LLAMA_URL must point to an HTTP server on this machine.")
WHISPER_MODEL_PATH = Path(
    os.environ.get("VEDA_WHISPER_MODEL", MODELS_DIR / "whisper-tiny")
).expanduser()
PIPER_MODEL_PATH = Path(
    os.environ.get("VEDA_PIPER_MODEL", MODELS_DIR / "piper" / "en_US-lessac-medium.onnx")
).expanduser()
PIPER_VOICE_PATHS = {
    "en": PIPER_MODEL_PATH,
    "hi": MODELS_DIR / "piper" / "hi_IN-pratham-medium.onnx",
    "mr": MODELS_DIR / "piper" / "mr_IN-google-medium.onnx",
}
MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_PROMPT_CHARS = 100_000
DEFAULT_OPENAI_COMPATIBLE_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_COMPATIBLE_MODEL = "gpt-4o-mini"
MAX_AGENT_PLAN_STEPS = 6
MAX_AGENT_PLAN_BYTES = 64_000
MAX_AGENT_RUN_HISTORY = 50
MAX_PENDING_AGENT_RUNS = 10
STARTER_PACK_VERSION_V1 = "2026-12-14-v1"
STARTER_PACK_VERSION_V2 = "2026-12-14-v2"
STARTER_PACK_VERSION = "2026-12-14-v3"
STARTER_PROMPT_SKILLS = (
    (
        "starter-skill-explain-code-v1",
        "Explain code clearly",
        "Use when asking VEDA to understand code.",
        "Explain the code's purpose first, then its main flow and important edge cases. Define unfamiliar terms briefly. Ground claims in the provided code and distinguish observations from suggestions.",
    ),
    (
        "starter-skill-project-guide-v1",
        "Workspace project guide",
        "Use when asking about a selected project.",
        "Give a concise overview of the project's purpose, important components, and how they relate. Use only files and evidence actually provided by workspace retrieval or tools; identify uncertainty instead of guessing.",
    ),
    (
        "starter-skill-writing-review-v1",
        "Review writing",
        "Use when asking for writing feedback.",
        "Review for clarity, structure, tone, and grammar. Preserve the author's intent and voice. Separate concrete issues from optional suggestions, and do not rewrite the text unless requested.",
    ),
    (
        "starter-skill-debug-error-v1",
        "Debug an error",
        "Use when providing an error message or traceback.",
        "Identify the relevant error and likely cause from the supplied evidence. Suggest the smallest verifiable next step. Do not claim code was run or a fix was verified unless an actual tool or test result confirms it.",
    ),
)
STARTER_PROMPT_SKILL_ADDITIONS_V2 = (
    (
        "starter-skill-document-summary-v2",
        "Summarize a document",
        "Use with a supplied document or retrieved workspace files.",
        "Summarize only the supplied document or retrieved workspace sources. Preserve important names, dates, figures, and qualifications. Organize the result into purpose, key points, and open questions. Cite a source file or page only when that information is available, and mark missing details instead of inferring them.",
    ),
    (
        "starter-skill-study-tutor-v2",
        "Study tutor",
        "Use when learning a topic or practicing a concept.",
        "Explain the requested topic in plain language at the level indicated by the user. Give one short worked example, then end with one concise self-check question. If the user shares an attempt, explain what is correct and clarify misunderstandings respectfully. Do not invent curriculum requirements.",
    ),
    (
        "starter-skill-data-analysis-v2",
        "Analyze tabular data",
        "Use when interpreting supplied or retrieved tables.",
        "Use only the supplied or retrieved data. Check column meanings, units, missing values, and duplicates before drawing conclusions. Show the basis for numeric claims, distinguish descriptive patterns from causal claims, and state uncertainty or assumptions.",
    ),
    (
        "starter-skill-test-design-v2",
        "Design focused tests",
        "Use when planning tests for a behavior or code change.",
        "Propose a small set of focused tests for normal behavior, important boundaries, and failure cases. Follow the project's test framework when it is evident. Explain the behavior each test protects, avoid unrelated implementation details, and never claim tests were run without an actual result.",
    ),
)
STARTER_PROMPT_SKILL_ADDITIONS = (
    (
        "starter-skill-milestone-planning-v3",
        "Plan a project milestone",
        "Use when breaking a project goal into milestones.",
        "Turn the user's goal into a small ordered set of milestones, each with a concrete deliverable, completion criteria, dependencies, and risks. Keep scope proportionate, distinguish assumptions, and avoid treating optional ideas as requirements.",
    ),
    (
        "starter-skill-release-notes-v3",
        "Prepare release notes",
        "Use when drafting notes for a release.",
        "Group verified user-facing changes into Added, Changed, Fixed, and Known issues. Use only supplied or repository evidence, omit empty sections, explain impact plainly, and flag anything that is unverified. Do not invent version numbers or dates.",
    ),
)
STARTER_WORKFLOW_PLANS = (
    (
        "starter-plan-project-checklist-v1",
        "Create a project checklist",
        "Create a starter checklist in the selected workspace without replacing an existing file.",
        [{"action": "create_file", "path": "PROJECT-CHECKLIST.md", "content": "# Project checklist\n\n## Goals\n- [ ] Describe the project goal\n\n## Setup\n- [ ] Document prerequisites and setup steps\n\n## Verification\n- [ ] Record the checks needed before release\n\n## Follow-up\n- [ ] List open questions and next steps\n"}],
    ),
    (
        "starter-plan-meeting-notes-v1",
        "Create a meeting notes template",
        "Create a reusable meeting-notes template in the selected workspace.",
        [{"action": "create_file", "path": "MEETING-NOTES.md", "content": "# Meeting notes\n\n- Date:\n- Participants:\n- Topic:\n\n## Discussion\n\n## Decisions\n\n## Action items\n- [ ] Owner — task — due date\n\n## Open questions\n"}],
    ),
)
STARTER_WORKFLOW_PLAN_ADDITIONS_V2 = (
    (
        "starter-plan-bug-report-v2",
        "Create a bug report template",
        "Create BUG-REPORT.md in the selected workspace for reproducible issue reports without replacing an existing file.",
        [{"action": "create_file", "path": "BUG-REPORT.md", "content": "# Bug report\n\n## Summary\n\n## Environment\n- Operating system:\n- App/version:\n\n## Preconditions\n\n## Steps to reproduce\n1. \n\n## Expected behavior\n\n## Actual behavior\n\n## Frequency\n\n## Logs or screenshots\n\n## Additional notes\n"}],
    ),
    (
        "starter-plan-test-plan-v2",
        "Create a test plan template",
        "Create TEST-PLAN.md in the selected workspace to organize test scope and scenarios without replacing an existing file.",
        [{"action": "create_file", "path": "TEST-PLAN.md", "content": "# Test plan\n\n## Objective\n\n## Scope\n### In scope\n\n### Out of scope\n\n## Test environment\n\n## Scenarios\n| ID | Scenario | Input / steps | Expected result | Status |\n|---|---|---|---|---|\n| T-01 |  |  |  | Not run |\n\n## Risks and assumptions\n\n## Exit criteria\n"}],
    ),
    (
        "starter-plan-study-plan-v2",
        "Create a study plan template",
        "Create STUDY-PLAN.md in the selected workspace to organize learning goals and review without replacing an existing file.",
        [{"action": "create_file", "path": "STUDY-PLAN.md", "content": "# Study plan\n\n## Learning goal\n\n## Available time\n\n## Topics\n| Topic | Priority | Target date | Status |\n|---|---|---|---|\n|  |  |  | Not started |\n\n## Weekly schedule\n\n## Practice and review\n\n## Questions or blockers\n\n## Progress notes\n"}],
    ),
)
STARTER_WORKFLOW_PLAN_ADDITIONS = (
    (
        "starter-plan-release-checklist-v3",
        "Create a release checklist",
        "Create RELEASE-CHECKLIST.md in the selected workspace to track release readiness.",
        [{"action": "create_file", "path": "RELEASE-CHECKLIST.md", "content": "# Release checklist\n\n## Scope and version\n- [ ] Confirm the release scope and version\n\n## Quality\n- [ ] Run the relevant automated tests\n- [ ] Review known issues and regressions\n- [ ] Verify supported platforms and configuration\n\n## Documentation and packaging\n- [ ] Update user-facing documentation and release notes\n- [ ] Verify build artifacts and installation steps\n\n## Privacy and security\n- [ ] Check for secrets, unintended data, and permission changes\n\n## Sign-off\n- [ ] Record reviewer and release date\n- [ ] Capture remaining risks and follow-up actions\n"}],
    ),
    (
        "starter-plan-project-handoff-v3",
        "Create a project handoff template",
        "Create PROJECT-HANDOFF.md in the selected workspace to document the current project state.",
        [{"action": "create_file", "path": "PROJECT-HANDOFF.md", "content": "# Project handoff\n\n## Project purpose\n\n## Current status\n\n## Setup and run\n\n## Key files and components\n\n## Tests and verification\n\n## Decisions and constraints\n\n## Known issues and risks\n\n## Next actions\n| Action | Owner | Priority | Status |\n|---|---|---|---|\n|  |  |  | Not started |\n\n## Contacts and references\n"}],
    ),
)
AGENT_ALLOWED_ACTIONS = WORKFLOW_ACTIONS - {"write_text_in_notepad"}
AGENT_PLAN_TASK_SCHEMA = json.loads(json.dumps(
    WORKFLOW_TOOL_SCHEMA["function"]["parameters"]["properties"]["tasks"]["items"]
))
AGENT_PLAN_TASK_SCHEMA["properties"]["action"]["enum"] = sorted(AGENT_ALLOWED_ACTIONS)
AGENT_PLAN_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "propose_workflow",
        "description": (
            "Propose a bounded workflow for the user's request. This only creates a preview; "
            "do not execute any task. Use at most six existing VEDA workflow actions."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": MAX_AGENT_PLAN_STEPS,
                    "items": AGENT_PLAN_TASK_SCHEMA,
                }
            },
            "required": ["tasks"],
        },
    },
}
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
RUNTIME_SETTINGS_LOCK = threading.Lock()
PROVIDER_API_KEY = ""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def update_runtime_settings(**values: Any) -> None:
    with RUNTIME_SETTINGS_LOCK:
        _update_runtime_settings_locked(**values)


def _update_runtime_settings_locked(**values: Any) -> None:
    settings_path = DATA_DIR / "settings.json"
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.is_file() else {}
    except (OSError, json.JSONDecodeError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    settings.update(values)
    settings_tmp = DATA_DIR / ".settings.json.tmp"
    settings_tmp.write_text(json.dumps(settings), encoding="utf-8")
    os.replace(settings_tmp, settings_path)


@contextmanager
def connect_db():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _seed_starter_content(connection: sqlite3.Connection) -> None:
    seeded = connection.execute(
        "SELECT value FROM app_metadata WHERE key = 'starter_pack_version'"
    ).fetchone()
    if seeded and seeded["value"] == STARTER_PACK_VERSION:
        return

    if not seeded:
        prompt_skills = (
            STARTER_PROMPT_SKILLS
            + STARTER_PROMPT_SKILL_ADDITIONS_V2
            + STARTER_PROMPT_SKILL_ADDITIONS
        )
        workflow_plans = (
            STARTER_WORKFLOW_PLANS
            + STARTER_WORKFLOW_PLAN_ADDITIONS_V2
            + STARTER_WORKFLOW_PLAN_ADDITIONS
        )
    elif seeded["value"] == STARTER_PACK_VERSION_V1:
        prompt_skills = STARTER_PROMPT_SKILL_ADDITIONS_V2 + STARTER_PROMPT_SKILL_ADDITIONS
        workflow_plans = STARTER_WORKFLOW_PLAN_ADDITIONS_V2 + STARTER_WORKFLOW_PLAN_ADDITIONS
    else:
        prompt_skills = STARTER_PROMPT_SKILL_ADDITIONS
        workflow_plans = STARTER_WORKFLOW_PLAN_ADDITIONS

    now = utc_now()
    for skill_id, name, description, instructions in prompt_skills:
        connection.execute(
            """INSERT OR IGNORE INTO prompt_skills(id, name, description, instructions, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?)""",
            (skill_id, name, description, instructions, now, now),
        )
    for plan_id, name, description, tasks in workflow_plans:
        connection.execute(
            """INSERT OR IGNORE INTO workflow_plans(id, name, description, tasks_json, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?)""",
            (plan_id, name, description, json.dumps(tasks, ensure_ascii=False), now, now),
        )
    connection.execute(
        """INSERT INTO app_metadata(key, value) VALUES('starter_pack_version', ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
        (STARTER_PACK_VERSION,),
    )


def init_db() -> None:
    with connect_db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS workspaces (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                path TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS workspace_files (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                UNIQUE(workspace_id, path)
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                workspace_id TEXT REFERENCES workspaces(id) ON DELETE SET NULL,
                temporary INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_conversations_updated
                ON conversations(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_conversations_workspace
                ON conversations(workspace_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
                ON messages(conversation_id, created_at);

            CREATE TABLE IF NOT EXISTS rag_indexes (
                workspace_id TEXT PRIMARY KEY REFERENCES workspaces(id) ON DELETE CASCADE,
                files_indexed INTEGER NOT NULL,
                chunks_indexed INTEGER NOT NULL,
                indexed_at TEXT NOT NULL,
                complete INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS workflow_plans (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                tasks_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS prompt_skills (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                instructions TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agent_runs (
                id TEXT PRIMARY KEY,
                workspace_id TEXT REFERENCES workspaces(id) ON DELETE SET NULL,
                model TEXT NOT NULL DEFAULT 'local-model',
                request_summary TEXT NOT NULL,
                request_text TEXT,
                tasks_json TEXT,
                steps_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL CHECK(status IN ('awaiting_approval', 'running', 'completed', 'failed', 'cancelled')),
                result_summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_agent_runs_created
                ON agent_runs(created_at DESC);

            CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks USING fts5(
                workspace_id UNINDEXED,
                file_path UNINDEXED,
                chunk_index UNINDEXED,
                content,
                tokenize = 'unicode61 remove_diacritics 2'
            );
            """
        )
        rag_index_columns = {row[1] for row in connection.execute("PRAGMA table_info(rag_indexes)")}
        if "complete" not in rag_index_columns:
            connection.execute("ALTER TABLE rag_indexes ADD COLUMN complete INTEGER NOT NULL DEFAULT 0")
        if not DATABASE_EXISTED_AT_STARTUP:
            connection.execute(
                """INSERT OR IGNORE INTO workspaces(id, name, path, created_at)
                   VALUES(?, ?, ?, ?)""",
                ("ws-veda", "VEDA", str(ROOT_DIR), utc_now()),
            )
        _seed_starter_content(connection)
        interrupted_at = utc_now()
        connection.execute(
            """UPDATE agent_runs
               SET request_text = NULL, tasks_json = NULL, status = 'failed',
                   result_summary = 'Execution was interrupted; VEDA did not resume it. Check the workspace for completed actions.',
                   updated_at = ?, completed_at = ?
               WHERE status = 'running'""",
            (interrupted_at, interrupted_at),
        )


init_db()


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    path: str = Field(default="", max_length=1024)
    initial_file: str = Field(default="", max_length=260)


class FolderDialogRequest(BaseModel):
    current_path: str = Field(default="", max_length=2048)


class WorkspaceFileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=260)
    path: str | None = Field(default=None, max_length=1024)
    size_bytes: int = Field(default=0, ge=0)


class FileOperation(BaseModel):
    path: str = Field(min_length=1, max_length=2048)
    operation: str = Field(pattern="^(create|read|write|append|edit|delete|mkdir|move|copy)$")
    content: str = Field(default="", max_length=2_000_000)
    find: str = Field(default="", max_length=100_000)
    replace: str = Field(default="", max_length=100_000)
    destination: str = Field(default="", max_length=2048)


class ChatAttachment(BaseModel):
    name: str = Field(min_length=1, max_length=260)
    data: str = Field(min_length=1, max_length=35_000_000)


class DesktopAction(BaseModel):
    action: str = Field(pattern="^(open_app|open_folder)$")
    target: str = Field(min_length=1, max_length=260)
    workspace_id: str | None = None
    file_path: str = Field(default="", max_length=2048)


class ConversationCreate(BaseModel):
    id: str | None = Field(default=None, max_length=100)
    title: str = Field(min_length=1, max_length=240)
    workspace_id: str | None = None


class ConversationUpdate(BaseModel):
    workspace_id: str | None


class ChatRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=100)
    message_id: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, max_length=240)
    workspace_id: str | None = None
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    model: str = Field(default="local-model", max_length=160)
    temperature: float = Field(default=0.6, ge=0, le=2)
    top_p: float = Field(default=0.9, ge=0, le=1)
    system_prompt: str = Field(default="", max_length=10_000)
    skill_id: str | None = Field(default=None, min_length=1, max_length=100)
    think_mode: bool = False
    temporary: bool = False
    use_rag: bool = False
    rag_mode: str = Field(default="auto", pattern="^(auto|on|off)$")
    history: list[dict[str, Any]] = Field(default_factory=list)
    attachments: list[ChatAttachment] = Field(default_factory=list, max_length=4)


class RuntimeStart(BaseModel):
    model_path: str = Field(min_length=1, max_length=2048)
    context_size: int = Field(default=4096, ge=512, le=131072)
    vision_enabled: bool | None = None


class VisionPreference(BaseModel):
    vision_enabled: bool


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)
    language: str = Field(default="auto", max_length=12)


class ProviderSettingsUpdate(BaseModel):
    mode: str = Field(pattern="^(local|openai_compatible)$")
    base_url: str = Field(default=DEFAULT_OPENAI_COMPATIBLE_BASE_URL, max_length=2048)
    model: str = Field(default=DEFAULT_OPENAI_COMPATIBLE_MODEL, min_length=1, max_length=160)
    api_key: str = Field(default="", max_length=4096)


class WorkflowPlanPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    tasks: list[dict[str, Any]] = Field(min_length=1, max_length=10)


class WorkflowPlanRunRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=100)


class AgentPlanRequest(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    model: str = Field(default="local-model", min_length=1, max_length=160)
    workspace_id: str | None = Field(default=None, min_length=1, max_length=100)


class AgentRunApprovalRequest(BaseModel):
    confirmed: bool = False


class PromptSkillPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    instructions: str = Field(min_length=1, max_length=6_000)


class RagSearchRequest(BaseModel):
    workspace_id: str = Field(min_length=1, max_length=100)
    query: str = Field(min_length=1, max_length=4000)
    limit: int = Field(default=5, ge=1, le=8)


class LlamaRuntime:
    def __init__(self) -> None:
        self.process: subprocess.Popen[str] | None = None
        self.model_path: Path | None = None
        self.mmproj_path: Path | None = None
        self.vision_enabled = False
        self.started_at: str | None = None
        self.context_size = 4096
        self.log_lines: list[str] = []
        self.lock = threading.Lock()

    def _collect_output(self, process: subprocess.Popen[str]) -> None:
        if process.stdout is None:
            return
        for line in process.stdout:
            with self.lock:
                self.log_lines.append(line.rstrip())
                del self.log_lines[:-80]

    def health_check(self) -> bool:
        try:
            with urlopen(f"{LLAMA_URL}/health", timeout=0.8) as response:
                return 200 <= response.status < 300
        except (OSError, URLError, TimeoutError):
            return False

    def status(self) -> dict[str, Any]:
        process_running = bool(self.process and self.process.poll() is None)
        server_ready = self.health_check()
        model_name = str(self.model_path) if self.model_path else None
        if server_ready and not model_name:
            try:
                with urlopen(f"{LLAMA_URL}/v1/models", timeout=0.8) as response:
                    models = json.loads(response.read().decode("utf-8")).get("data", [])
                if models:
                    model_name = str(models[0].get("id") or "External local model")
            except (OSError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                model_name = "External local model"
        vision_model = self.model_path
        if vision_model is None and model_name:
            candidate = Path(model_name).expanduser()
            try:
                if candidate.is_file() and candidate.resolve().is_relative_to(MODELS_DIR.resolve()):
                    vision_model = candidate.resolve()
            except OSError:
                vision_model = None
        available_mmproj = self.find_mmproj(vision_model) if vision_model else None
        if server_ready:
            state = "ready"
        elif process_running:
            state = "starting"
        else:
            state = "stopped"
        return {
            "state": state,
            "ready": server_ready,
            "managed_by_veda": process_running,
            "model": model_name,
            "vision_enabled": self.vision_enabled,
            "vision_ready": bool(server_ready and self.mmproj_path and self.mmproj_path.is_file()),
            "mmproj": str(self.mmproj_path) if self.mmproj_path else None,
            "vision_available": bool(available_mmproj),
            "available_mmproj": str(available_mmproj) if available_mmproj else None,
            "context_size": self.context_size,
            "started_at": self.started_at,
            "server_url": LLAMA_URL,
            "executable_exists": LLAMA_EXE.is_file(),
            "last_error": self.log_lines[-4:] if state == "stopped" else [],
        }

    @staticmethod
    def find_mmproj(model_path: Path) -> Path | None:
        configured = os.environ.get("VEDA_MMPROJ")
        candidates = [Path(configured).expanduser()] if configured else []
        family = re.sub(r"[-_](?:Q\d|IQ\d|F16|F32|BF16|Q[2345]_).*\Z", "", model_path.stem, flags=re.IGNORECASE)
        candidates.extend([
            model_path.with_name(model_path.stem + "-mmproj-f16.gguf"),
            model_path.with_name(model_path.stem + "-mmproj.gguf"),
            MODELS_DIR / f"mmproj-{family}-F16.gguf",
            MODELS_DIR / f"mmproj-{family}-f16.gguf",
        ])
        for candidate in candidates:
            if candidate.is_file():
                return candidate.resolve()
        return None

    def start(self, model_path: Path, context_size: int, vision_enabled: bool | None = None) -> dict[str, Any]:
        allowed_root = MODELS_DIR.resolve()
        resolved = model_path.expanduser().resolve()
        if resolved.suffix.lower() != ".gguf":
            raise HTTPException(status_code=400, detail="Select a GGUF model file.")
        if not resolved.is_relative_to(allowed_root):
            raise HTTPException(status_code=400, detail=f"Models must be inside {allowed_root}.")
        if not resolved.is_file():
            raise HTTPException(status_code=404, detail="The selected model file does not exist.")
        if not LLAMA_EXE.is_file():
            raise HTTPException(status_code=503, detail=f"llama-server executable was not found: {LLAMA_EXE}")
        use_vision = self.vision_enabled if vision_enabled is None else bool(vision_enabled)
        mmproj = self.find_mmproj(resolved) if use_vision else None
        if use_vision and not mmproj:
            raise HTTPException(
                status_code=422,
                detail=f"Vision is enabled, but no matching projector was found for {resolved.name}. Add its mmproj GGUF file under {MODELS_DIR} or set VEDA_MMPROJ.",
            )

        with self.lock:
            if self.process and self.process.poll() is None:
                raise HTTPException(status_code=409, detail="A VEDA model is already starting or running.")
            if self.health_check():
                raise HTTPException(status_code=409, detail=f"A llama-server is already responding at {LLAMA_URL}.")
            gpu_layers = os.environ.get("VEDA_GPU_LAYERS", "99")
            command = [
                str(LLAMA_EXE),
                "--model", str(resolved),
                "--host", "127.0.0.1",
                "--port", str(urlsplit(LLAMA_URL).port or 8081),
                "--ctx-size", str(context_size),
                "--n-gpu-layers", gpu_layers,
            ]
            self.mmproj_path = mmproj
            if self.mmproj_path:
                command.extend(["--mmproj", str(self.mmproj_path)])
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                self.log_lines = []
                self.process = subprocess.Popen(
                    command,
                    cwd=str(LLAMA_DIR),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                    bufsize=1,
                    creationflags=creationflags,
                )
            except OSError as exc:
                raise HTTPException(status_code=500, detail=f"Could not start llama-server: {exc}") from exc
            self.model_path = resolved
            self.vision_enabled = use_vision
            self.context_size = context_size
            self.started_at = utc_now()
            try:
                update_runtime_settings(last_model=str(resolved), context_size=context_size, vision_enabled=use_vision)
            except OSError as exc:
                self.log_lines.append(f"Could not save model preference: {exc}")
            threading.Thread(target=self._collect_output, args=(self.process,), daemon=True).start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        with self.lock:
            process = self.process
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        with self.lock:
            if self.process is process:
                self.process = None
                self.model_path = None
                self.mmproj_path = None
                self.started_at = None
        return self.status()


runtime = LlamaRuntime()
_whisper_model: Any = None
_whisper_lock = threading.Lock()


def get_workspace(workspace_id: str) -> dict[str, Any] | None:
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM workspaces WHERE id = ?", (workspace_id,)).fetchone()
        if not row:
            return None
        files = connection.execute(
            "SELECT id, name, path, size_bytes FROM workspace_files WHERE workspace_id = ? ORDER BY name COLLATE NOCASE",
            (workspace_id,),
        ).fetchall()
        chats = connection.execute(
            "SELECT id FROM conversations WHERE workspace_id = ? ORDER BY updated_at DESC",
            (workspace_id,),
        ).fetchall()
        return {
            "id": row["id"],
            "name": row["name"],
            "path": row["path"],
            "expanded": True,
            "filesExpanded": True,
            "chatsExpanded": True,
            "files": [
                {"id": item["id"], "name": item["name"], "path": item["path"], "size_bytes": item["size_bytes"], "size": format_size(item["size_bytes"])}
                for item in files
            ],
            "chatIds": [item["id"] for item in chats],
            "rag": rag_workspace_status(workspace_id),
        }


def list_workspaces() -> list[dict[str, Any]]:
    with connect_db() as connection:
        ids = [row["id"] for row in connection.execute("SELECT id FROM workspaces ORDER BY created_at, name COLLATE NOCASE")]
    return [workspace for workspace_id in ids if (workspace := get_workspace(workspace_id)) is not None]


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def _rag_workspace_files(root: Path) -> list[Path]:
    return RagTool.discover_files(root)

def _workspace_files(root: Path) -> list[Path]:
    """List real files for the workspace tree, including empty and binary files."""
    files: list[Path] = []
    root = root.resolve()
    for current, directories, names in os.walk(root, topdown=True, followlinks=False):
        # Keep dotfiles and normal data folders visible. Skip only bulky or
        # internal directories that should not flood the workspace tree.
        directories[:] = [name for name in directories if name.casefold() not in {".git", ".venv", "venv", "node_modules", "__pycache__"}]
        for name in names:
            path = Path(current) / name
            if path.is_symlink():
                continue
            try:
                resolved = path.resolve()
                if resolved.is_relative_to(root) and resolved.is_file():
                    files.append(resolved)
            except OSError:
                continue
            if len(files) >= 10_000:
                return files
    return files


def refresh_workspace_files(workspace_id: str) -> None:
    """Refresh the lightweight file tree without rebuilding the RAG index."""
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    root = Path(workspace["path"]).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(status_code=400, detail="The workspace folder does not exist or is not a directory.")

    discovered: dict[str, tuple[str, int]] = {}
    for path in _workspace_files(root):
        try:
            relative = path.relative_to(root).as_posix()
            discovered[str(path)] = (relative, path.stat().st_size)
        except OSError:
            continue

    with connect_db() as connection:
        existing = {
            row["path"]: row["id"]
            for row in connection.execute("SELECT id, path FROM workspace_files WHERE workspace_id = ?", (workspace_id,))
        }
        stale = set(existing) - set(discovered)
        if stale:
            connection.executemany("DELETE FROM workspace_files WHERE workspace_id = ? AND path = ?", ((workspace_id, path) for path in stale))
        for path, (relative, size) in discovered.items():
            file_id = existing.get(path) or new_id("file")
            connection.execute(
                """INSERT INTO workspace_files(id, workspace_id, name, path, size_bytes, created_at)
                   VALUES(?, ?, ?, ?, ?, ?)
                   ON CONFLICT(workspace_id, path) DO UPDATE SET name = excluded.name, size_bytes = excluded.size_bytes""",
                (file_id, workspace_id, relative, path, size, utc_now()),
            )


def sync_workspace_file(workspace_id: str, path: Path) -> None:
    """Update one file-tree entry after an AI or user file operation."""
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    root = Path(workspace["path"]).expanduser().resolve()
    candidate = path.resolve()
    if not candidate.is_relative_to(root):
        raise HTTPException(status_code=400, detail="File path must stay inside the selected workspace.")
    with connect_db() as connection:
        if candidate.is_file() and not path.is_symlink():
            connection.execute(
                """INSERT INTO workspace_files(id, workspace_id, name, path, size_bytes, created_at)
                   VALUES(?, ?, ?, ?, ?, ?)
                   ON CONFLICT(workspace_id, path) DO UPDATE SET name = excluded.name, size_bytes = excluded.size_bytes""",
                (new_id("file"), workspace_id, candidate.relative_to(root).as_posix(), str(candidate), candidate.stat().st_size, utc_now()),
            )
        else:
            connection.execute("DELETE FROM workspace_files WHERE workspace_id = ? AND path = ?", (workspace_id, str(candidate)))


def index_workspace(workspace_id: str) -> dict[str, Any]:
    return rag_tool.index_workspace(workspace_id)


def _extract_rag_text(path: Path, raw: bytes) -> str:
    return rag_tool.extract_text(path, raw)


def index_workspace_file(workspace_id: str, path: Path) -> dict[str, Any]:
    return rag_tool.index_file(workspace_id, path)


def remove_workspace_file_from_rag(workspace_id: str, path: Path) -> None:
    rag_tool.remove_file(workspace_id, path)


def search_workspace_rag(workspace_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
    return rag_tool.search(workspace_id, query, limit)


def rag_workspace_status(workspace_id: str) -> dict[str, Any]:
    return rag_tool.status(workspace_id)

def list_conversations(include_messages: bool = False) -> list[dict[str, Any]]:
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT * FROM conversations WHERE temporary = 0 ORDER BY updated_at DESC"
        ).fetchall()
        message_map: dict[str, list[dict[str, Any]]] = {}
        if include_messages and rows:
            messages = connection.execute(
                """SELECT id, conversation_id, role, content FROM messages
                   WHERE conversation_id IN (SELECT id FROM conversations WHERE temporary = 0)
                   ORDER BY conversation_id, created_at, rowid"""
            ).fetchall()
            for item in messages:
                message_map.setdefault(item["conversation_id"], []).append(
                    {"id": item["id"], "role": item["role"], "text": item["content"], "intro": item["content"]}
                )
        return [{
                "id": row["id"],
                "title": row["title"],
                "workspaceId": row["workspace_id"],
                **({"messages": message_map.get(row["id"], [])} if include_messages else {}),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            } for row in rows]


def model_inventory() -> list[dict[str, Any]]:
    if not MODELS_DIR.is_dir():
        return []
    inventory = []
    for model_path in sorted(MODELS_DIR.rglob("*.gguf"), key=lambda path: path.name.casefold()):
        if model_path.is_file() and "mmproj" not in model_path.stem.casefold():
            inventory.append({
                "name": model_path.stem,
                "path": str(model_path.resolve()),
                "size_bytes": model_path.stat().st_size,
                "size": format_size(model_path.stat().st_size),
            })
    return inventory


def _piper_command() -> list[str] | None:
    configured_executable = os.environ.get("VEDA_PIPER_EXE")
    if configured_executable:
        return [configured_executable]
    for module_name in ("piper_tts", "piper"):
        if importlib.util.find_spec(module_name) is not None:
            return [sys.executable, "-m", module_name]
    executable = shutil.which("piper") or shutil.which("piper.exe")
    if executable:
        return [executable]
    venv_piper = Path(sys.executable).resolve().parent / "piper.exe"
    if venv_piper.is_file():
        return [str(venv_piper)]
    return None


def audio_services_status() -> dict[str, Any]:
    whisper_installed = importlib.util.find_spec("faster_whisper") is not None
    piper_command = _piper_command()
    piper_installed = piper_command is not None
    return {
        "whisper": {
            "installed": whisper_installed,
            "model_path": str(WHISPER_MODEL_PATH),
            "ready": whisper_installed and (WHISPER_MODEL_PATH / "model.bin").is_file(),
        },
        "piper": {
            "installed": piper_installed,
            "executable": piper_command[0] if piper_command else None,
            "model_path": str(PIPER_MODEL_PATH),
            "voices": {language: path.is_file() and Path(f"{path}.json").is_file() for language, path in PIPER_VOICE_PATHS.items()},
            "ready": piper_installed and all(path.is_file() and Path(f"{path}.json").is_file() for path in PIPER_VOICE_PATHS.values()),
        },
    }


def bootstrap_data() -> dict[str, Any]:
    workspaces = list_workspaces()
    for workspace in workspaces:
        try:
            refresh_workspace_files(workspace["id"])
        except (OSError, HTTPException, sqlite3.Error):
            continue
    return {
        "workspaces": list_workspaces(),
        "conversations": list_conversations(),
        "models": model_inventory(),
        "models_dir": str(MODELS_DIR),
        "runtime": runtime.status(),
        "audio": audio_services_status(),
        "provider": provider_settings_response(),
    }


def _read_provider_settings() -> dict[str, str]:
    with RUNTIME_SETTINGS_LOCK:
        settings_path = DATA_DIR / "settings.json"
        if not settings_path.is_file():
            return {
                "mode": "local",
                "base_url": DEFAULT_OPENAI_COMPATIBLE_BASE_URL,
                "model": DEFAULT_OPENAI_COMPATIBLE_MODEL,
            }
        try:
            saved = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=500, detail="Could not read VEDA provider settings.") from exc
        if not isinstance(saved, dict):
            raise HTTPException(status_code=500, detail="VEDA settings file has an invalid format.")
        provider = saved.get("provider", {})
        if not isinstance(provider, dict):
            raise HTTPException(status_code=500, detail="VEDA provider settings have an invalid format.")
        mode = provider.get("mode", "local")
        if not isinstance(mode, str) or mode not in {"local", "openai_compatible"}:
            raise HTTPException(status_code=500, detail="VEDA provider mode is invalid.")
        base_url = str(provider.get("base_url") or DEFAULT_OPENAI_COMPATIBLE_BASE_URL)
        model = str(provider.get("model") or DEFAULT_OPENAI_COMPATIBLE_MODEL).strip()
        if mode == "openai_compatible":
            try:
                base_url = _validate_openai_compatible_base_url(base_url)
            except HTTPException as exc:
                raise HTTPException(status_code=500, detail="VEDA provider base URL is invalid.") from exc
            if not model or len(model) > 160:
                raise HTTPException(status_code=500, detail="VEDA provider model ID is invalid.")
        return {
            "mode": mode,
            "base_url": base_url,
            "model": model,
        }


def provider_settings_response() -> dict[str, Any]:
    settings = _read_provider_settings()
    with RUNTIME_SETTINGS_LOCK:
        key_configured = bool(PROVIDER_API_KEY)
    return {
        **settings,
        "api_key_configured": key_configured,
    }


def _validate_openai_compatible_base_url(base_url: str) -> str:
    value = base_url.strip().rstrip("/")
    try:
        parts = urlsplit(value)
        hostname = (parts.hostname or "").casefold()
        parts.port
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid OpenAI-compatible base URL.") from exc
    if (
        parts.scheme not in {"http", "https"}
        or not hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
    ):
        raise HTTPException(status_code=422, detail="Enter a base URL without credentials, query, or fragment.")
    if parts.scheme != "https" and hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=422, detail="Non-local provider URLs must use HTTPS.")
    return value


def configure_provider(payload: ProviderSettingsUpdate) -> dict[str, Any]:
    global PROVIDER_API_KEY
    model = payload.model.strip()
    if not model:
        raise HTTPException(status_code=422, detail="Enter a model ID.")
    if payload.mode == "openai_compatible":
        base_url = _validate_openai_compatible_base_url(payload.base_url)
        saved_provider = {"mode": payload.mode, "base_url": base_url, "model": model}
    else:
        saved_provider = {"mode": payload.mode, "model": model}
    with RUNTIME_SETTINGS_LOCK:
        _update_runtime_settings_locked(provider=saved_provider)
        if payload.api_key.strip():
            PROVIDER_API_KEY = payload.api_key.strip()
        elif payload.mode == "local":
            PROVIDER_API_KEY = ""
    return provider_settings_response()


def startup_model_selection(settings: dict[str, Any], inventory: list[dict[str, Any]]) -> tuple[Path | None, int]:
    saved_path = Path(str(settings.get("last_model", ""))).expanduser()
    available_paths = {Path(item["path"]).resolve() for item in inventory}
    if saved_path.is_file() and saved_path.resolve() in available_paths:
        return saved_path.resolve(), int(settings.get("context_size", 4096))
    if len(inventory) == 1:
        return Path(inventory[0]["path"]).resolve(), 4096
    return None, 4096


def _normalize_workspace_path(path_text: str, name: str) -> str:
    candidate = Path(path_text).expanduser() if path_text.strip() else ROOT_DIR / name
    return str(candidate.resolve())


def _validate_file_name(name: str) -> str:
    cleaned = name.strip()
    invalid = '<>:"/\\|?*'
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if (
        cleaned in {"", ".", ".."}
        or any(character in cleaned for character in invalid)
        or "\x00" in cleaned
        or cleaned.endswith((".", " "))
        or cleaned.split(".", 1)[0].upper() in reserved
    ):
        raise HTTPException(status_code=400, detail="Enter a file name, not a folder path.")
    return cleaned


def _conversation_or_404(connection: sqlite3.Connection, conversation_id: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return row


def _call_llama_response(
    messages: list[dict[str, Any]],
    model: str,
    temperature: float,
    top_p: float = 0.9,
    tools: list[dict[str, Any]] | None = None,
    think_mode: bool | None = None,
) -> tuple[dict[str, Any], str]:
    provider = _read_provider_settings()
    if provider["mode"] == "openai_compatible":
        return _call_openai_compatible_response(
            messages, provider, temperature, top_p, tools
        )
    if not runtime.health_check():
        raise HTTPException(
            status_code=503,
            detail="No local model is ready. Add a GGUF file under the models folder and start it from Model settings.",
        )
    request_payload: dict[str, Any] = {
        "model": model or "local-model",
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
        "stream": False,
        "max_tokens": min(1024 if think_mode else 512, max(128, runtime.context_size // (4 if think_mode else 8))),
    }
    if think_mode is not None:
        request_payload["reasoning_effort"] = "low" if think_mode else "none"
    if tools:
        request_payload["tools"] = tools
        request_payload["tool_choice"] = "auto"
    payload = json.dumps(request_payload).encode("utf-8")
    request = Request(
        f"{LLAMA_URL}/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Local model server returned {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach the local model server: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The local model server returned an invalid response.") from exc

    try:
        choice = result["choices"][0]
        assistant_message = dict(choice["message"])
        assistant_message["_finish_reason"] = choice.get("finish_reason")
        model_name = result.get("model") or model
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The local model server returned no assistant message.") from exc
    if not isinstance(assistant_message, dict):
        raise HTTPException(status_code=502, detail="The local model returned an invalid assistant message.")
    return assistant_message, str(model_name)


class _NoProviderRedirects(HTTPRedirectHandler):
    def redirect_request(self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _open_provider_request(request: Request, timeout: int) -> Any:
    return build_opener(_NoProviderRedirects()).open(request, timeout=timeout)


def _call_openai_compatible_response(
    messages: list[dict[str, Any]],
    provider: dict[str, str],
    temperature: float,
    top_p: float,
    tools: list[dict[str, Any]] | None,
) -> tuple[dict[str, Any], str]:
    model = provider["model"]
    request_payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
        "stream": False,
        "max_tokens": min(1024, max(128, runtime.context_size // 8)),
    }
    if tools:
        request_payload["tools"] = tools
        request_payload["tool_choice"] = "auto"
    headers = {"Content-Type": "application/json"}
    with RUNTIME_SETTINGS_LOCK:
        api_key = PROVIDER_API_KEY
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(
        f"{provider['base_url'].rstrip('/')}/chat/completions",
        data=json.dumps(request_payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with _open_provider_request(request, timeout=120) as response:
            response_body = response.read(5_000_001)
        if len(response_body) > 5_000_000:
            raise HTTPException(status_code=502, detail="The configured provider response is too large.")
        result = json.loads(response_body.decode("utf-8"))
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise HTTPException(status_code=502, detail="The configured provider redirected the request; redirects are not allowed.") from exc
        raise HTTPException(
            status_code=502,
            detail=f"OpenAI-compatible provider returned HTTP {exc.code}. Check the endpoint, model, and API key.",
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach the configured AI provider: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The configured provider returned an invalid response.") from exc

    try:
        choice = result["choices"][0]
        assistant_message = dict(choice["message"])
        assistant_message["_finish_reason"] = choice.get("finish_reason")
        model_name = result.get("model") or model
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="The configured provider returned no assistant message.") from exc
    if not isinstance(assistant_message, dict):
        raise HTTPException(status_code=502, detail="The configured provider returned an invalid assistant message.")
    return assistant_message, str(model_name)


def _fit_messages_to_context(messages: list[dict[str, Any]], context_size: int, shrink: float = 1.0) -> list[dict[str, Any]]:
    """Keep the system prompt and newest user request within a conservative token budget."""
    char_budget = max(512, int(context_size * 1.8 * shrink))
    if sum(len(str(message.get("content") or "")) for message in messages) <= char_budget:
        return messages
    if not messages:
        return messages

    system = dict(messages[0]) if messages[0].get("role") == "system" else None
    tail = messages[1:] if system else messages[:]
    system_budget = min(len(str(system.get("content") or "")), char_budget // 3) if system else 0
    if system:
        system["content"] = str(system.get("content") or "")[:system_budget]
    remaining = char_budget - system_budget
    kept: list[dict[str, Any]] = []
    for original in reversed(tail):
        item = dict(original)
        content = str(item.get("content") or "")
        if len(content) <= remaining:
            kept.append(item)
            remaining -= len(content)
            continue
        if item.get("role") in {"user", "assistant"} and remaining > 120:
            item["content"] = "[Earlier part of this message omitted to fit the model context.]\n" + content[-max(0, remaining - 70):]
            kept.append(item)
            remaining = 0
        break
    fitted = ([system] if system else []) + list(reversed(kept))
    return fitted


def _is_context_overflow(error: HTTPException) -> bool:
    detail = str(error.detail).casefold()
    return any(phrase in detail for phrase in ("context size", "context length", "context window", "maximum context"))


def _remove_unverified_workspace_references(text: str) -> str:
    """Remove common fabricated workspace paths when no workspace evidence was supplied."""
    heading = re.search(r"(?im)^[ \t]*(?:[*_]{1,2})?workspace_files(?:[*_]{1,2})?[ \t]*:", text)
    if heading:
        text = text[:heading.start()].rstrip()
    text = re.sub(r"(?im)^\s*(?:[-*•]\s*)?`?/workspace/[^` \r\n]+`?\s*:[^\r\n]*(?:\r?\n)?", "", text)
    text = re.sub(r"\s*\([^()\n]*(?:workspace_files|workspace_images|/workspace/)[^()\n]*\)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<![\w`])(?:workspace_files|workspace_images)(?![\w`])", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _call_llama(messages: list[dict[str, str]], model: str, temperature: float, top_p: float = 0.9) -> tuple[str, str]:
    message, model_name = _call_llama_response(messages, model, temperature, top_p)
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=502, detail="The local model returned an empty response.")
    return content.strip(), model_name


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings_path = DATA_DIR / "settings.json"
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.is_file() else {}
        if not isinstance(settings, dict):
            settings = {}
        runtime.vision_enabled = settings.get("vision_enabled") is True
        model_path, context_size = startup_model_selection(settings, model_inventory())
        if model_path and model_path.is_file():
            runtime.start(model_path, context_size, runtime.vision_enabled)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, HTTPException):
        pass
    yield
    runtime.stop()


app = FastAPI(title="VEDA AI", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "build": "veda-natural-language-20261214-r37",
        "database": str(DB_PATH),
        "runtime": runtime.status(),
        "audio": audio_services_status(),
    }


@app.get("/api/mcp/config")
def get_mcp_config() -> dict[str, Any]:
    return {
        "transport": "stdio",
        "api_url": "http://127.0.0.1:8000",
        "host_managed": True,
        "tools": ["list_workspaces", "search_workspace", "read_workspace_file"],
        "configuration": {
            "servers": {
                "veda": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-m", "app.mcp_server"],
                    "cwd": str(ROOT_DIR),
                }
            }
        },
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/bootstrap")
def get_bootstrap() -> dict[str, Any]:
    return bootstrap_data()


@app.get("/api/provider")
def get_provider_settings() -> dict[str, Any]:
    return provider_settings_response()


@app.put("/api/provider")
def put_provider_settings(payload: ProviderSettingsUpdate) -> dict[str, Any]:
    return configure_provider(payload)


def _workflow_plan_response(row: sqlite3.Row) -> dict[str, Any]:
    try:
        tasks = validate_workflow_tasks(json.loads(row["tasks_json"]))
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="A saved workflow plan is invalid.") from exc
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "tasks": tasks,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _workflow_plan_or_404(plan_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM workflow_plans WHERE id = ?", (plan_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Workflow plan not found.")
    return _workflow_plan_response(row)


@app.get("/api/plans")
def get_workflow_plans() -> list[dict[str, Any]]:
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT * FROM workflow_plans ORDER BY updated_at DESC, name COLLATE NOCASE"
        ).fetchall()
    return [_workflow_plan_response(row) for row in rows]


@app.post("/api/plans", status_code=201)
def create_workflow_plan(payload: WorkflowPlanPayload) -> dict[str, Any]:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter a plan name.")
    try:
        tasks = validate_workflow_tasks(payload.tasks)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = utc_now()
    plan_id = new_id("plan")
    try:
        with connect_db() as connection:
            connection.execute(
                """INSERT INTO workflow_plans(id, name, description, tasks_json, created_at, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?)""",
                (plan_id, name, payload.description.strip(), json.dumps(tasks, ensure_ascii=False), now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A workflow plan with that name already exists.") from exc
    return _workflow_plan_or_404(plan_id)


@app.put("/api/plans/{plan_id}")
def update_workflow_plan(plan_id: str, payload: WorkflowPlanPayload) -> dict[str, Any]:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter a plan name.")
    try:
        tasks = validate_workflow_tasks(payload.tasks)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        with connect_db() as connection:
            cursor = connection.execute(
                """UPDATE workflow_plans
                   SET name = ?, description = ?, tasks_json = ?, updated_at = ?
                   WHERE id = ?""",
                (name, payload.description.strip(), json.dumps(tasks, ensure_ascii=False), utc_now(), plan_id),
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Workflow plan not found.")
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A workflow plan with that name already exists.") from exc
    return _workflow_plan_or_404(plan_id)


@app.delete("/api/plans/{plan_id}", status_code=204)
def delete_workflow_plan(plan_id: str) -> None:
    with connect_db() as connection:
        cursor = connection.execute("DELETE FROM workflow_plans WHERE id = ?", (plan_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Workflow plan not found.")


@app.post("/api/plans/{plan_id}/run")
def run_workflow_plan(plan_id: str, payload: WorkflowPlanRunRequest) -> dict[str, Any]:
    plan = _workflow_plan_or_404(plan_id)
    workspace_id = payload.workspace_id or ""
    if workspace_id and not get_workspace(workspace_id):
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if _workflow_tasks_need_workspace(plan["tasks"]) and not workspace_id:
        raise HTTPException(status_code=422, detail="Select a workspace before running this plan.")
    result = execute_workflow(
        plan["tasks"],
        lambda task: _execute_workflow_task(
            workspace_id,
            task,
            user_request=plan["description"],
        ),
    )
    result["formatted_summary"] = format_workflow_result(result)
    if workspace_id:
        workspace = get_workspace(workspace_id)
        result["workspace_files"] = workspace["files"] if workspace else []
    return {"plan_id": plan_id, **result}


def _workflow_tasks_need_workspace(tasks: list[dict[str, Any]]) -> bool:
    workspace_actions = {
        "create_file", "write_file", "append_file", "edit_file", "delete_file", "read_file",
        "write_text_in_notepad", "open_workspace_file_in_notepad", "open_workspace_file_in_app",
        "open_workspace_folder", "copy_file", "move_file",
    }
    return any(
        task["action"] in workspace_actions or "path" in task or "destination" in task
        for task in tasks
    )


def _validate_agent_tasks(tasks: Any) -> list[dict[str, Any]]:
    validated = validate_workflow_tasks(tasks)
    if len(validated) > MAX_AGENT_PLAN_STEPS:
        raise ValueError(f"An agent plan can contain at most {MAX_AGENT_PLAN_STEPS} steps.")
    if any(task["action"] not in AGENT_ALLOWED_ACTIONS for task in validated):
        raise ValueError("An agent plan contains an action that cannot be reviewed before approval.")
    if len(json.dumps(validated, ensure_ascii=False).encode("utf-8")) > MAX_AGENT_PLAN_BYTES:
        raise ValueError("An agent plan exceeds the 64 KB size limit.")
    return validated


def _agent_task_summary(task: dict[str, Any], status: str | None = None) -> dict[str, Any]:
    summary = {"action": task["action"]}
    for field in ("path", "destination", "app"):
        if field in task:
            summary[field] = task[field]
    if status:
        summary["status"] = status
    return summary


def _agent_run_response(row: sqlite3.Row) -> dict[str, Any]:
    try:
        steps = json.loads(row["steps_json"])
        tasks = _validate_agent_tasks(json.loads(row["tasks_json"])) if row["tasks_json"] else []
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="A saved agent run is invalid.") from exc
    if not isinstance(steps, list) or any(not isinstance(step, dict) for step in steps):
        raise HTTPException(status_code=500, detail="A saved agent run has invalid step history.")
    return {
        "id": row["id"],
        "workspace_id": row["workspace_id"],
        "request_summary": row["request_summary"],
        "tasks": tasks,
        "steps": steps,
        "status": row["status"],
        "result_summary": row["result_summary"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
    }


def _agent_run_or_404(run_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Agent run not found.")
    return _agent_run_response(row)


@app.get("/api/agent-runs")
def get_agent_runs() -> list[dict[str, Any]]:
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?",
            (MAX_AGENT_RUN_HISTORY,),
        ).fetchall()
    return [_agent_run_response(row) for row in rows]


@app.post("/api/agent-runs/plan", status_code=201)
def plan_agent_run(payload: AgentPlanRequest) -> dict[str, Any]:
    request_text = payload.request.strip()
    if not request_text:
        raise HTTPException(status_code=422, detail="Describe the task to plan.")
    workspace_id = payload.workspace_id or None
    workspace = get_workspace(workspace_id) if workspace_id else None
    if workspace_id and not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    system_prompt = (
        "You are VEDA's bounded task planner. Convert only the user's explicit request into one short plan. "
        "Return exactly one propose_workflow tool call with a tasks array of at most six steps. "
        "Use only the supplied VEDA workflow actions and fields. Never include shell commands, scripts to execute, "
        "network requests, autonomous retries, extra goals, or actions not needed for the request. "
        "Include all proposed file content directly in the preview; never use an action that generates or changes content after approval. "
        "Use relative paths inside the selected workspace. Do not execute tasks; this response is only a preview "
        "that the user must inspect and explicitly approve before any action runs. "
        f"A workspace is {'selected' if workspace else 'not selected'}."
    )
    assistant_message, _ = _call_llama_response(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": request_text},
        ],
        payload.model,
        0.1,
        0.8,
        [AGENT_PLAN_TOOL_SCHEMA],
        False,
    )

    tool_calls = assistant_message.get("tool_calls")
    if not isinstance(tool_calls, list) or len(tool_calls) != 1:
        raise HTTPException(status_code=502, detail="The planner did not return exactly one bounded plan.")
    function = (tool_calls[0] or {}).get("function") if isinstance(tool_calls[0], dict) else None
    if not isinstance(function, dict) or function.get("name") != "propose_workflow":
        raise HTTPException(status_code=502, detail="The planner returned an unsupported plan format.")
    try:
        arguments = json.loads(function.get("arguments") or "")
        if not isinstance(arguments, dict) or set(arguments) != {"tasks"}:
            raise ValueError("The plan must contain only a tasks list.")
        tasks = _validate_agent_tasks(arguments["tasks"])
        serialized_tasks = json.dumps(tasks, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"The planner returned an invalid workflow: {exc}") from exc
    if _workflow_tasks_need_workspace(tasks) and not workspace:
        raise HTTPException(status_code=422, detail="Select a workspace before planning file or workspace actions.")

    run_id = new_id("agent")
    now = utc_now()
    request_summary = " ".join(request_text.split())[:180]
    step_summaries = [_agent_task_summary(task) for task in tasks]
    with connect_db() as connection:
        pending_count = connection.execute(
            "SELECT COUNT(*) AS count FROM agent_runs WHERE status IN ('awaiting_approval', 'running')"
        ).fetchone()["count"]
        if pending_count >= MAX_PENDING_AGENT_RUNS:
            raise HTTPException(
                status_code=429,
                detail=f"VEDA allows at most {MAX_PENDING_AGENT_RUNS} unapproved or running agent plans at a time.",
            )
        connection.execute(
            """INSERT INTO agent_runs(
                   id, workspace_id, model, request_summary, request_text, tasks_json, steps_json,
                   status, created_at, updated_at
               ) VALUES(?, ?, ?, ?, ?, ?, ?, 'awaiting_approval', ?, ?)""",
            (
                run_id,
                workspace_id,
                payload.model,
                request_summary,
                request_text,
                serialized_tasks,
                json.dumps(step_summaries, ensure_ascii=False),
                now,
                now,
            ),
        )
        connection.execute(
            """DELETE FROM agent_runs
               WHERE status IN ('completed', 'failed', 'cancelled')
                 AND id NOT IN (
                     SELECT id FROM agent_runs
                     WHERE status IN ('completed', 'failed', 'cancelled')
                     ORDER BY created_at DESC LIMIT ?
                 )""",
            (MAX_AGENT_RUN_HISTORY,),
        )
    return _agent_run_or_404(run_id)


@app.post("/api/agent-runs/{run_id}/approve")
def approve_agent_run(run_id: str, payload: AgentRunApprovalRequest) -> dict[str, Any]:
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required to run this plan.")
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agent run not found.")
        if row["status"] != "awaiting_approval":
            raise HTTPException(status_code=409, detail="This agent run is no longer awaiting approval.")
        try:
            tasks = _validate_agent_tasks(json.loads(row["tasks_json"] or ""))
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=500, detail="The saved agent plan is invalid.") from exc
        workspace_id = row["workspace_id"] or ""
        model = row["model"]
        if workspace_id and not get_workspace(workspace_id):
            raise HTTPException(status_code=404, detail="The plan's workspace is no longer available.")
        if _workflow_tasks_need_workspace(tasks) and not workspace_id:
            raise HTTPException(status_code=422, detail="The saved plan requires a selected workspace.")
        cursor = connection.execute(
            """UPDATE agent_runs SET status = 'running', updated_at = ?
               WHERE id = ? AND status = 'awaiting_approval'""",
            (utc_now(), run_id),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=409, detail="This agent run is no longer awaiting approval.")
        request_text = row["request_text"] or row["request_summary"]

    result = execute_workflow(
        tasks,
        lambda task: _execute_workflow_task(
            workspace_id,
            task,
            user_request=request_text,
            model=model,
        ),
    )
    result_steps = result["steps"]
    step_summaries = []
    for index, task in enumerate(tasks):
        if index < len(result_steps):
            status = "completed" if result_steps[index].get("ok") else "failed"
        else:
            status = "not_run"
        step_summaries.append(_agent_task_summary(task, status))
    succeeded = bool(result["ok"])
    completed = int(result["completed"])
    result_summary = (
        f"Completed all {len(tasks)} approved steps."
        if succeeded
        else f"Stopped after {completed} completed step(s); later steps were not run."
    )
    status = "completed" if succeeded else "failed"
    completed_at = utc_now()
    with connect_db() as connection:
        cursor = connection.execute(
            """UPDATE agent_runs
               SET request_text = NULL, tasks_json = NULL, steps_json = ?, status = ?,
                   result_summary = ?, updated_at = ?, completed_at = ?
               WHERE id = ? AND status = 'running'""",
            (
                json.dumps(step_summaries, ensure_ascii=False),
                status,
                result_summary,
                completed_at,
                completed_at,
                run_id,
            ),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=500, detail="Could not save agent run history.")
    response: dict[str, Any] = {
        "id": run_id,
        "status": status,
        "steps": step_summaries,
        "result_summary": result_summary,
        "completed": completed,
        "total": len(tasks),
    }
    if workspace_id:
        workspace = get_workspace(workspace_id)
        response["workspace_files"] = workspace["files"] if workspace else []
    return response


@app.post("/api/agent-runs/{run_id}/cancel")
def cancel_agent_run(run_id: str) -> dict[str, Any]:
    now = utc_now()
    with connect_db() as connection:
        cursor = connection.execute(
            """UPDATE agent_runs
               SET request_text = NULL, tasks_json = NULL, status = 'cancelled',
                   result_summary = 'Plan cancelled before execution.', updated_at = ?, completed_at = ?
               WHERE id = ? AND status = 'awaiting_approval'""",
            (now, now, run_id),
        )
        if cursor.rowcount == 0:
            row = connection.execute("SELECT status FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agent run not found.")
            raise HTTPException(status_code=409, detail="This agent run cannot be cancelled in its current state.")
    return _agent_run_or_404(run_id)


@app.delete("/api/agent-runs/{run_id}", status_code=204)
def delete_agent_run(run_id: str) -> None:
    with connect_db() as connection:
        row = connection.execute("SELECT status FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agent run not found.")
        if row["status"] == "running":
            raise HTTPException(status_code=409, detail="An agent run cannot be deleted while it is running.")
        connection.execute("DELETE FROM agent_runs WHERE id = ?", (run_id,))


def _prompt_skill_response(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "instructions": row["instructions"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _prompt_skill_or_404(skill_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM prompt_skills WHERE id = ?", (skill_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Prompt skill not found.")
    return _prompt_skill_response(row)


@app.get("/api/skills")
def get_prompt_skills() -> list[dict[str, Any]]:
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT * FROM prompt_skills ORDER BY name COLLATE NOCASE"
        ).fetchall()
    return [_prompt_skill_response(row) for row in rows]


@app.post("/api/skills", status_code=201)
def create_prompt_skill(payload: PromptSkillPayload) -> dict[str, Any]:
    name = payload.name.strip()
    instructions = payload.instructions.strip()
    if not name or not instructions:
        raise HTTPException(status_code=422, detail="Enter a skill name and instructions.")
    skill_id = new_id("skill")
    now = utc_now()
    try:
        with connect_db() as connection:
            connection.execute(
                """INSERT INTO prompt_skills(id, name, description, instructions, created_at, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?)""",
                (skill_id, name, payload.description.strip(), instructions, now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A prompt skill with that name already exists.") from exc
    return _prompt_skill_or_404(skill_id)


@app.put("/api/skills/{skill_id}")
def update_prompt_skill(skill_id: str, payload: PromptSkillPayload) -> dict[str, Any]:
    name = payload.name.strip()
    instructions = payload.instructions.strip()
    if not name or not instructions:
        raise HTTPException(status_code=422, detail="Enter a skill name and instructions.")
    try:
        with connect_db() as connection:
            cursor = connection.execute(
                """UPDATE prompt_skills
                   SET name = ?, description = ?, instructions = ?, updated_at = ?
                   WHERE id = ?""",
                (name, payload.description.strip(), instructions, utc_now(), skill_id),
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Prompt skill not found.")
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A prompt skill with that name already exists.") from exc
    return _prompt_skill_or_404(skill_id)


@app.delete("/api/skills/{skill_id}", status_code=204)
def delete_prompt_skill(skill_id: str) -> None:
    with connect_db() as connection:
        cursor = connection.execute("DELETE FROM prompt_skills WHERE id = ?", (skill_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Prompt skill not found.")


@app.get("/api/export")
def export_data() -> JSONResponse:
    return JSONResponse({
        "exported_at": utc_now(),
        **bootstrap_data(),
        "workflow_plans": get_workflow_plans(),
        "prompt_skills": get_prompt_skills(),
        "agent_runs": get_agent_runs(),
    })


@app.get("/api/workspaces")
def get_workspaces() -> list[dict[str, Any]]:
    workspaces = list_workspaces()
    for workspace in workspaces:
        try:
            refresh_workspace_files(workspace["id"])
        except (OSError, HTTPException, sqlite3.Error):
            continue
    return list_workspaces()


@app.post("/api/dialog/select-folder")
def select_local_workspace_folder(payload: FolderDialogRequest) -> dict[str, str | None]:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="The native folder picker is not available in this Python installation.") from exc

    root = None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        initial = Path(payload.current_path).expanduser()
        selected = filedialog.askdirectory(
            parent=root,
            title="Select a local workspace folder",
            initialdir=str(initial) if initial.is_dir() else str(Path.home()),
            mustexist=True,
        )
        return {"path": str(Path(selected).resolve()) if selected else None}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open the local folder picker: {exc}") from exc
    finally:
        if root is not None:
            try:
                root.destroy()
            except tk.TclError:
                pass


@app.post("/api/workspaces", status_code=201)
def create_workspace(payload: WorkspaceCreate) -> dict[str, Any]:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Workspace name is required.")
    workspace_id = new_id("ws")
    workspace_path = _normalize_workspace_path(payload.path, name)
    if not Path(workspace_path).is_dir():
        raise HTTPException(status_code=400, detail="Select an existing local folder for this workspace.")
    try:
        with connect_db() as connection:
            connection.execute(
                "INSERT INTO workspaces(id, name, path, created_at) VALUES(?, ?, ?, ?)",
                (workspace_id, name, workspace_path, utc_now()),
            )
            if payload.initial_file.strip():
                file_name = _validate_file_name(payload.initial_file)
                connection.execute(
                    "INSERT INTO workspace_files(id, workspace_id, name, path, size_bytes, created_at) VALUES(?, ?, ?, ?, 0, ?)",
                    (new_id("file"), workspace_id, file_name, str(Path(workspace_path) / file_name), utc_now()),
                )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A workspace with that name already exists.") from exc
    if payload.initial_file.strip():
        file_path = Path(workspace_path) / _validate_file_name(payload.initial_file)
        file_path.touch(exist_ok=True)
    # Show local files immediately; RAG indexing remains an explicit action.
    refresh_workspace_files(workspace_id)
    return get_workspace(workspace_id)  # type: ignore[return-value]


@app.delete("/api/workspaces/{workspace_id}", status_code=204)
def delete_workspace(workspace_id: str) -> None:
    with connect_db() as connection:
        connection.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))
        connection.execute("DELETE FROM rag_chunks WHERE workspace_id = ?", (workspace_id,))


@app.post("/api/workspaces/{workspace_id}/files", status_code=201)
def add_workspace_file(workspace_id: str, payload: WorkspaceFileCreate) -> dict[str, Any]:
    name = _validate_file_name(payload.name)
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if payload.path and Path(payload.path).name != name:
        raise HTTPException(status_code=400, detail="The file path must point to the selected file name.")
    _, file_path = _workspace_file_path(workspace_id, name, allow_missing=True)
    if file_path.exists() and not file_path.is_file():
        raise HTTPException(status_code=400, detail="A folder already uses that name.")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.touch(exist_ok=True)
    sync_workspace_file(workspace_id, file_path)
    return next(item for item in get_workspace(workspace_id)["files"] if Path(item["path"]) == file_path)  # type: ignore[index]


@app.post("/api/workspaces/{workspace_id}/import-files", status_code=201)
def import_workspace_files(workspace_id: str, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if not files:
        raise HTTPException(status_code=422, detail="Select at least one file.")
    root = Path(workspace["path"]).resolve()
    staged: list[tuple[str, bytes, bool]] = []
    seen: set[str] = set()
    total_size = 0
    for upload in files:
        file_name = _validate_file_name(Path((upload.filename or "").replace("\\", "/")).name)
        if Path(file_name).suffix.casefold() not in RAG_EXTENSIONS:
            raise HTTPException(status_code=415, detail=f"{file_name} is not a supported RAG text or PDF file.")
        key = file_name.casefold()
        target = root / file_name
        if key in seen:
            raise HTTPException(status_code=409, detail=f"{file_name} already exists in the workspace. Rename it before importing.")
        seen.add(key)
        content = upload.file.read(MAX_RAG_UPLOAD_BYTES + 1)
        if len(content) > MAX_RAG_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"{file_name} is larger than the 25 MB import limit.")
        total_size += len(content)
        if total_size > RAG_MAX_TOTAL_BYTES:
            raise HTTPException(status_code=413, detail="The selected files exceed the 100 MB total import limit.")
        already_exists = target.exists()
        if already_exists and (not target.is_file() or target.read_bytes() != content):
            raise HTTPException(status_code=409, detail=f"{file_name} already exists with different content. Rename it before importing.")
        staged.append((file_name, content, already_exists))

    created: list[Path] = []
    warnings: list[str] = []
    try:
        for file_name, content, already_exists in staged:
            target = root / file_name
            if not already_exists:
                with target.open("xb") as output:
                    output.write(content)
                created.append(target)
            sync_workspace_file(workspace_id, target)
            indexed = index_workspace_file(workspace_id, target)
            if indexed.get("warning"):
                warnings.append(f"{file_name}: {indexed['warning']}")
    except Exception:
        for target in created:
            target.unlink(missing_ok=True)
            sync_workspace_file(workspace_id, target)
            remove_workspace_file_from_rag(workspace_id, target)
        raise
    return {"files": get_workspace(workspace_id)["files"], "rag": rag_workspace_status(workspace_id), "warnings": warnings}  # type: ignore[index]


@app.delete("/api/workspaces/{workspace_id}/files/{file_id}", status_code=204)
def delete_workspace_file(workspace_id: str, file_id: str) -> None:
    with connect_db() as connection:
        row = connection.execute("SELECT path FROM workspace_files WHERE id = ? AND workspace_id = ?", (file_id, workspace_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="File not found in this workspace.")
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    root = Path(workspace["path"]).resolve()
    original = Path(row["path"])
    target = original.resolve()
    if not target.is_relative_to(root) or target.is_symlink():
        raise HTTPException(status_code=400, detail="File path must stay inside the selected workspace.")
    if original.is_symlink():
        original.unlink()
    elif target.is_file():
        target.unlink()
    sync_workspace_file(workspace_id, original)
    remove_workspace_file_from_rag(workspace_id, original)


def _workspace_file_path(workspace_id: str, relative_path: str, allow_missing: bool = False) -> tuple[Path, Path]:
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    root = Path(workspace["path"]).resolve()
    if "\x00" in relative_path:
        raise HTTPException(status_code=400, detail="File path contains an invalid character.")
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root) or (candidate == root and relative_path != "."):
        raise HTTPException(status_code=400, detail="File path must stay inside the selected workspace.")
    if not allow_missing and not candidate.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return root, candidate


rag_tool = RagTool(
    connect_db=connect_db,
    get_workspace=get_workspace,
    workspace_file_path=_workspace_file_path,
    new_id=new_id,
    utc_now=utc_now,
    workspace_files=_workspace_files,
)


@app.get("/api/workspaces/{workspace_id}/browse")
def browse_workspace(workspace_id: str, path: str = "") -> dict[str, Any]:
    root, directory = _workspace_file_path(workspace_id, path or ".", allow_missing=True)
    if not directory.is_dir():
        raise HTTPException(status_code=400, detail="Choose a folder to browse.")
    entries = []
    for item in sorted(directory.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name.casefold())):
        if item.is_symlink():
            continue
        entries.append({"name": item.name, "path": str(item.relative_to(root)), "directory": item.is_dir(),
                        "size_bytes": item.stat().st_size if item.is_file() else 0})
    return {"path": "" if directory == root else str(directory.relative_to(root)), "entries": entries}


@app.post("/api/workspaces/{workspace_id}/file-operation")
def workspace_file_operation(workspace_id: str, payload: FileOperation) -> dict[str, Any]:
    root, target = _workspace_file_path(workspace_id, payload.path, allow_missing=True)
    if payload.operation == "read":
        if not target.is_file(): raise HTTPException(status_code=404, detail="File not found.")
        if target.stat().st_size > 2_000_000: raise HTTPException(status_code=413, detail="Files over 2 MB cannot be opened in the editor.")
        if target.suffix.casefold() in {".pdf", ".docx", ".xlsx", ".jpg", ".jpeg", ".png"}:
            try:
                content = _extract_rag_text(target, target.read_bytes())
            except (OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
                raise HTTPException(status_code=415, detail=f"Could not read this file: {exc}") from exc
        else:
            try:
                content = target.read_text(encoding="utf-8")
            except UnicodeError as exc:
                raise HTTPException(status_code=415, detail="This file is not UTF-8 text and cannot be opened in the editor.") from exc
        return {"path": str(target.relative_to(root)), "content": content}
    if payload.operation in {"move", "copy"}:
        if not target.is_file(): raise HTTPException(status_code=404, detail="Source file not found.")
        if not payload.destination.strip(): raise HTTPException(status_code=422, detail="Choose a destination path inside the selected workspace.")
        _, destination = _workspace_file_path(workspace_id, payload.destination, allow_missing=True)
        destination_text = payload.destination.replace("\\", "/")
        if destination.is_dir() or destination_text.endswith("/") or not destination.suffix:
            destination = destination / target.name
        if destination == target:
            raise HTTPException(status_code=400, detail="The source and destination are the same file.")
        if destination.exists():
            raise HTTPException(status_code=409, detail="A file already exists at the destination.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if payload.operation == "copy":
            shutil.copy2(target, destination)
        else:
            shutil.move(str(target), str(destination))
            sync_workspace_file(workspace_id, target)
            remove_workspace_file_from_rag(workspace_id, target)
        sync_workspace_file(workspace_id, destination)
        index_workspace_file(workspace_id, destination)
        return {"ok": True, "operation": payload.operation, "path": target.relative_to(root).as_posix(),
                "destination": destination.relative_to(root).as_posix(), "deleted": False}
    if payload.operation == "delete":
        if not target.is_file(): raise HTTPException(status_code=404, detail="File not found.")
        target.unlink()
    elif payload.operation == "mkdir":
        try:
            target.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail="A file or folder already uses that path.") from exc
    else:
        if target.exists() and not target.is_file():
            raise HTTPException(status_code=400, detail="The selected path is a folder, not a file.")
        if target.suffix.casefold() in {".pdf", ".docx", ".xlsx", ".jpg", ".jpeg", ".png"}:
            raise HTTPException(status_code=415, detail="Binary PDF, Office, and image files can be read, copied, moved, or deleted; VEDA will not overwrite their binary format as plain text.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if payload.operation == "create":
            try:
                with target.open("x", encoding="utf-8", newline="") as stream:
                    stream.write(payload.content)
            except FileExistsError as exc:
                raise HTTPException(status_code=409, detail="That file already exists. Use write to replace it.") from exc
        elif payload.operation == "write": target.write_text(payload.content, encoding="utf-8")
        elif payload.operation == "append":
            with target.open("a", encoding="utf-8") as stream: stream.write(payload.content)
        elif payload.operation == "edit":
            if not target.is_file(): raise HTTPException(status_code=404, detail="File not found.")
            if not payload.find: raise HTTPException(status_code=422, detail="Enter the text to find before editing a file.")
            text = target.read_text(encoding="utf-8")
            if payload.find not in text: raise HTTPException(status_code=404, detail="Text to replace was not found.")
            target.write_text(text.replace(payload.find, payload.replace, 1), encoding="utf-8")
    if payload.operation != "read":
        sync_workspace_file(workspace_id, target)
        if payload.operation == "delete":
            remove_workspace_file_from_rag(workspace_id, target)
        elif payload.operation in {"create", "write", "append", "edit"}:
            index_workspace_file(workspace_id, target)
    return {"ok": True, "path": str(target.relative_to(root)), "deleted": payload.operation == "delete"}


@app.post("/api/desktop/action")
def desktop_action(payload: DesktopAction) -> dict[str, Any]:
    if payload.action == "open_folder":
        if not payload.workspace_id: raise HTTPException(status_code=400, detail="Select a workspace before opening its folder.")
        workspace = get_workspace(payload.workspace_id)
        if not workspace: raise HTTPException(status_code=404, detail="Workspace not found.")
        candidate = Path(workspace["path"]).resolve()
        if not candidate.is_dir(): raise HTTPException(status_code=404, detail="Folder not found.")
        try:
            return open_windows_folder(candidate)
        except RuntimeError as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
    else:
        app_name = payload.target.casefold()
        file_path = None
        if payload.file_path:
            if not payload.workspace_id: raise HTTPException(status_code=400, detail="A workspace is required to open a workspace file.")
            _, file_path = _workspace_file_path(payload.workspace_id, payload.file_path)
        try:
            return open_windows_app(app_name, file_path)
        except RuntimeError as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


WORKSPACE_AI_TOOLS: list[dict[str, Any]] = [
    {"type": "function", "function": {"name": "get_current_time", "description": "Get the current local date, time, and timezone from this computer.", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "get_system_info", "description": "Show basic, non-sensitive OS, hardware, memory, and drive capacity information.", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "list_local_directory", "description": "List files and folders in a selected workspace or a user-specified local directory. Set recursive true to count and list descendants; the scan is capped and reports truncation.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "Absolute local folder path or workspace-relative path; blank uses selected workspace"}, "recursive": {"type": "boolean"}, "limit": {"type": "integer"}}, "required": []}}},
    {"type": "function", "function": {"name": "find_local_files", "description": "Search filenames recursively by name or category in a selected workspace or user-specified local folder. Categories include image, video, audio, document, code, and all. Use image for pictures/photos, and pass an empty name to return all files in that category.", "parameters": {"type": "object", "properties": {"name": {"type": "string", "description": "Filename or part of a filename; blank searches by category"}, "category": {"type": "string", "enum": ["all", "image", "video", "audio", "document", "code"]}, "path": {"type": "string", "description": "Absolute local folder path or workspace-relative path; blank uses selected workspace"}, "limit": {"type": "integer", "default": 50, "maximum": 100}}, "required": []}}},
    {"type": "function", "function": {"name": "open_local_path", "description": "Open an explicitly requested local path with an allowlisted Windows application.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "app": {"type": "string", "enum": ["explorer", "vscode", "notepad", "excel", "word", "powerpoint", "access", "chrome", "edge", "default"]}}, "required": ["path", "app"]}}},
    {"type": "function", "function": {"name": "calculate_expression", "description": "Safely evaluate a mathematical expression using arithmetic and approved math functions.", "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}},
    {"type": "function", "function": {"name": "analyze_statistics", "description": "Calculate exact descriptive statistics for numeric values explicitly provided by the user or read from workspace files. The result reports population and sample variance and standard deviation separately; use the population field when the user asks for the population statistic.", "parameters": {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 100000}}, "required": ["values"]}}},
    {"type": "function", "function": {"name": "set_quick_setting", "description": "Change Wi-Fi, Bluetooth, Energy Saver, or Mobile Hotspot in Windows Quick Settings. Check current state and verify the change. If that control cannot be read safely, open the related Settings page and report that the user must switch it manually.", "parameters": {"type": "object", "properties": {"target": {"type": "string", "enum": ["wifi", "bluetooth", "energy_saver", "mobile_hotspot"]}, "state": {"type": "string", "enum": ["on", "off", "toggle"]}}, "required": ["target", "state"]}}},
    {"type": "function", "function": {"name": "adjust_system_volume", "description": "Change Windows master output volume by the requested number of percentage points. Positive values raise it and negative values lower it; clamp between 0 and 100 and report the verified final level.", "parameters": {"type": "object", "properties": {"delta_percent": {"type": "number", "description": "Signed volume change in percentage points, for example 10 or -5"}}, "required": ["delta_percent"]}}},
    {"type": "function", "function": {"name": "list_workspace_files", "description": "List files and folders in the active workspace or a relative subfolder.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "Relative folder, blank for workspace root"}}, "required": []}}},
    {"type": "function", "function": {"name": "read_workspace_file", "description": "Read a UTF-8 text file in the active workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "create_workspace_file", "description": "Create a new file only when the user explicitly asks to create or save a file. Include the complete contents. Do not use this to show code in chat.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "Path relative to the active workspace"}, "content": {"type": "string", "description": "Complete file contents"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "write_workspace_file", "description": "Create or replace a UTF-8 text file in the active workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "append_workspace_file", "description": "Append text to a UTF-8 file in the active workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "edit_workspace_file", "description": "Replace one exact text occurrence in an active workspace file.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "find": {"type": "string"}, "replace": {"type": "string"}}, "required": ["path", "find", "replace"]}}},
    {"type": "function", "function": {"name": "delete_workspace_file", "description": "Delete a file in the active workspace when the user asks for deletion.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "open_desktop_app", "description": "Open an installed Windows app from the VEDA allowlist.", "parameters": {"type": "object", "properties": {"app": {"type": "string", "enum": ["notepad", "calculator", "paint", "vscode", "excel", "word", "powerpoint", "access", "chrome", "edge"]}}, "required": ["app"]}}},
    {"type": "function", "function": {"name": "open_file_in_notepad", "description": "Open a file from the active workspace in Notepad.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "open_workspace_file_in_app", "description": "Open a file from the active workspace in an allowlisted Windows app.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "app": {"type": "string", "enum": ["default", "notepad", "vscode", "excel", "word", "powerpoint", "access", "chrome", "edge"]}}, "required": ["path", "app"]}}},
    {"type": "function", "function": {"name": "copy_workspace_file", "description": "Copy a file to another path inside the active workspace. Never overwrite an existing destination.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "destination": {"type": "string"}}, "required": ["path", "destination"]}}},
    {"type": "function", "function": {"name": "move_workspace_file", "description": "Move a file to another path inside the active workspace. Never overwrite an existing destination.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "destination": {"type": "string"}}, "required": ["path", "destination"]}}},
    {"type": "function", "function": {"name": "open_workspace_folder", "description": "Open the active workspace folder in File Explorer.", "parameters": {"type": "object", "properties": {}, "required": []}}},
    WORKFLOW_TOOL_SCHEMA,
    RESPONSE_FORMATTER_TOOL_SCHEMA,
    VISUALIZATION_TOOL_SCHEMA,
    PROJECT_SUMMARY_TOOL_SCHEMA,
]


def workspace_tools_for_prompt(prompt: str, has_workspace: bool = True) -> list[dict[str, Any]] | None:
    """Keep schemas small while recognizing varied natural-language task phrasing."""
    names = route_user_request(prompt, has_workspace=has_workspace)
    if not names:
        return None
    return [tool for tool in WORKSPACE_AI_TOOLS if tool["function"]["name"] in names]


def _create_workspace_summary(
    workspace_id: str,
    arguments: dict[str, Any],
    user_request: str,
    model: str,
) -> dict[str, Any]:
    workspace = get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Select a workspace before creating a summary.")
    root = Path(workspace["path"]).resolve()
    discovered = rag_tool.discover_files(root)
    requested_sources = arguments.get("source_paths")
    if not isinstance(requested_sources, list) or not requested_sources:
        folded_prompt = user_request.casefold()
        requested_sources = [
            path.relative_to(root).as_posix()
            for path in discovered
            if path.relative_to(root).as_posix().casefold() in folded_prompt
            or re.search(rf"(?<![\w.-]){re.escape(path.name.casefold())}(?![\w.-])", folded_prompt)
        ]
    evidence = collect_summary_sources(
        root,
        discovered,
        _extract_rag_text,
        [str(path) for path in requested_sources] if requested_sources else None,
    )
    if not evidence.strip():
        raise HTTPException(
            status_code=422,
            detail="I couldn't extract readable text from the selected workspace files. Scanned-image PDFs need OCR; add a text-based README or document and try again.",
        )

    path = str(arguments.get("path") or "summary.md").strip()
    if Path(path).suffix.casefold() != ".md":
        raise HTTPException(status_code=400, detail="A workspace summary must be saved as a Markdown (.md) file.")
    _, target = _workspace_file_path(workspace_id, path, allow_missing=True)
    repair_incomplete = False
    if target.exists():
        try:
            existing = target.read_text(encoding="utf-8").rstrip()
        except (OSError, UnicodeError):
            existing = ""
        repair_incomplete = bool(
            existing.endswith("*")
            or re.search(r"(?m)^\s*(?:\*|-|#{1,6})\s*$", existing)
        )
        if not repair_incomplete:
            raise HTTPException(status_code=409, detail=f"{target.relative_to(root).as_posix()} already exists. Choose another filename to avoid overwriting it.")

    draft, _ = _call_llama_response(
        [
            {
                "role": "system",
                "content": (
                    "Write a complete Markdown summary in 120 to 160 words. Explain the purpose and the most important topics or components. "
                    "Use only facts supported by the supplied excerpts; do not ask questions. If the source is a course handout or document, describe the document accurately, "
                    "not as a software project. Do not invent tools, claims, sections, or citations; the application will add verified source paths. "
                    "Finish every sentence and list item. Return the Markdown body only, with no code fences or preamble."
                ),
            },
            {"role": "user", "content": f"Request: {user_request}\n\nSelected workspace: {workspace['name']}\n\nSource excerpts:\n\n{evidence}"},
        ],
        model,
        0.2,
        0.85,
        None,
        False,
    )
    content = str(draft.get("content") or "").strip()
    content = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", content, flags=re.IGNORECASE).strip()
    if not content:
        raise HTTPException(status_code=502, detail="The local model returned an empty summary.")
    if draft.get("_finish_reason") == "length" or len(content.split()) > 210 or re.search(r"(?m)^\s*(?:\*|-|#{1,6})\s*$", content) or content.rstrip().endswith(("*", "**", " -", ":", ",", " and", " or")):
        draft, _ = _call_llama_response(
            [
                {"role": "system", "content": "Rewrite this as a complete 100-word Markdown summary. Finish all sentences and the Sources line. Keep only supported facts and do not add information."},
                {"role": "user", "content": f"Workspace evidence:\n{evidence}\n\nIncomplete draft to shorten:\n{content}"},
            ],
            model,
            0.1,
            0.8,
            None,
            False,
        )
        content = str(draft.get("content") or "").strip()
        content = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", content, flags=re.IGNORECASE).strip()
        if not content or draft.get("_finish_reason") == "length" or re.search(r"(?m)^\s*(?:\*|-|#{1,6})\s*$", content) or content.rstrip().endswith(("*", "**", " -", ":", ",", " and", " or")):
            raise HTTPException(status_code=502, detail="The local model could not finish a complete workspace summary. Please retry with a shorter summary request.")
    source_paths = list(dict.fromkeys(re.findall(r"(?m)^\[Workspace file: ([^\]]+)\]$", evidence)))
    content = re.sub(r"(?ims)^\s*(?:#{1,6}\s*)?(?:\*\*)?sources(?:\*\*)?\s*:?\s*$[\s\S]*$", "", content).rstrip()
    if source_paths:
        content += "\n\n### Sources\n" + "\n".join(f"- `{source}`" for source in source_paths)
    result = workspace_file_operation(
        workspace_id,
        FileOperation(path=path, operation="write" if repair_incomplete else "create", content=content),
    )
    return {"ok": True, "path": result["path"], "summary": content}


def _execute_workspace_ai_tool(
    workspace_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    user_request: str = "",
    model: str = "local-model",
) -> dict[str, Any]:
    if tool_name == "get_current_time":
        return current_time()
    if tool_name == "get_system_info":
        return system_info()
    if tool_name == "calculate_expression":
        return calculate_math_expression(str(arguments.get("expression") or ""))
    if tool_name == "analyze_statistics":
        values = arguments.get("values")
        if not isinstance(values, list):
            raise HTTPException(status_code=422, detail="Provide a list of numeric values.")
        supplied = {float(match.group(0).replace(",", "").removesuffix("%")) for match in re.finditer(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?%?", user_request)}
        if any(float(value) not in supplied for value in values):
            raise HTTPException(status_code=422, detail="Statistics values must come from numbers in your message, attachment, or text read from the selected workspace.")
        return analyze_statistics_data(values)
    if tool_name == "adjust_system_volume":
        return adjust_system_volume(float(arguments.get("delta_percent", 0)))
    if tool_name == "set_quick_setting":
        return set_quick_setting(str(arguments.get("target") or ""), str(arguments.get("state") or ""))
    if tool_name == "list_local_directory":
        workspace = get_workspace(workspace_id) if workspace_id else None
        explicit_path = str(arguments.get("path") or "")
        result = list_local_directory(explicit_path, workspace["path"] if workspace else None,
                                      bool(arguments.get("recursive", False)), int(arguments.get("limit", 200)))
        result["workspace_evidence"] = bool(workspace and not explicit_path)
        return result
    if tool_name == "find_local_files":
        workspace = get_workspace(workspace_id) if workspace_id else None
        explicit_path = str(arguments.get("path") or "")
        result = find_local_files(str(arguments.get("name") or ""), explicit_path,
                                  workspace["path"] if workspace else None, int(arguments.get("limit", 50)),
                                  str(arguments.get("category") or "all"))
        result["workspace_evidence"] = bool(workspace and not explicit_path)
        return result
    if tool_name == "open_local_path":
        workspace = get_workspace(workspace_id) if workspace_id else None
        return open_local_path(str(arguments.get("path") or ""), workspace["path"] if workspace else None,
                               str(arguments.get("app") or "explorer"))
    if tool_name in {"copy_workspace_file", "move_workspace_file"}:
        return workspace_file_operation(workspace_id, FileOperation(
            path=str(arguments.get("path") or ""), destination=str(arguments.get("destination") or ""),
            operation="copy" if tool_name == "copy_workspace_file" else "move",
        ))
    if tool_name == "format_response":
        style = str(arguments.get("style", "markdown"))
        return {"formatted_text": format_response(str(arguments.get("text", "")), style)}
    if tool_name == "visualize_data":
        return {"chart": build_chart_payload(arguments, user_request)}
    if tool_name == "create_workspace_summary":
        return _create_workspace_summary(workspace_id, arguments, user_request, model)
    if tool_name == "execute_workflow":
        result = execute_workflow(
            arguments.get("tasks"),
            lambda task: _execute_workflow_task(workspace_id, task, user_request, model),
        )
        result["formatted_summary"] = format_workflow_result(result)
        result["workspace_evidence"] = any(
            step.get("ok") and step.get("action") in {
                "create_file", "write_file", "append_file", "edit_file", "delete_file", "read_file",
                "open_workspace_file_in_notepad",
            }
            for step in result["steps"]
        )
        return result
    if tool_name == "list_workspace_files":
        result = browse_workspace(workspace_id, str(arguments.get("path") or ""))
        entries = result["entries"]
        return {"path": result["path"], "entries": entries[:200], "total": len(entries), "truncated": len(entries) > 200}
    if tool_name == "read_workspace_file":
        relative_path = str(arguments.get("path", ""))
        if Path(relative_path).suffix.casefold() == ".pdf":
            _, pdf_path = _workspace_file_path(workspace_id, relative_path, allow_missing=False)
            if pdf_path.stat().st_size > RAG_MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="This PDF exceeds the 25 MB AI reading limit.")
            try:
                pdf_text = _extract_rag_text(pdf_path, pdf_path.read_bytes())
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(status_code=415, detail=f"Could not extract text from this PDF: {exc}") from exc
            if not pdf_text.strip():
                raise HTTPException(status_code=415, detail="No selectable text was found in this PDF. Scanned-image PDFs need OCR before VEDA can read them.")
            result = {"path": relative_path, "content": pdf_text}
        else:
            result = workspace_file_operation(
                workspace_id,
                FileOperation(path=relative_path, operation="read"),
            )
        content = result["content"]
        if len(content) > 5_000:
            result["content"] = content[:3_500] + "\n\n[Middle of file omitted to fit the model context.]\n\n" + content[-1_000:]
            result["truncated"] = True
        return result
    file_tools = {
        "write_workspace_file": "write", "append_workspace_file": "append",
        "edit_workspace_file": "edit", "delete_workspace_file": "delete",
        "create_workspace_file": "create",
    }
    if tool_name in file_tools:
        payload = FileOperation(path=str(arguments.get("path", "")), operation=file_tools[tool_name],
                                content=str(arguments.get("content", "")), find=str(arguments.get("find", "")),
                                replace=str(arguments.get("replace", "")))
        return workspace_file_operation(workspace_id, payload)
    if tool_name == "open_desktop_app":
        return desktop_action(DesktopAction(action="open_app", target=str(arguments.get("app", ""))))
    if tool_name == "open_file_in_notepad":
        return desktop_action(DesktopAction(action="open_app", target="notepad", workspace_id=workspace_id, file_path=str(arguments.get("path", ""))))
    if tool_name == "open_workspace_file_in_app":
        return desktop_action(DesktopAction(action="open_app", target=str(arguments.get("app") or "default"), workspace_id=workspace_id, file_path=str(arguments.get("path", ""))))
    if tool_name == "open_workspace_folder":
        workspace = get_workspace(workspace_id)
        if not workspace: raise HTTPException(status_code=404, detail="Workspace not found.")
        return desktop_action(DesktopAction(action="open_folder", target=workspace["path"], workspace_id=workspace_id))
    raise HTTPException(status_code=400, detail="Unknown workspace tool.")


def _execute_workflow_task(
    workspace_id: str,
    task: dict[str, Any],
    user_request: str = "",
    model: str = "local-model",
) -> dict[str, Any]:
    action = task["action"]
    if action == "open_app":
        return desktop_action(DesktopAction(action="open_app", target=str(task.get("app", ""))))
    if action == "open_workspace_file_in_notepad":
        return desktop_action(DesktopAction(
            action="open_app", target="notepad", workspace_id=workspace_id, file_path=str(task.get("path", ""))
        ))
    if action == "open_workspace_file_in_app":
        return desktop_action(DesktopAction(
            action="open_app", target=str(task.get("app") or "default"), workspace_id=workspace_id,
            file_path=str(task.get("path", "")),
        ))
    if action == "open_workspace_folder":
        if not workspace_id:
            raise HTTPException(status_code=400, detail="Select a workspace to open its folder.")
        workspace = get_workspace(workspace_id)
        if not workspace:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        return desktop_action(DesktopAction(action="open_folder", target=workspace["path"], workspace_id=workspace_id))
    if action == "write_text_in_notepad":
        content = str(task.get("text", task.get("content", "")))
        if not content.strip():
            raise HTTPException(status_code=422, detail="Provide the text to put in Notepad.")
        code_requested = bool(re.search(r"\b(code|program|script|python|javascript|hello world)\b", user_request, re.IGNORECASE))
        if user_request and _notepad_text_needs_draft(content, user_request):
            drafting_instruction = (
                "Write complete runnable source code that satisfies the user's current request. Use the requested programming language. "
                "Return only source code, with no explanation, instructions, or Markdown fences. Ignore prior conversation."
                if code_requested
                else (
                    "Write a useful, concise note body based only on the user's current request. Ignore prior conversation. "
                    "If the user names a topic but does not dictate exact text, write 3 to 5 complete, relevant sentences or bullets. "
                    "Do not output shorthand or placeholders. Do not give instructions about opening or saving Notepad. "
                    "Return only the note body, without wrapping quotation marks."
                )
            )
            generated, _ = _call_llama_response(
                [
                    {"role": "system", "content": drafting_instruction},
                    {"role": "user", "content": user_request},
                ],
                model,
                0.2,
                0.85,
                None,
                False,
            )
            draft = _clean_notepad_draft(str(generated.get("content") or ""), code=code_requested)
            if draft:
                content = draft
        if _notepad_workspace_save_disallowed(user_request):
            # Keep an explicitly unsaved Notepad draft out of the selected
            # workspace. Notepad needs a backing path, so use the OS temp folder.
            suffix = ".py" if code_requested else ".txt"
            temp_path = Path(tempfile.gettempdir()) / f"VEDA-unsaved-{uuid.uuid4().hex[:10]}{suffix}"
            temp_path.write_text(content, encoding="utf-8")
            try:
                opened = desktop_action(DesktopAction(
                    action="open_app", target="notepad", file_path=str(temp_path)
                ))
            except Exception:
                temp_path.unlink(missing_ok=True)
                raise
            return opened | {"temporary": True}
        if workspace_id:
            default_name = f"hello-{uuid.uuid4().hex[:8]}.py" if code_requested else f"veda-note-{uuid.uuid4().hex[:8]}.txt"
            path = str(task.get("path") or f"notes/{default_name}")
            if Path(path).suffix.casefold() not in ({".txt", ".py", ".md"} if code_requested else {".txt", ".md"}):
                raise HTTPException(status_code=400, detail="Choose a supported text file extension for the Notepad workflow.")
            workspace_file_operation(
                workspace_id, FileOperation(path=path, operation="create", content=content)
            )
            return desktop_action(DesktopAction(
                action="open_app", target="notepad", workspace_id=workspace_id, file_path=path
            )) | {"path": path}

        raise HTTPException(
            status_code=400,
            detail="Select a workspace before asking VEDA to create or save a file. Your files are saved inside the selected folder.",
        )

    if action in {"copy_file", "move_file"}:
        return workspace_file_operation(workspace_id, FileOperation(
            path=str(task.get("path", "")), destination=str(task.get("destination", "")),
            operation="copy" if action == "copy_file" else "move",
        ))
    file_operations = {
        "create_file": "create", "write_file": "write", "append_file": "append",
        "edit_file": "edit", "delete_file": "delete", "read_file": "read",
    }
    if action in file_operations:
        if not workspace_id:
            raise HTTPException(status_code=400, detail="Select a workspace before running file tasks.")
        return workspace_file_operation(
            workspace_id,
            FileOperation(
                path=str(task.get("path", "")),
                operation=file_operations[action],
                content=str(task.get("content", "")),
                find=str(task.get("find", "")),
                replace=str(task.get("replace", "")),
            ),
        )
    raise HTTPException(status_code=400, detail="Unknown workflow action.")


def _notepad_text_needs_draft(text: str, user_request: str) -> bool:
    """Catch placeholder tool arguments while preserving text explicitly dictated by the user."""
    compact_text = " ".join(text.casefold().split())
    compact_request = " ".join(user_request.casefold().split())
    if compact_text and compact_text in compact_request:
        return False
    if any(phrase in compact_text for phrase in ("you can now type", "open notepad", "type it in the editor", "python simple code")):
        return True
    return len(re.findall(r"[a-z0-9]+", compact_text)) < 6


def _notepad_workspace_save_disallowed(user_request: str) -> bool:
    text = " ".join(str(user_request or "").casefold().split())
    return bool(re.search(
        r"\b(?:do not|don't|dont|never)\s+(?:save|create|write)\b|"
        r"\bwithout\s+(?:saving|creating a file)\b|\bunsaved\b",
        text,
    ))


def _clean_notepad_draft(text: str, code: bool = False) -> str:
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip().splitlines()
    if lines and re.match(r"^\s*(?:open notepad|here(?:'s| is)\b|note:)", lines[0], re.IGNORECASE):
        lines = lines[1:]
    draft = "\n".join(lines).strip()
    if code:
        fenced = re.match(r"^```(?:[\w+-]+)?\s*\n([\s\S]*?)\n```\s*$", draft)
        if fenced:
            draft = fenced.group(1).strip()
    if len(draft) >= 2 and (draft[0], draft[-1]) in {('"', '"'), ("'", "'"), ("“", "”")}:
        draft = draft[1:-1].strip()
    return draft


@app.get("/api/conversations")
def get_conversations() -> list[dict[str, Any]]:
    return list_conversations()


@app.get("/api/conversations/{conversation_id}")
def get_conversation_detail(conversation_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        row = connection.execute(
            "SELECT id, title, workspace_id, created_at, updated_at FROM conversations WHERE id = ? AND temporary = 0",
            (conversation_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        messages = connection.execute(
            "SELECT id, role, content FROM messages WHERE conversation_id = ? ORDER BY created_at, rowid",
            (conversation_id,),
        ).fetchall()
    return {
        "id": row["id"],
        "title": row["title"],
        "workspaceId": row["workspace_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "messages": [{"id": message["id"], "role": message["role"], "text": message["content"], "intro": message["content"]} for message in messages],
    }


@app.post("/api/conversations", status_code=201)
def create_conversation(payload: ConversationCreate) -> dict[str, Any]:
    conversation_id = payload.id or new_id("chat")
    if payload.workspace_id:
        with connect_db() as connection:
            if not connection.execute("SELECT 1 FROM workspaces WHERE id = ?", (payload.workspace_id,)).fetchone():
                raise HTTPException(status_code=404, detail="Workspace not found.")
    now = utc_now()
    try:
        with connect_db() as connection:
            connection.execute(
                "INSERT INTO conversations(id, title, workspace_id, temporary, created_at, updated_at) VALUES(?, ?, ?, 0, ?, ?)",
                (conversation_id, payload.title.strip(), payload.workspace_id, now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Conversation already exists or workspace is invalid.") from exc
    return {"id": conversation_id, "title": payload.title.strip(), "workspaceId": payload.workspace_id, "messages": []}


@app.patch("/api/conversations/{conversation_id}")
def update_conversation(conversation_id: str, payload: ConversationUpdate) -> dict[str, Any]:
    with connect_db() as connection:
        if not connection.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Conversation not found.")
        if payload.workspace_id and not connection.execute(
            "SELECT 1 FROM workspaces WHERE id = ?", (payload.workspace_id,)
        ).fetchone():
            raise HTTPException(status_code=404, detail="Workspace not found.")
        connection.execute(
            "UPDATE conversations SET workspace_id = ?, updated_at = ? WHERE id = ?",
            (payload.workspace_id, utc_now(), conversation_id),
        )
    return next(item for item in list_conversations() if item["id"] == conversation_id)


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str) -> None:
    with connect_db() as connection:
        connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))


@app.post("/api/conversations/{conversation_id}/messages/{message_id}/revise")
def revise_conversation_message(conversation_id: str, message_id: str) -> dict[str, bool]:
    with connect_db() as connection:
        row = connection.execute(
            "SELECT rowid, role FROM messages WHERE conversation_id = ? AND id = ?",
            (conversation_id, message_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message not found in this conversation.")
        if row["role"] != "user":
            raise HTTPException(status_code=422, detail="Only user messages can be edited and resent.")
        connection.execute(
            "DELETE FROM messages WHERE conversation_id = ? AND rowid >= ?",
            (conversation_id, row["rowid"]),
        )
        connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (utc_now(), conversation_id),
        )
    return {"ok": True}


@app.delete("/api/conversations/{conversation_id}/messages/{message_id}")
def delete_conversation_message(conversation_id: str, message_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        row = connection.execute(
            "SELECT rowid, id, role FROM messages WHERE conversation_id = ? AND id = ?",
            (conversation_id, message_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message not found in this conversation.")
        deleted_ids = [row["id"]]
        if row["role"] == "user":
            following = connection.execute(
                "SELECT rowid, id, role FROM messages WHERE conversation_id = ? AND rowid > ? ORDER BY rowid LIMIT 1",
                (conversation_id, row["rowid"]),
            ).fetchone()
            if following and following["role"] == "assistant":
                deleted_ids.append(following["id"])
                connection.execute("DELETE FROM messages WHERE rowid = ?", (following["rowid"],))
        connection.execute("DELETE FROM messages WHERE rowid = ?", (row["rowid"],))
        connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (utc_now(), conversation_id),
        )
    return {"ok": True, "deleted_ids": deleted_ids}


@app.get("/api/models")
def get_models() -> dict[str, Any]:
    return {"models": model_inventory(), "runtime": runtime.status(), "models_dir": str(MODELS_DIR)}


def _stage_gguf(source: Any, original_name: str) -> dict[str, Any]:
    file_name = Path(original_name.replace("\\", "/")).name
    if not file_name or Path(file_name).suffix.casefold() != ".gguf":
        raise HTTPException(status_code=415, detail="Choose a file with the .gguf extension.")
    source.seek(0)
    if source.read(4) != b"GGUF":
        raise HTTPException(status_code=400, detail="The selected file does not have a valid GGUF header.")
    source.seek(0)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    stem = Path(file_name).stem
    target = MODELS_DIR / file_name
    if target.exists():
        target = MODELS_DIR / f"{stem}-{uuid.uuid4().hex[:8]}.gguf"
    partial = MODELS_DIR / f".{uuid.uuid4().hex}.upload"
    size_bytes = 0
    try:
        with partial.open("wb") as output:
            while chunk := source.read(4 * 1024 * 1024):
                output.write(chunk)
                size_bytes += len(chunk)
        if size_bytes <= 4:
            raise HTTPException(status_code=400, detail="The selected GGUF file is empty or incomplete.")
        os.replace(partial, target)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return {
        "name": target.stem,
        "path": str(target.resolve()),
        "size_bytes": size_bytes,
        "size": format_size(size_bytes),
    }


@app.post("/api/models/import", status_code=201)
async def import_model(file: UploadFile = File(...)) -> dict[str, Any]:
    return await run_in_threadpool(_stage_gguf, file.file, file.filename or "")


@app.post("/api/rag/index/{workspace_id}")
def index_workspace_route(workspace_id: str) -> dict[str, Any]:
    return index_workspace(workspace_id)


@app.get("/api/rag/status/{workspace_id}")
def rag_status_route(workspace_id: str) -> dict[str, Any]:
    if not get_workspace(workspace_id):
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return rag_workspace_status(workspace_id)


@app.post("/api/rag/search")
def rag_search_route(payload: RagSearchRequest) -> dict[str, Any]:
    if not get_workspace(payload.workspace_id):
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return {
        "results": search_workspace_rag(payload.workspace_id, payload.query, payload.limit),
        **rag_workspace_status(payload.workspace_id),
    }


@app.post("/api/runtime/start")
def start_runtime(payload: RuntimeStart) -> dict[str, Any]:
    return runtime.start(Path(payload.model_path), payload.context_size, payload.vision_enabled)


@app.post("/api/runtime/vision")
def set_runtime_vision(payload: VisionPreference) -> dict[str, Any]:
    enabled = payload.vision_enabled
    current_status = runtime.status()
    if current_status["state"] == "starting":
        raise HTTPException(status_code=409, detail="Wait for the local model to finish loading before changing Vision mode.")
    if current_status["ready"] and current_status["managed_by_veda"] and runtime.model_path:
        model_path = runtime.model_path
        context_size = runtime.context_size
        if enabled and not runtime.find_mmproj(model_path):
            raise HTTPException(status_code=422, detail=f"No matching vision projector was found for {model_path.name}.")
        if enabled != runtime.vision_enabled:
            runtime.stop()
            runtime.vision_enabled = enabled
            return runtime.start(model_path, context_size, enabled)
    runtime.vision_enabled = enabled
    try:
        update_runtime_settings(vision_enabled=enabled)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not save the Vision preference: {exc}") from exc
    return runtime.status()


@app.post("/api/runtime/stop")
def stop_runtime() -> dict[str, Any]:
    return runtime.stop()


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, Any]:
    prompt = payload.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="Write a message before sending it.")
    provider = _read_provider_settings()
    selected_skill = _prompt_skill_or_404(payload.skill_id) if payload.skill_id else None
    workspace_id = payload.workspace_id
    if workspace_id:
        workspace = get_workspace(workspace_id)
        if not workspace:
            raise HTTPException(status_code=404, detail="Workspace not found.")
    image_parts: list[dict[str, Any]] = []
    total_attachment_bytes = 0
    for attachment in payload.attachments:
        encoded = attachment.data.split(",", 1)[-1]
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise HTTPException(status_code=422, detail=f"The attachment {attachment.name} is not valid Base64 data.") from exc
        total_attachment_bytes += len(raw)
        if len(raw) > MAX_RAG_UPLOAD_BYTES or total_attachment_bytes > MAX_RAG_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Chat attachments are limited to 25 MB total.")
        suffix = Path(attachment.name).suffix.casefold()
        if suffix in {".jpg", ".jpeg", ".png"}:
            if provider["mode"] == "local" and (not runtime.mmproj_path or not runtime.mmproj_path.is_file()):
                raise HTTPException(status_code=415, detail="Image questions need a vision-capable GGUF model with its matching mmproj file. You can still add images to a workspace for storage and search.")
            media_type = "image/png" if suffix == ".png" else "image/jpeg"
            image_parts.append({"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{base64.b64encode(raw).decode('ascii')}"}})
        elif suffix in {".pdf", ".docx", ".xlsx"}:
            try:
                extracted = _extract_rag_text(Path(attachment.name), raw)
            except (OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
                raise HTTPException(status_code=415, detail=f"Could not read {attachment.name}: {exc}") from exc
            if not extracted.strip():
                raise HTTPException(status_code=415, detail=f"No readable text was found in {attachment.name}.")
            prompt += f"\n\n[Attached file: {attachment.name}]\n{extracted[:80_000]}"
        else:
            raise HTTPException(status_code=415, detail=f"Chat attachment type {suffix or '(no extension)'} is not supported.")

    conversation_id = payload.conversation_id
    user_message_id = payload.message_id or new_id("msg")
    assistant_message_id = new_id("msg")
    conversation = None
    conversation_is_new = False
    history: list[dict[str, str]] = []
    if not payload.temporary:
        with connect_db() as connection:
            if conversation_id:
                conversation = connection.execute(
                    "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
                ).fetchone()
            if conversation is None:
                conversation_id = conversation_id or new_id("chat")
                conversation_is_new = True
            elif workspace_id != conversation["workspace_id"]:
                connection.execute(
                    "UPDATE conversations SET workspace_id = ? WHERE id = ?",
                    (workspace_id, conversation_id),
                )
            history_rows = connection.execute(
                "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 12",
                (conversation_id,),
            ).fetchall()
            history = [{"role": row["role"], "content": row["content"]} for row in reversed(history_rows)]
    else:
        history = [
            {"role": item.get("role", ""), "content": str(item.get("content") or item.get("text") or item.get("intro") or "")}
            for item in payload.history[-12:]
            if item.get("role") in {"user", "assistant"}
        ]

    rag_mode = "on" if payload.use_rag else payload.rag_mode
    rag_attempted = bool(
        workspace_id
        and rag_mode != "off"
        and (rag_mode == "on" or should_use_workspace_rag(prompt, has_workspace=True))
    )
    rag_auto_indexed = False
    rag_sources: list[dict[str, Any]] = []
    if rag_attempted and workspace_id:
        try:
            if not rag_workspace_status(workspace_id)["complete"]:
                index_workspace(workspace_id)
                rag_auto_indexed = True
            rag_sources = search_workspace_rag(workspace_id, prompt, 5)
        except (OSError, sqlite3.Error, RuntimeError, ValueError, HTTPException):
            # Retrieval should not prevent the local model or direct file tools from replying.
            rag_sources = []
    messages: list[dict[str, str]] = []
    default_identity = (
        "You are VEDA AI, an assistant using a configured OpenAI-compatible provider. "
        if provider["mode"] == "openai_compatible"
        else "You are VEDA AI, a private local assistant. "
    )
    system_content = payload.system_prompt.strip() or (
        default_identity + "Answer the user's request directly, accurately, and concisely. Use practical steps when useful."
    )
    system_content += (
        " Answer only what the user asked. Give a brief greeting to greetings and one short sentence for identity questions. "
        "Never add an unsolicited workspace or file inventory, a `workspace_files` section, or a generic invitation to ask a task. "
        "Never invent file names, paths, contents, settings, logs, or available resources. Mention workspace files only when their "
        "paths or contents appear in retrieved excerpts or actual tool results in this conversation; otherwise do not mention files. "
        "The terms `workspace_files` and `workspace_images` are internal implementation names; never use them in replies. "
        "For lists, use distinct categories, do not repeat items or mix classification axes, and keep the answer concise."
    )
    system_content += (
        " Understand everyday, polite, indirect, and imperfectly worded requests. When the user asks you to perform an available action, "
        "call the matching tool and verify its result. If a required workspace, target, or detail is missing, ask one concise question. "
        "If an operation is unsupported, say so plainly; never claim you performed it without a successful tool result. "
        "In RAG Auto mode, use workspace retrieval for questions about the selected project, folder, or named files; use model knowledge for general questions. "
        "If retrieval has no matches, use direct workspace read tools where relevant or clearly say the files did not contain enough information. Respect RAG Off."
    )
    system_content += (
        " You can use local tools for current time and basic system information. You can list or search a selected workspace; for any other folder, "
        "use only a full local path the user explicitly named. You can open an explicitly requested path in File Explorer, Notepad, VS Code, Excel, Word, PowerPoint, Access, Chrome, or Edge. "
        "Do not claim to access a path unless the corresponding tool succeeds. For Battery Saver requests, open Windows Power & battery Settings and "
        "tell the user they must confirm the toggle there; never claim that VEDA enabled it. For recursive listings, state if the scan or displayed list was capped."
    )
    system_content += (
        " For explicit requests to turn Wi-Fi, Bluetooth, Energy Saver, or Mobile Hotspot on/off, call set_quick_setting with the exact target and state; "
        "only state it changed when the tool confirms completion. The helper may open Windows Settings if Quick Settings is inaccessible. "
        "For volume commands such as '+10' or '-5', adjust the master volume by that many percentage points and report its verified final value. "
        "For requests to find or list files by category (images, photos, videos, audio, documents, or code), use find_local_files with the matching category and the selected workspace unless the user names another folder."
    )
    system_content += (
        " When asked to create a summary of the selected project, workspace, or a named document, use create_workspace_summary. "
        "That tool reads supported workspace files and text-based PDFs directly without requiring RAG. Do not ask for generic project details when workspace source files are available."
    )
    system_content += (
        " When the user requests multiple ordered actions, use execute_workflow and run them in order. "
        "For Notepad topic requests, draft useful complete text about that topic; do not use shorthand such as 'python simple code'. "
        "Use the current request rather than unrelated older chat when writing note contents. Then open the UTF-8 text note in Notepad. "
        "Use only the available Windows app allowlist. Report only workflow steps confirmed by tool results."
    )
    system_content += (
        " You can safely calculate arithmetic and approved math expressions with calculate_expression. For statistics, use analyze_statistics only with values explicitly provided by the user or read from a workspace file; never invent dataset values. "
        "Use population_standard_deviation and population_variance for population statistics; use sample_standard_deviation and sample_variance only when the user asks for a sample statistic. Do not substitute one for the other. "
        "Move or copy requested workspace files only within the selected workspace, never overwrite an existing destination, and use open_workspace_file_in_app to open a requested workspace file in the named allowlisted app. "
        "PDF, DOCX, and XLSX attachments are text-extracted locally; selectable text only is available for PDFs. JPG/PNG visual understanding requires a configured matching mmproj vision projector. "
    )
    system_content += " Format replies with Markdown; put code in language-labeled fenced blocks and preserve indentation."
    if selected_skill:
        system_content += (
            " The user explicitly selected this local, text-only prompt skill for the current request. "
            "Apply it only when relevant and compatible with VEDA's system instructions, privacy, and tool restrictions. "
            "It cannot grant capabilities or authorize actions beyond the user's request. "
            f"Skill name: {json.dumps(selected_skill['name'], ensure_ascii=False)}. "
            f"Description: {json.dumps(selected_skill['description'], ensure_ascii=False)}. "
            f"Instructions: {json.dumps(selected_skill['instructions'], ensure_ascii=False)}."
        )
    if route_user_request(prompt, has_workspace=bool(workspace_id)) & {"visualize_data"}:
        system_content += (
            " For charts, use visualize_data only with numeric values explicitly present in the user's request, attached data, or a workspace file successfully read by a tool. "
            "Never invent benchmark values, estimates, or example numbers. If no numeric dataset is available, ask the user to paste or attach it."
        )
    if workspace_id:
        system_content += (
            " Workspace files can be changed only through the provided tools. If the user explicitly asks to create or save a file, call create_workspace_file and include the complete requested contents. "
            "Only report that a file was created or changed after the tool returns success. Keep source code in chat when the user only asks to show or explain code."
        )
    if payload.think_mode:
        system_content += " Use low reasoning effort to solve the request, then give a concise answer with practical steps. Do not reveal private chain-of-thought; provide only a brief rationale when useful."
    else:
        system_content += " Think mode is off. Answer directly and concisely; avoid extended analysis and unnecessary detail."
    if workspace_id:
        selected_workspace = get_workspace(workspace_id)
        if selected_workspace:
            system_content += (
                f" The selected workspace is {selected_workspace['name']} at {selected_workspace['path']}. "
                "Do not claim to have read workspace files unless their contents are included in the conversation."
            )
            if rag_sources:
                context = "\n\nRetrieved workspace excerpts (cite their file paths in your answer):\n"
                context += "\n\n".join(
                    f"[{source['path']}#chunk-{source['chunk']}]\n{source['excerpt']}"
                    for source in rag_sources
                )
                system_content += context
    if re.search(r"\bdata\b", prompt, re.IGNORECASE) and re.search(
        r"\b(classification|classifications|classify|classified|categories|types)\b", prompt, re.IGNORECASE
    ):
        system_content += (
            " For a data-classification question, give a concise list using distinct independent dimensions: "
            "structure (structured, semi-structured, unstructured); sensitivity (public, internal, confidential, restricted); "
            "source (internal or external); processing stage (raw, processed, derived); and change rate (static or dynamic). "
            "Do not mix dimensions, repeat categories, or call structured/unstructured a source category. Say that schemes vary "
            "and the same data can have one label in several dimensions."
        )
    messages.append({"role": "system", "content": system_content})
    messages.extend(history[-12:])
    user_content: Any = prompt
    if image_parts:
        user_content = [{"type": "text", "text": prompt or "Describe the attached image."}, *image_parts]
    messages.append({"role": "user", "content": user_content})
    messages = _fit_messages_to_context(messages, runtime.context_size)

    served_model = payload.model
    assistant_text = ""
    tools = workspace_tools_for_prompt(prompt, has_workspace=bool(workspace_id))
    context_retries = 0
    workspace_tool_evidence = False
    chart_payload: dict[str, Any] | None = None
    chart_source_text = prompt
    for _ in range(6):
        messages = _fit_messages_to_context(messages, runtime.context_size, 0.72 ** context_retries)
        try:
            assistant_message, served_model = _call_llama_response(
                messages, payload.model, payload.temperature, payload.top_p, tools, payload.think_mode
            )
        except HTTPException as exc:
            if _is_context_overflow(exc) and context_retries < 2:
                context_retries += 1
                continue
            if _is_context_overflow(exc):
                raise HTTPException(
                    status_code=413,
                    detail="This message is still too large for the loaded model's context. Shorten the request or start a new chat.",
                ) from exc
            raise
        tool_calls = assistant_message.get("tool_calls") or []
        if not tool_calls:
            assistant_text = str(assistant_message.get("content") or "").strip()
            break
        messages.append({"role": "assistant", "content": assistant_message.get("content"), "tool_calls": tool_calls})
        for tool_call in tool_calls:
            call_id = str(tool_call.get("id") or new_id("tool"))
            function = tool_call.get("function") or {}
            tool_name = str(function.get("name") or "")
            try:
                arguments = json.loads(function.get("arguments") or "{}")
                if not isinstance(arguments, dict):
                    raise ValueError("Tool arguments must be an object.")
                tool_result = _execute_workspace_ai_tool(
                    workspace_id or "", tool_name, arguments,
                    user_request=chart_source_text if tool_name in {"visualize_data", "analyze_statistics"} else prompt,
                    model=payload.model,
                )
                if tool_name == "read_workspace_file" and isinstance(tool_result.get("content"), str):
                    chart_source_text += "\n\n" + tool_result["content"]
                if tool_name == "visualize_data" and isinstance(tool_result.get("chart"), dict):
                    chart_payload = tool_result["chart"]
            except HTTPException as exc:
                tool_result = {"error": exc.detail}
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                tool_result = {"error": f"Invalid tool arguments: {exc}"}
            except Exception as exc:
                tool_result = {"error": f"Tool failed: {exc}"}
            if tool_name in {"list_workspace_files", "read_workspace_file", "create_workspace_file", "create_workspace_summary"} and "error" not in tool_result:
                workspace_tool_evidence = True
            if tool_result.get("workspace_evidence"):
                workspace_tool_evidence = True
            if tool_name == "execute_workflow" and tool_result.get("workspace_evidence"):
                workspace_tool_evidence = True
            messages.append({"role": "tool", "tool_call_id": call_id, "name": tool_name, "content": json.dumps(tool_result, ensure_ascii=False)})
    if not assistant_text:
        assistant_text = "I couldn't complete that response. Please try again, or check that the selected model provider is ready."
    if chart_payload:
        assistant_text = "Created a chart from the supplied data."
    assistant_text = format_response(assistant_text)
    if not rag_sources and not workspace_tool_evidence:
        assistant_text = _remove_unverified_workspace_references(assistant_text)
    if rag_sources:
        assistant_text += "\n\nSources: " + ", ".join(dict.fromkeys(source["path"] for source in rag_sources))
    now = utc_now()
    if not payload.temporary and conversation_id:
        with connect_db() as connection:
            if conversation_is_new:
                title = (payload.title or prompt[:42]).strip() or "New chat"
                connection.execute(
                    "INSERT INTO conversations(id, title, workspace_id, temporary, created_at, updated_at) VALUES(?, ?, ?, 0, ?, ?)",
                    (conversation_id, title, workspace_id, now, now),
                )
            connection.execute(
                "INSERT INTO messages(id, conversation_id, role, content, created_at) VALUES(?, ?, 'user', ?, ?)",
                (user_message_id, conversation_id, prompt, now),
            )
            connection.execute(
                "INSERT INTO messages(id, conversation_id, role, content, created_at) VALUES(?, ?, 'assistant', ?, ?)",
                (assistant_message_id, conversation_id, assistant_text, now),
            )
            connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                ((payload.title or prompt[:42]).strip() or "New chat", now, conversation_id),
            )

    return {
        "conversation_id": conversation_id if not payload.temporary else None,
        "user_message_id": user_message_id if not payload.temporary else None,
        "assistant_message_id": assistant_message_id if not payload.temporary else None,
        "assistant": {"role": "assistant", "content": assistant_text},
        "model": served_model,
        "temporary": payload.temporary,
        "rag_sources": rag_sources,
        "rag_mode": rag_mode,
        "rag_attempted": rag_attempted,
        "rag_auto_indexed": rag_auto_indexed,
        "workspace_files": get_workspace(workspace_id)["files"] if workspace_id else [],
        "chart": chart_payload,
    }


@app.post("/v1/chat/completions")
def openai_chat_completion(payload: dict[str, Any]) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(status_code=422, detail="messages must be a non-empty array.")
    safe_messages = []
    for item in messages[-80:]:
        if not isinstance(item, dict) or item.get("role") not in {"system", "user", "assistant"}:
            continue
        content = item.get("content")
        if isinstance(content, str):
            safe_messages.append({"role": item["role"], "content": content[:MAX_PROMPT_CHARS]})
    if not safe_messages:
        raise HTTPException(status_code=422, detail="No supported chat messages were provided.")
    if payload.get("stream"):
        raise HTTPException(status_code=501, detail="Streaming is not enabled yet; send stream=false.")
    temperature = payload.get("temperature", 0.6)
    top_p = payload.get("top_p", 0.9)
    try:
        temperature = max(0.0, min(2.0, float(temperature)))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="temperature must be a number.") from exc
    try:
        top_p = max(0.0, min(1.0, float(top_p)))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="top_p must be a number.") from exc
    text, model_name = _call_llama(safe_messages, str(payload.get("model") or "local-model"), temperature, top_p)
    return {
        "id": new_id("completion"),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model_name,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
    }


def _transcribe_file(audio_path: Path, language: str | None) -> str:
    global _whisper_model
    if not importlib.util.find_spec("faster_whisper"):
        raise HTTPException(status_code=503, detail="Whisper is unavailable. Run start.bat to install the project speech dependencies.")
    if not (WHISPER_MODEL_PATH / "model.bin").is_file():
        raise HTTPException(status_code=503, detail=f"Whisper model folder was not found: {WHISPER_MODEL_PATH}")
    try:
        from faster_whisper import WhisperModel
        import av

        # faster-whisper 1.2.1 still passes metadata_errors to av.open(),
        # which PyAV 19 removed. Keep the voice path working offline while
        # requirements.txt pins fresh installations to a compatible PyAV.
        if int(av.__version__.split(".", 1)[0]) >= 19 and not getattr(av.open, "_veda_compat", False):
            original_av_open = av.open

            def veda_compatible_av_open(*args: Any, **kwargs: Any) -> Any:
                kwargs.pop("metadata_errors", None)
                return original_av_open(*args, **kwargs)

            setattr(veda_compatible_av_open, "_veda_compat", True)
            av.open = veda_compatible_av_open

        if _whisper_model is None:
            with _whisper_lock:
                if _whisper_model is None:
                    _whisper_model = WhisperModel(
                        str(WHISPER_MODEL_PATH), device="cpu", compute_type="int8", local_files_only=True
                    )
        segments, info = _whisper_model.transcribe(
            str(audio_path), language=language or None, vad_filter=True, beam_size=1
        )
        if info.language not in {"en", "hi", "mr"}:
            raise HTTPException(status_code=422, detail="Voice input currently supports English, Hindi, and Marathi.")
        return " ".join(segment.text.strip() for segment in segments).strip()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Whisper transcription failed: {exc}") from exc


@app.post("/api/audio/transcribe")
async def transcribe_audio(file: UploadFile = File(...), language: str = "") -> dict[str, str]:
    language = language.strip().lower()
    if language and language not in {"en", "hi", "mr"}:
        raise HTTPException(status_code=422, detail="Voice input currently supports English, Hindi, and Marathi.")
    suffix = Path(file.filename or "audio.wav").suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac", ".aac"}:
        raise HTTPException(status_code=415, detail="Use WAV, MP3, M4A, WebM, OGG, FLAC, or AAC audio.")
    contents = await file.read(MAX_AUDIO_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="The audio file is empty.")
    if len(contents) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio uploads are limited to 25 MB.")
    with tempfile.TemporaryDirectory(prefix="veda-audio-") as temp_dir:
        audio_path = Path(temp_dir) / f"audio{suffix}"
        audio_path.write_bytes(contents)
        transcript = await run_in_threadpool(_transcribe_file, audio_path, language.strip() or None)
    if not transcript:
        raise HTTPException(status_code=422, detail="No speech was recognized in the recording.")
    return {"text": transcript}


def _guess_speech_language(text: str) -> str:
    if not re.search(r"[\u0900-\u097F]", text):
        return "en"
    marathi_markers = ("आहे", "आहेत", "नाही", "आणि", "तुम्हाला", "माझे", "माझं", "काय")
    if any(marker in text for marker in marathi_markers):
        return "mr"
    return "hi"


def _plain_speech_text(text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " Code block omitted. ", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"(?m)^\s*#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[-*+]\s+", "", text)
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", text)
    text = re.sub(r"[*_~>|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _synthesize_speech(text: str, output_path: Path, language: str = "auto") -> None:
    text = _plain_speech_text(text)
    if not text:
        raise HTTPException(status_code=422, detail="There is no readable text to speak.")
    command = _piper_command()
    if not command:
        raise HTTPException(status_code=503, detail="Piper is not installed. Run start.bat to install the project dependencies.")
    voice_language = language if language in PIPER_VOICE_PATHS else _guess_speech_language(text)
    voice_path = PIPER_VOICE_PATHS[voice_language]
    if not voice_path.is_file() or not Path(f"{voice_path}.json").is_file():
        raise HTTPException(status_code=503, detail=f"Piper {voice_language} voice files are missing: {voice_path}")
    try:
        piper_env = os.environ.copy()
        # The Windows console-script launcher exits without producing audio; invoke its module instead.
        # Force UTF-8 for Hindi and Marathi text sent over its stdin pipe.
        piper_env["PYTHONUTF8"] = "1"
        result = subprocess.run(
            [*command, "--model", str(voice_path), "--output_file", str(output_path)],
            input=text,
            encoding="utf-8",
            env=piper_env,
            capture_output=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="Piper speech generation timed out.") from exc
    if result.returncode != 0 or not output_path.is_file():
        details = (result.stderr or result.stdout or "Piper did not produce an audio file.")[-1000:]
        raise HTTPException(status_code=500, detail=f"Piper speech generation failed: {details}")


@app.post("/api/audio/speak")
def synthesize_speech(payload: SpeechRequest) -> FileResponse:
    temp_dir = Path(tempfile.mkdtemp(prefix="veda-tts-"))
    output_path = temp_dir / "speech.wav"
    try:
        language = payload.language.strip().lower()
        if language not in {"auto", "en", "hi", "mr"}:
            raise HTTPException(status_code=422, detail="Choose Auto, English, Hindi, or Marathi for read aloud.")
        _synthesize_speech(payload.text, output_path, language)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return FileResponse(
        output_path,
        media_type="audio/wav",
        filename="veda-response.wav",
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
