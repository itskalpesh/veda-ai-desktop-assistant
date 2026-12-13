# VEDA AI

VEDA is a local desktop web interface served by a FastAPI backend. Workspace
metadata, conversations, and messages are stored in `data/veda.sqlite3`. The
backend binds to `127.0.0.1` and sends inference requests only to a local
`llama-server` process.

## Run the app

Use Python 3.11 or newer. From the project folder, run:

```powershell
.\start.bat
```

On first run, `start.bat` creates `.venv`, installs the Python packages in
`requirements.txt`, downloads the llama.cpp runtime and default chat model if
they are missing, starts the server in the background, and opens the VEDA GUI
in your browser. The default model download is about 1.3 GB. Later runs reuse
the installed packages and local assets. `requirements.txt` contains Python
packages; `setup_assets.ps1` installs the separate runtime and model assets.

The GitHub source repository excludes `.venv/`, local `data/`, downloaded
`models/`, and llama.cpp binaries under `llama-server/`. First-run setup fetches
those assets separately; they are not Python requirements and should not be
committed with the source.

Use `stop.bat` to stop VEDA's background server and its managed model runtime.

Open `http://127.0.0.1:8000`. FastAPI's interactive API reference is at
`http://127.0.0.1:8000/docs`.

The GUI's compiled Tailwind stylesheet, Inter and JetBrains Mono fonts, and VEDA
app icons are stored under `frontend/`; chat controls use inline SVG. VEDA needs
no internet access to load these interface assets. See
`frontend/vendor/THIRD_PARTY_NOTICES.md` for asset licenses and stylesheet
rebuild instructions.

## Project documentation

- [VEDA AI final project report](docs/VEDA-AI-Final-Project-Report.md) is an implementation-based BCA report draft; fill in personal and college details and add real screenshots and test evidence before submission.
- [Automated test report](docs/test-reports/VEDA-Test-Report-2026-12-13.md) includes the actual 38-test result and unrun manual acceptance checks; [screenshot evidence](docs/screenshots/README.md) indexes the supplied UI captures and identifies diagnostic-only images.
- [RCUB BCA SEP dissertation requirements](docs/RCUB-BCA-SEP-Project-Documentation-Requirements.md) is a generic project documentation reference. It separates official syllabus requirements from recommendations and questions for the college.
- [Documentation index](docs/README.md) explains the included project documents.
- [Model setup](models/README.md) lists the local model, its download source, and the optional projector.
- [llama.cpp runtime setup](llama-server/README.md) explains runtime downloads and offline installation.

## Code layout

- `tool/rag.py` contains local file discovery, text/Office/PDF extraction, chunking,
  SQLite FTS5 indexing, search, and RAG status logic.
- `tool/workflow.py` runs bounded multi-step tasks in order; `tool/windows.py`
  opens only allowlisted Windows apps; `tool/response_formatter.py` cleans
  Markdown/plain-text replies and workflow summaries.
- `tool/intent_router.py` maps natural-language action requests to relevant
  tools while leaving general questions to the local model.
- `tool/math_tools.py` provides safe arithmetic and descriptive statistics.
- `tool/visualization.py` validates chart values against supplied data before
  returning a chat chart. File creation requires a selected workspace and saves
  inside that folder; VEDA does not use project `data/` for user-created files.
- `tool/project_summary.py` collects bounded evidence from selected-workspace
  text files and PDFs for explicit summary requests; it does not depend on RAG.
- `app/app.py` contains the FastAPI routes and passes database/workspace access
  into the tools; its tool functions are the chat/API adapters.
- `docs/` contains the RCUB dissertation reference and documentation index.
- `data/` stores local runtime state; `models/` stores local model weights.
  Both are excluded from Git to keep private data and large model files out of
  the public source repository.

Run the local workspace checks with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s test -v
```

The first launch creates a default **VEDA** workspace pointing at this project
folder. It appears in the workspace tree and chat workspace picker. Choose
**New workspace → Browse** to select a different folder.

Create a workspace and use **Browse** to choose a local folder. VEDA quickly
scans its file list on startup. Workspace retrieval runs automatically for
project- and file-specific questions and builds the index on the first such
request; general questions use the model directly. Use **Settings → Storage → Index workspace
files** to rebuild the full RAG index. The document button beside a workspace
opens the native file picker; selected files are copied into the workspace
and indexed immediately. Selecting an identical file already in that folder
indexes it in place. Empty folders work too: ask VEDA in chat to create, read,
edit, or manage files in the selected workspace. File creation and edits stay
inside that folder. VEDA can also report the local time and basic system details,
search or list a user-named local folder, and open explicitly named paths in
File Explorer, Notepad, VS Code, Excel, Word, PowerPoint, Access, Chrome, or
Edge when installed. Workspace files can be moved or copied without replacing
an existing destination. Search can filter images, videos, audio, documents,
and code files. Windows commands can adjust master volume by a
percentage delta or use Quick Settings to change Wi-Fi, Bluetooth, Energy Saver,
and Mobile Hotspot. When Windows does not expose a readable Quick Settings
control, VEDA opens that setting and reports that the user must confirm it.

Each chat message can be copied or deleted. User messages can be edited and
resent to regenerate the remaining conversation; deleting a user message also
removes its paired response. Use **More options → Export chat** to
download the current chat with headings and preserved Markdown/code formatting.

## Local language model

Place a `.gguf` model file under `models/`. Model weights are local assets and
are excluded from GitHub; see [models/README.md](models/README.md) for the model
and optional projector used on this workstation. The model picker is populated
from that folder. Or use **Settings → Models → Browse** to select one from
anywhere on this PC; VEDA copies it into `models/` before it can be loaded.
Start a model from the Model settings panel; VEDA remembers the loaded model
and automatically starts it on the next project launch. If there is no saved
model and only one GGUF is installed, VEDA starts that model. VEDA launches the
existing `llama-server/llama-server.exe` on `127.0.0.1:8081`, using Vulkan GPU
offload by default. Think Off is the faster default; Think On requests low
reasoning effort from llama.cpp. The composer offers only Dark and Light
themes. Set `VEDA_GPU_LAYERS=0` before launch to use CPU only.

Vision mode is off by default so the projector does not use memory when image
understanding is not needed. Turn it on from the chat composer’s **model menu**
to load a matching projector; for the included Qwen model, VEDA recognizes
`models/mmproj-qwen3.5-2b-F16.gguf`. Changing the switch restarts a VEDA-managed
model to load or release the projector. The preference is saved for the next
launch. If a separately managed llama-server is already running, VEDA saves
the preference but does not restart or alter that external process.

Resize and move the VEDA window with the standard Windows title bar and window
edges. The interface automatically adjusts component sizes to narrow windows;
there is no separate compact-layout toggle.

Useful configuration variables:

- `VEDA_MODELS_DIR`: model folder; defaults to `models/` in this project.
- `VEDA_LLAMA_SERVER`: path to the llama.cpp server executable.
- `VEDA_LLAMA_URL`: local server URL; defaults to `http://127.0.0.1:8081`.
- `VEDA_DATA_DIR`: database folder; defaults to `data/` in this project.
- `VEDA_GPU_LAYERS`: llama.cpp GPU layer count; defaults to `99`.
- `VEDA_MMPROJ`: optional explicit path to a compatible vision projector.

