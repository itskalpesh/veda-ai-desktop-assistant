<div align="center">

# VEDA AI

### A private, local-first desktop assistant for chat, workspace files, and everyday workflows

VEDA runs a FastAPI backend and a local GGUF model on your Windows computer. Workspace files stay in folders you choose, and interface assets are bundled for offline startup.

[Features](#features) · [Screenshots](#screenshots) · [Install](#installation) · [Documentation](#documentation) · [Tests](#tests)

</div>

---

## At a glance

| Component | Details |
|---|---|
| **Platform** | Windows 10/11 |
| **Backend** | Python · FastAPI · SQLite |
| **Local inference** | llama.cpp llama-server · GGUF models |
| **Speech** | Whisper multilingual tiny · Piper |
| **Languages** | English · Hindi · Marathi |
| **Privacy** | Local-first; chat inference uses the configured local model unless you configure a cloud provider |

## Screenshots

<div align="center">
  <img src="docs/screenshots/home-screen.png" alt="VEDA AI home screen with workspace sidebar and chat composer" width="820">
  <br>
  <em>VEDA home screen — workspace navigation, chat composer, and local model status.</em>
</div>

<details>
<summary>View more screenshots</summary>

| Workspace files | Chart output |
|---|---|
| <img src="docs/screenshots/workspace-files-sidebar.png" alt="Workspace files and chats in the sidebar" width="420"> | <img src="docs/screenshots/chart-output.png" alt="Bar chart generated from supplied values" width="420"> |

| Chat composer | Model and Vision controls |
|---|---|
| <img src="docs/screenshots/message-composer.png" alt="Chat composer and model status controls" width="420"> | <img src="docs/screenshots/model-vision-controls.png" alt="Model picker with Vision toggle" width="420"> |

| AI provider settings | Speech and theme settings |
|---|---|
| <img src="docs/screenshots/ai-provider-settings.png" alt="AI provider settings" width="420"> | <img src="docs/screenshots/speech-theme-settings.png" alt="Theme and speech settings" width="420"> |

| Model readiness | Notepad output |
|---|---|
| <img src="docs/screenshots/model-readiness.png" alt="Local model and speech component readiness" width="420"> | <img src="docs/screenshots/notepad-summary-output.png" alt="Example summary open in Notepad" width="420"> |

| Workspace file read | General knowledge answer |
|---|---|
| <img src="docs/screenshots/workspace-file-read.png" alt="Workspace file read with contents shown in chat and Notepad" width="420"> | <img src="docs/screenshots/chat-general-knowledge.png" alt="Chat answer explaining the five Vs of management" width="420"> |

| Data analytics explanation | Python file creation |
|---|---|
| <img src="docs/screenshots/chat-data-analytics-explanation.png" alt="Chat answer defining data analytics" width="420"> | <img src="docs/screenshots/python-file-creation.png" alt="Python file creation response and file open in Notepad" width="420"> |

> **Evidence note:** Screenshots document visible UI state, not independent proof that a backend operation passed. The Notepad summary capture alone does not establish how the file was created, and the real PDF-summary workflow remains unverified; see the [test report](docs/test-reports/VEDA-Test-Report-2026-12-13.md) and [screenshot evidence index](docs/screenshots/README.md).

</details>

## Features

- **Local AI chat:** Run a GGUF model with the bundled llama.cpp server. VEDA remembers the selected model and can load it when the app starts.
- **OpenAI-compatible models:** Optionally connect a hosted provider or compatible local endpoint with a base URL, model ID, and API key. Local GGUF remains the default. The API key is held in backend memory only and must be entered again after restarting VEDA.
- **Workspace-aware help:** Select a folder and VEDA scans its files. Relevant excerpts are retrieved for workspace questions; general questions go directly to the model.
- **Workspace file operations:** Ask VEDA to create, read, write, append, edit, copy, move, search, or delete files in the selected workspace.
- **Document support:** Extract text from supported PDF, DOCX, XLSX, Markdown, text, and code files. JPG/PNG files can be searched by metadata; image understanding needs a compatible model and projector.
- **Charts and analysis:** Request charts, arithmetic, and descriptive statistics from values you provide or workspace data.
- **Desktop workflows:** Open approved apps and folders, including Notepad, VS Code, Office apps, Chrome, and Edge when installed. Quick Settings actions report when Windows requires manual confirmation.
- **Reusable workflow plans:** Save, edit, and run up to 10 ordered allowlisted tasks. Plans are stored locally; file operations are confined to the selected workspace, and VEDA confirms before a plan runs.
- **Local prompt skills:** Create plain-language instruction sets and explicitly select one for chat. Skills are stored locally, included in data exports, and never execute code or start autonomous workflows.
- **Bounded task planner:** Ask VEDA to propose up to six allowlisted steps, inspect the complete preview, and explicitly approve before execution. There are no automatic retries or replanning. Local run history keeps bounded summaries; pending task content is discarded after completion or cancellation.
- **Starter library:** Seeds ten editable skills for code, documents, study, data, writing, testing, milestones, and releases, plus seven create-only workspace templates. Starter-pack upgrades preserve existing edits and deletions.
- **Read-only MCP server:** The Settings → MCP Integration panel shows a copyable host configuration and the three available tools. MCP hosts can list VEDA workspaces, search their existing RAG index, and read workspace text files; the server exposes no file-write, shell, or desktop-action tools.
- **Voice:** Transcribe microphone input and read responses aloud with local Whisper and Piper assets in English, Hindi, and Marathi. If the browser blocks microphone access, allow it for the local VEDA site and retry.
- **Offline-ready interface:** Frontend styles, fonts, and icons are bundled locally. After setup assets are downloaded, the GUI can load without a network connection.
- **Chat controls:** Copy, edit and resend, delete, and export conversations as Markdown. Resize the window with standard Windows controls; the layout adapts to narrow widths.
- **Local data export:** Export workspaces, conversations, reusable workflows, prompt skills, and agent run summaries as JSON.

## Installation

### Requirements

- Windows 10 or 11
- Python 3.11 or newer
- Internet access for first-time package and model/voice downloads
- Disk space for the local GGUF model and speech assets; the default chat model download is about 1.3 GB

### Start VEDA

From the project directory, run:

<pre><code>.\start.bat</code></pre>

The launcher creates `.venv` if needed, installs Python packages from `requirements.txt`, downloads missing runtime and model assets through `setup_assets.ps1`, starts the backend in the background, and opens the GUI in a separate window. It does not open a terminal window.

Open the interface at <a href="http://127.0.0.1:8000">http://127.0.0.1:8000</a>. The FastAPI reference is at <a href="http://127.0.0.1:8000/docs">http://127.0.0.1:8000/docs</a>. Stop VEDA with `stop.bat`; it stops the background API and the matching VEDA model process:

<pre><code>.\stop.bat</code></pre>

On first launch, VEDA creates a default workspace pointing at the project folder. Choose **New workspace → Browse** to select another folder. The workspace scanner lists files separately from retrieval indexing; indexing occurs when needed. Use **Settings → Storage → Index workspace files** to rebuild the index.

### Local model

Place a `.gguf` model file under `models/`, or import one from **Settings → Models → Browse**. Start or select it in the Model settings panel; VEDA remembers the loaded model for later launches. Vision is off by default; enable it from the composer model menu when a compatible projector is available.

The source repository excludes model weights, local databases, the virtual environment, and llama.cpp binaries. `start.bat` and `setup_assets.ps1` fetch missing assets. See [model setup](models/README.md) and [llama.cpp runtime setup](llama-server/README.md) for sources and licensing notes.

Useful environment variables:

| Variable | Purpose |
|---|---|
| `VEDA_MODELS_DIR` | Model directory; defaults to `models/` |
| `VEDA_LLAMA_SERVER` | Path to the llama.cpp server executable |
| `VEDA_LLAMA_URL` | Local inference URL; defaults to `http://127.0.0.1:8081` |
| `VEDA_DATA_DIR` | Application database directory; defaults to `data/` |
| `VEDA_GPU_LAYERS` | GPU layers; defaults to `99`; set to `0` for CPU-only |
| `VEDA_MMPROJ` | Optional compatible vision-projector path |
| `VEDA_WHISPER_MODEL` | Local faster-whisper model directory |
| `VEDA_PIPER_MODEL` / `VEDA_PIPER_EXE` | Optional Piper voice and executable overrides |

## Tests

Run the automated suite from the project folder:

<pre><code>.\.venv\Scripts\python.exe -m unittest discover -s test -v</code></pre>

The current automated run completed **64 tests: 64 passed, 0 failed**. A live local-model response and a Piper-to-Whisper generated-speech smoke test also passed. Provider and planner model requests are covered with mocked responses; physical microphone quality, a live third-party provider, clean installation on another computer, and full end-to-end acceptance on other computers still need manual verification. The dated [test report](docs/test-reports/VEDA-Test-Report-2026-12-13.md) records its earlier 38-test run and scope.

## Documentation

- [Final project report draft](docs/VEDA-AI-Final-Project-Report.md) — implementation, design, screenshots, and submission checklist.
- [Test report and transcript](docs/test-reports/VEDA-Test-Report-2026-12-13.md) — test coverage, recorded checks, and unverified cases.
- [Screenshot evidence index](docs/screenshots/README.md) — captions and qualifications for all supplied screenshots.
- [RCUB BCA SEP documentation reference](docs/RCUB-BCA-SEP-Project-Documentation-Requirements.md).
- [Documentation index](docs/README.md).
- [Model assets](models/README.md) and [llama.cpp runtime](llama-server/README.md).

## Project structure

<pre><code>app/                 FastAPI application and API routes
tool/                RAG, file operations, workflows, math, charts, desktop actions
frontend/            Offline-ready interface, styles, fonts, and icons
test/                Automated unittest suite
models/              Local model assets (excluded from Git)
llama-server/        Local inference runtime (binary excluded from Git)
data/                Local application state (excluded from Git)
docs/                Project report, test reports, and screenshot evidence</code></pre>

### API overview

- **Health/bootstrap:** `GET /api/health`, `GET /api/bootstrap`
- **Provider settings:** `GET /api/provider`, `PUT /api/provider`
- **Workflow plans:** `GET/POST /api/plans`, `PUT/DELETE /api/plans/{id}`, `POST /api/plans/{id}/run`
- **Prompt skills:** `GET/POST /api/skills`, `PUT/DELETE /api/skills/{id}`
- **Agent runs:** `GET /api/agent-runs`, `POST /api/agent-runs/plan`, `POST /api/agent-runs/{id}/approve`, `POST /api/agent-runs/{id}/cancel`, `DELETE /api/agent-runs/{id}`
- **Chat:** `POST /api/chat`, OpenAI-compatible `POST /v1/chat/completions`
- **Workspaces:** `GET/POST/DELETE /api/workspaces`
- **Files:** `/api/workspaces/{id}/browse`, `/api/workspaces/{id}/file-operation`
- **Models:** `GET /api/models`, `POST /api/runtime/start`, `POST /api/runtime/stop`
- **MCP host setup:** `GET /api/mcp/config`
- **Retrieval:** `/api/rag/index/{workspace_id}`, `/api/rag/search`
- **Speech:** `POST /api/audio/transcribe`, `POST /api/audio/speak`

### Connect an MCP host

The read-only MCP server uses stdio and calls VEDA's local API at `127.0.0.1:8000`. Start VEDA first, then use Settings → MCP Integration to copy a VS Code host entry with the current virtual-environment Python and project directory. A typical `.vscode/mcp.json` entry looks like this:

<pre><code>{
  "servers": {
    "veda": {
      "type": "stdio",
      "command": "C:\\path\\to\\veda-ai-desktop-assistant\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "C:\\path\\to\\veda-ai-desktop-assistant"
    }
  }
}</code></pre>

The MCP tools are `list_workspaces`, `search_workspace`, and `read_workspace_file`. File reads accept only paths inside the selected workspace. The MCP host starts and manages its own connection; VEDA's GUI provides configuration but does not report a host as connected. Workspace names and file contents are available to the connected MCP host and may be sent onward by that host to its model provider; connect only hosts you trust. No write, shell, or desktop-control tools are exposed.

## Privacy and limitations

VEDA binds its backend to 127.0.0.1. Local-provider inference goes to the local llama.cpp server. If you opt into an OpenAI-compatible provider, prompts, attachments, and retrieved workspace excerpts are sent to the configured endpoint and subject to its service and privacy terms; remote endpoints must use HTTPS. The API key is held in backend memory, not persisted, and needs to be re-entered after a restart. MCP clients can read workspace names, indexed excerpts, and UTF-8 file contents; their host may send that data to its configured model provider. Workspace files remain in the chosen folders; VEDA's data/ directory stores application state, not user-requested output files.

Scanned PDFs need OCR, which is not included. Image understanding needs a compatible vision model and projector. Model speed and capacity depend on the computer's hardware. Windows settings may require user confirmation. Read [third-party notices](frontend/vendor/THIRD_PARTY_NOTICES.md) for frontend asset licenses.

---

<div align="center">
  <sub>VEDA AI — private local assistance for files, questions, and workflows.</sub>
</div>