## Speech services

The speech packages are included in `requirements.txt`. First-run setup
downloads the multilingual Whisper `tiny` model for English, Hindi, and Marathi
microphone input, plus Piper voices in those languages for offline read-aloud.
Use the speaker icon under a response; select **Auto detect**, English, Hindi,
or Marathi under **Settings → General**. This choice controls both response
read-aloud and microphone transcription. Auto mode detects Devanagari response
text and selects Hindi or Marathi; English text uses the English voice.
Enable **Auto-read VEDA responses** in General settings to speak each newly
displayed reply once. Resize the main window to change the available layout.

For Whisper, set `VEDA_WHISPER_MODEL` to a local faster-whisper model folder;
the default multilingual model directory is `models/whisper-tiny/`. To use a
different English Piper voice, set `VEDA_PIPER_MODEL`. Set `VEDA_PIPER_EXE` if
the `piper` command is not on `PATH` or in the VEDA virtual environment.

Speech endpoints report a clear unavailable status when a package or model is
missing. Setup downloads the Piper voice files and Whisper multilingual tiny
weights when they are absent; first-time speech setup therefore requires an
internet connection and several hundred megabytes of disk space. The assets
remain local after download.

## API overview

- `GET /api/health` and `GET /api/bootstrap`
- `GET/POST/DELETE /api/workspaces`
- `POST /api/dialog/select-folder` for the native local folder picker
- `POST/DELETE /api/workspaces/{id}/files` and `POST /api/workspaces/{id}/import-files`
- `GET /api/workspaces/{id}/browse` and `POST /api/workspaces/{id}/file-operation`
- `POST /api/desktop/action` for approved desktop apps and folders
- `GET/POST/DELETE /api/conversations`, plus `PATCH /api/conversations/{id}`
- `POST /api/chat` and OpenAI-compatible `POST /v1/chat/completions`
- `GET /api/models`, `POST /api/runtime/start`, and `POST /api/runtime/stop`
- `POST /api/models/import` for local GGUF staging
- `POST /api/rag/index/{workspace_id}`, `GET /api/rag/status/{workspace_id}`, and `POST /api/rag/search`
- `POST /api/audio/transcribe` and `POST /api/audio/speak`

Workspace selection scans file metadata separately from RAG indexing to keep
startup responsive. Text/source files, selectable-text PDFs, DOCX text, and
XLSX cell values are indexed in the local SQLite FTS5 database. Scanned PDFs
require OCR, which is not included. PDF extraction uses `pypdf`; DOCX/XLSX are
read locally from their Office Open XML containers. JPG/PNG files are included
in workspace scans and image search, but indexed text is their file metadata.
Image understanding requires a vision-capable GGUF model and matching `mmproj`
file beside the model (or `VEDA_MMPROJ`). The index skips hidden folders,
virtual environments, dependency folders, model files, files over 25 MB, and
workspace content beyond 100 MB or 3,000 files. The chat UI automatically adds
retrieved excerpts for workspace-related questions and uses model knowledge
for general questions; API clients can override the RAG mode per request. With a workspace selected, local chat can
also list, read, create, write, append, edit, and delete files, or open an
approved desktop app.

The chat composer can include one text/code attachment (up to 1 MB), PDF,
DOCX/XLSX, or JPG/PNG attachment (up to 25 MB total). Documents are extracted
locally; images are sent to the local model only when the matching vision
projector is available. Math uses a restricted expression evaluator rather
than Python `eval`. Statistics and charts use numeric values provided in the
request or read from workspace files.

The GUI stylesheet, fonts, and icons are stored locally under `frontend/` and
load offline. The title bar and taskbar use VEDA's local V icon. Resize and move
the VEDA window using the standard Windows title bar and window edges.
`start.bat` starts the FastAPI backend in the background and opens the GUI in a
separate window without opening a terminal.
