# VEDA AI: Private Local Desktop Assistant

## Final Project Report Draft

**Prepared from the VEDA source code, setup files, and automated test suite**  
**Academic programme:** Bachelor of Computer Applications (BCA), Semester VI  
**University:** Rani Channamma University, Belagavi  
**Academic year:** 2026–27  
**Report status:** Implementation-based draft; student and college details are entered, but guide details and college-required submission material remain pending.

| Project record | Details |
|---|---|
| Student name | Kalpesh Kurbetti |
| University seat number (USN) | U15DB24S0018 |
| College | VSM's BBA BCA and Degree College Nipani |
| Department | BCA |
| Project guide and designation | [To be provided] |
| Project title approval date | [To be provided] |
| Submission date | [To be provided] |

> **Submission note:** This report describes the implementation that exists in the repository. It does not invent approvals, signatures, screenshots, performance figures, or manual test evidence. The student and college details above were supplied by the student. Guide details, approval and submission dates, and college-approved certificate/declaration wording are still pending. Apply the college's current report template, confirm its required citation and formatting rules, and add authentic project evidence before submitting. The RCUB syllabus calls for an individual dissertation and describes a main text of about 50–70 A4 pages; this source report should be expanded to the department's required length and format [1].

---

## Certificate

Use the certificate format issued by the college. Add the approved project title, student names and USNs, guide details, and authorised signatures. Do not treat this placeholder as a certificate.

## Student declaration

Replace this section with the college-approved declaration. Each student must verify that the statement is accurate and describe third-party software, models, and other reused components with appropriate attribution.

## Acknowledgement

Add acknowledgements only for people and institutions that actually supported the project. Obtain approval before including personal or institutional details.

## Abstract

VEDA AI is a Windows-oriented desktop assistant that combines a local web interface, a FastAPI application, a SQLite database, and a locally managed large language model runtime. It is designed to answer general questions and help a user work with files in a folder selected as a workspace. The system can scan workspace files, index supported text and office documents for retrieval-augmented generation (RAG), perform bounded file operations, and route natural-language requests to specialised tools. It also includes mathematical and descriptive-statistics functions, data charts, approved Windows application actions, microphone transcription, and offline response read-aloud.

The backend stores workspaces and chat data in SQLite. File content remains in the selected workspace; VEDA's project data directory is used for application state rather than as a destination for user-requested files. Local model inference is provided through llama.cpp's `llama-server` and GGUF model files. English, Hindi, and Marathi speech features use local Whisper and Piper assets. The frontend is served from local project assets and is designed to open without relying on an external website.

The latest recorded automated test run on 14 December 2026 completed 61 workspace and application tests, all passing. A separate dated report records the earlier 38-test baseline from 13 December 2026. Dependency consistency and PowerShell script syntax checks also passed during related verification. No performance benchmark or full manual GUI acceptance run is claimed in this report. The application is intended for local single-user use; model quality, supported file extraction, hardware capacity, and Windows-specific operations remain practical limitations.

**Keywords:** local AI, desktop assistant, FastAPI, SQLite, RAG, GGUF, llama.cpp, workspace automation, Windows, Whisper, Piper.

## Table of contents

1. [Introduction](#1-introduction)
2. [System analysis](#2-system-analysis)
3. [System design](#3-system-design)
4. [Implementation](#4-implementation)
5. [Testing and evaluation](#5-testing-and-evaluation)
6. [Conclusion and future work](#6-conclusion-and-future-work)
7. [References](#7-references)
8. [Appendix A: Setup and operation](#appendix-a-setup-and-operation)
9. [Appendix B: Submission evidence checklist](#appendix-b-submission-evidence-checklist)

## List of figures

1. VEDA component architecture
2. Main user use cases
3. Workspace file operation flow
4. Database entity relationships
5. Chat and retrieval flow
6. VEDA home screen ([captured UI](screenshots/home-screen.png))
7. Workspace file list ([captured UI](screenshots/workspace-files-sidebar.png))
8. Chart output ([captured UI](screenshots/chart-output.png))
9. Chat options menu ([captured UI](screenshots/chat-options-menu.png))
10. Message composer ([captured UI](screenshots/message-composer.png))
11. Model and vision controls ([captured UI](screenshots/model-vision-controls.png))
12. Provider settings ([captured UI](screenshots/ai-provider-settings.png))
13. General speech settings ([captured UI](screenshots/speech-theme-settings.png))
14. Model readiness ([captured UI](screenshots/model-readiness.png))
15. Notepad summary output ([captured UI](screenshots/notepad-summary-output.png))
16. Workspace file read ([captured UI](screenshots/workspace-file-read.png))
17. General knowledge chat ([captured UI](screenshots/chat-general-knowledge.png))
18. Data analytics explanation ([captured UI](screenshots/chat-data-analytics-explanation.png))
19. Python file creation ([captured UI](screenshots/python-file-creation.png))

## List of tables

1. Project objectives
2. Functional requirements
3. Non-functional requirements
4. Database entities
5. Main implementation modules
6. API route groups
7. Automated test summary

## Acronyms and abbreviations

| Term | Meaning |
|---|---|
| API | Application Programming Interface |
| FTS5 | SQLite Full-Text Search version 5 |
| GGUF | GGML Universal Format, a file format used for model weights |
| LLM | Large Language Model |
| RAG | Retrieval-Augmented Generation |
| SDLC | Software Development Life Cycle |
| STT | Speech-to-Text |
| TTS | Text-to-Speech |
| UI | User Interface |
| USN | University Seat Number |

# 1. Introduction

## 1.1 Background

Large language models can answer questions and assist with writing and coding, but a general chat interface does not automatically know which local project files a user means or how to safely operate on a chosen folder. A desktop assistant also needs a practical way to manage conversation history, access local inference, and present tools without requiring the user to switch between unrelated applications.

VEDA AI addresses this problem with a local-first desktop interface. A user chooses a folder as a workspace. VEDA scans the folder, makes its file list available to the interface, and can build a local full-text index when project retrieval is needed. The assistant can use a local GGUF model by default, or an explicitly configured OpenAI-compatible endpoint, and invoke file, calculation, chart, or desktop tools when a request calls for those operations.

## 1.2 Problem statement

Users need an assistant that can answer questions and carry out common project tasks against files they select on their own computer. Existing conversational interfaces may lack access to those files, while scripts and separate utilities require users to know the correct commands and paths. A suitable solution must connect natural-language chat to bounded local tools, keep user-created files in the chosen workspace, and remain usable without depending on a remote web application.

## 1.3 Aim

The aim of VEDA AI is to build a local desktop assistant that combines language-model conversation with workspace file operations, local search, common data tools, and selected Windows actions through a single interface.

## 1.4 Objectives

**Table 1. Project objectives**

| Objective | Implemented result |
|---|---|
| Provide a desktop chat interface | Locally served responsive frontend with chat history and message controls |
| Run local language-model inference | FastAPI coordinates a llama.cpp server and local GGUF model |
| Let users choose and inspect work folders | Workspace folder selection and metadata scanning |
| Find project information when relevant | SQLite FTS5 indexing and workspace retrieval |
| Perform requested file actions safely | Create, read, write, append, edit, delete, move, copy, and search operations within validated paths |
| Route natural-language tasks to tools | Intent routing and bounded multi-step workflow execution |
| Support common calculations and charts | Restricted arithmetic, descriptive statistics, and chart generation from provided data |
| Add local voice interaction | Whisper multilingual transcription and Piper read-aloud for English, Hindi, and Marathi |
| Open selected desktop applications | Windows actions limited to an allowlist of supported applications |

## 1.5 Scope

The project targets a Windows desktop computer. Its Python FastAPI service listens on the loopback interface at `127.0.0.1:8000`. The service manages a local llama.cpp inference server on `127.0.0.1:8081` when configured to manage the model. The graphical interface is served from the local `frontend/` directory and opened in an application-style browser window when Edge or Chrome is available.

Users can create and select workspaces, browse files, attach supported files, search indexed material, manage chats, and ask VEDA to perform file or desktop actions. The workspace system supports source and text files, PDFs with selectable text, DOCX and XLSX extraction, and JPG/PNG file discovery. Image understanding requires an appropriate vision-capable GGUF model and projector file. Speech input and output are local after their required packages and assets have been installed.

## 1.6 Limitations of scope

VEDA is not a general-purpose operating-system agent. Desktop actions are constrained to supported operations and an application allowlist. Quick Settings may require the user to confirm a Windows setting. OpenAI-compatible inference is opt-in; prompts, attachments, and retrieved workspace excerpts are sent to the configured endpoint. API keys remain in backend memory and must be re-entered after restart. Scanned PDFs are not OCR-processed. Workspace images can be discovered and searched by metadata; visual understanding requires a compatible vision model/projector in local mode or a vision-capable configured API model. The application has no multi-user account system, remote synchronization, or encryption layer for its local database.

## 1.7 Development approach

The project was developed in increments around observable user workflows: startup, workspace selection, chat, file tools, retrieval, model management, voice input/output, and desktop actions. Automated tests exercise API and tool behaviour, while the startup scripts provide Windows installation and lifecycle management. For the formal academic submission, add the group's actual timeline, task allocation, approved SDLC model, meeting records, and supervisor review details rather than inferring them from the code repository.

# 2. System analysis

## 2.1 Existing process and its limitations

Without a local assistant integrated with a user's folder, project work commonly requires several manual steps: opening File Explorer, searching or reading documents, copying information into a chat service, then returning to a file editor to create or update output. This process can be slow and makes it easy to lose the relationship between an answer and its source file. Cloud-hosted chat services may also send prompts and documents outside the user's device.

VEDA combines the conversation and selected workspace in one local application. The user still chooses the workspace and gives the assistant a task, while the application provides the relevant file and desktop tools. Local inference avoids sending model prompts to a cloud inference endpoint in the current configuration. First-time software and model downloads still require an internet connection.

## 2.2 Users and operating context

The primary user is a single person working at a Windows desktop or laptop. Typical tasks include asking questions about a project folder, creating or editing a file, finding a named file, extracting facts from supported documents, performing a calculation, making a chart, opening an application, and dictating or listening to a response. The project can support a BCA demonstration, but its intended users are not restricted to students.

## 2.3 Functional requirements

**Table 2. Functional requirements**

| ID | Requirement | Implementation evidence |
|---|---|---|
| FR-01 | Start the local API and open the graphical interface | `start.bat` and `launch_veda.ps1` |
| FR-02 | Stop the managed VEDA API and model process | `stop.bat` and `stop_veda.ps1` |
| FR-03 | Create, list, select, and remove workspaces | Workspace API routes and workspace tree |
| FR-04 | Scan a selected folder and show its files | Workspace file discovery and browse route |
| FR-05 | Import or index selected workspace documents | Native file picker, import route, and RAG index route |
| FR-06 | Create, read, write, append, edit, delete, move, and copy workspace files | File-operation API and workspace tools |
| FR-07 | Answer general questions and workspace questions | `/api/chat`, local inference, intent routing, and optional retrieval |
| FR-08 | Manage conversations and revise or delete messages | Conversation and message routes |
| FR-09 | Perform arithmetic and descriptive statistics | Restricted math and statistics tools |
| FR-10 | Visualise user-provided or workspace-derived numeric data | Visualization tool and chat chart output |
| FR-11 | Open supported desktop software and paths | Desktop action route with allowlisted application handlers |
| FR-12 | Transcribe speech and read responses aloud | Audio transcription and speech routes |
| FR-13 | Load a selected local model and control vision preference | Model and runtime routes; vision projector loading is opt-in |

## 2.4 Non-functional requirements

**Table 3. Non-functional requirements**

| Category | Requirement and current design |
|---|---|
| Privacy | Inference is directed to a local llama.cpp endpoint; workspace files and SQLite data stay on the local computer in the standard configuration. Setup downloads packages and assets when they are missing. |
| Safety | Workspace paths are validated against the selected workspace; desktop actions use an allowlist; math expressions use a restricted evaluator rather than Python `eval`; copy and move operations avoid overwriting an existing destination. |
| Availability | The GUI assets are stored locally. The assistant still needs a model runtime and selected model to answer with local LLM output. |
| Usability | The interface provides workspace selection, chat history, model controls, prompt examples, responsive sizing, dark/light themes, and message actions. |
| Maintainability | Backend routes, tools, frontend, setup scripts, tests, and documentation are separated into named project areas. |
| Performance | File discovery is separated from full RAG indexing. Conversation summaries are loaded without fetching all message bodies. No measured latency or throughput target is claimed. |
| Compatibility | Setup and desktop automation target Windows. Python 3.11 or newer is documented; the reviewed environment used Python 3.14.10. |

## 2.5 Feasibility

**Technical feasibility:** The project uses a Python API, a local browser-based interface, SQLite, and a downloadable inference runtime. The repository's automated tests and setup scripts show that the core software components are integrated. The local computer must have enough memory and storage for the chosen model and speech assets.

**Operational feasibility:** Users interact through natural-language prompts and workspace controls. Setup and stop batch files provide the primary start and stop workflow. Desktop actions depend on Windows and installed applications.

**Economic feasibility:** The project source and selected runtimes are based on freely available software and model assets. The exact terms differ by component and model; users must check each upstream license and model card before redistribution or commercial use. Hardware and electricity costs are not evaluated in this report.

# 3. System design

## 3.1 Architecture

The application uses a local client/server arrangement. The frontend sends requests to FastAPI. FastAPI validates requests, stores application records in SQLite, invokes tools when appropriate, retrieves workspace content when needed, and sends model-generation requests to llama.cpp. Speech endpoints call local Whisper/Piper components. Windows-specific operations are handled by Python and PowerShell helpers.

```mermaid
flowchart LR
    U[User] --> UI[Local VEDA interface]
    UI --> API[FastAPI application<br/>127.0.0.1:8000]
    API --> DB[(SQLite<br/>chats, workspaces, FTS5)]
    API --> TOOLS[Intent router and tools]
    TOOLS --> WS[Selected workspace folder]
    TOOLS --> WIN[Windows allowlisted actions]
    API --> LLM[llama-server<br/>127.0.0.1:8081]
    LLM --> GGUF[Local GGUF model]
    API --> AUDIO[Whisper and Piper]
```

**Figure 1. VEDA component architecture.** The diagram reflects the repository design; replace or redraw it using the college's prescribed diagram format if required.

### User use cases

```mermaid
flowchart LR
    U[Primary user]
    subgraph VEDA[VEDA AI]
      C[Ask questions]
      W[Select and browse workspace]
      F[Create or manage files]
      R[Search project documents]
      D[Calculate or chart data]
      A[Open approved desktop applications]
      S[Use local speech input/output]
      M[Manage model and preferences]
    end
    U --> C
    U --> W
    U --> F
    U --> R
    U --> D
    U --> A
    U --> S
    U --> M
```

**Figure 2. Main VEDA user use cases.** This diagram describes the implemented single-user scope.

### Workspace file-operation flow

```mermaid
flowchart TD
    A[User requests a file operation] --> B{Workspace selected?}
    B -- No --> C[Ask user to select a workspace]
    B -- Yes --> D[Route request to a workspace tool]
    D --> E[Resolve requested relative path]
    E --> F{Path inside workspace?}
    F -- No --> G[Reject operation]
    F -- Yes --> H{Operation may overwrite target?}
    H -- Yes --> I[Reject existing destination]
    H -- No --> J[Perform requested operation]
    J --> K[Return result to chat]
```

**Figure 3. Workspace file-operation flow.** The backend validates workspace boundaries and prevents copy or move operations from overwriting an existing destination.

### Database entity relationships

```mermaid
erDiagram
    WORKSPACES ||--o{ WORKSPACE_FILES : scans
    WORKSPACES ||--o{ CONVERSATIONS : scopes
    WORKSPACES ||--o| RAG_INDEXES : tracks
    CONVERSATIONS ||--o{ MESSAGES : contains
    WORKSPACES ||--o{ RAG_CHUNKS : indexes
    WORKSPACES {
      text id PK
      text name
      text path
      text created_at
    }
    WORKSPACE_FILES {
      text id PK
      text workspace_id FK
      text name
      text path
      integer size_bytes
    }
    CONVERSATIONS {
      text id PK
      text title
      text workspace_id FK
      integer temporary
      text created_at
      text updated_at
    }
    MESSAGES {
      text id PK
      text conversation_id FK
      text role
      text content
      text created_at
    }
    RAG_INDEXES {
      text workspace_id PK
      integer files_indexed
      integer chunks_indexed
      integer complete
    }
    RAG_CHUNKS {
      text workspace_id
      text file_path
      text chunk_index
      text content
    }
```

**Figure 4. Main SQLite entities and relationships.** `RAG_CHUNKS` is an FTS5 virtual table; the diagram shows logical links, not a conventional foreign-key constraint on the virtual table.

### Chat and retrieval sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as VEDA interface
    participant API as FastAPI
    participant DB as SQLite and FTS5
    participant Tool as Selected tool
    participant LLM as llama-server
    User->>UI: Enter prompt and optional workspace
    UI->>API: POST /api/chat
    API->>API: Validate attachments and workspace
    opt Workspace-specific question
      API->>DB: Ensure index and search chunks
      DB-->>API: Matching excerpts and source paths
    end
    API->>LLM: Prompt, bounded history, tools, and context
    LLM-->>API: Answer or tool request
    opt Tool request
      API->>Tool: Execute validated operation
      Tool-->>API: Structured result
      API->>LLM: Continue with tool result
      LLM-->>API: Final answer
    end
    API->>DB: Store persistent messages
    API-->>UI: Answer, sources, and operation result
    UI-->>User: Render formatted response
```

**Figure 5. Chat and workspace-retrieval sequence.** General questions can skip workspace retrieval; file operations are executed through validated tools.

## 3.2 Chat and tool-routing flow

1. The user enters a prompt and may select a workspace or attach supported files.
2. The frontend sends the prompt, conversation identifier, workspace identifier, settings, and attachments to `/api/chat`.
3. The backend validates the workspace and attachments, loads a bounded amount of conversation history, and selects relevant tool schemas from the intent router.
4. If a workspace is selected and the prompt concerns its files, VEDA indexes the workspace when needed and retrieves relevant chunks from SQLite FTS5.
5. The selected model provider responds directly or requests one of the provided tools. File operations are checked against the selected workspace; workflow steps run in order.
6. The backend stores chat messages for non-temporary conversations and returns the answer with any tool results and source information.
7. The frontend formats the response as Markdown and presents available copy, edit, resend, delete, export, and read-aloud actions.

The backend limits retrieved context and conversation history. If the local model server reports a context-size overflow, the chat route retries with compacted history rather than immediately failing. The provider API key is never written to VEDA settings or browser storage; users re-enter it after restarting the backend.

## 3.3 Workspace and file-operation design

A workspace record stores a display name and a local folder path. The file scanner records relative names, paths, and file sizes. Workspace file operations resolve a requested path, verify that it stays within the selected workspace, and then perform the requested action. File creation and editing use the selected workspace path; they do not use the application's `data/` directory as a user-file destination. File move and copy operations check for an existing destination before proceeding.

The RAG scanner recognises text, code, PDF, DOCX, XLSX, JPG, and PNG extensions. It skips hidden directories and common dependency, model, and runtime directories. Indexing is bounded to 3,000 files, 25 MB per file, and 100 MB of total indexed content. Text is divided into chunks of 1,200 characters with 180 characters of overlap. JPG and PNG are included for discovery; their visual contents are not converted into searchable text by the indexer.

## 3.4 Database design

SQLite stores application metadata and messages. Foreign keys express the main ownership relationships, and indexes support recent-conversation and message lookups. FTS5 stores searchable text chunks for workspace retrieval [3].

**Table 4. Main database entities**

| Entity | Main fields | Purpose |
|---|---|---|
| `workspaces` | `id`, `name`, `path`, `created_at` | Selected folders registered with VEDA |
| `workspace_files` | `id`, `workspace_id`, `name`, `path`, `size_bytes`, `created_at` | Scanned file metadata |
| `conversations` | `id`, `title`, `workspace_id`, `temporary`, timestamps | Persistent chat sessions and optional workspace link |
| `messages` | `id`, `conversation_id`, `role`, `content`, `created_at` | User and assistant conversation entries |
| `rag_indexes` | `workspace_id`, indexed file/chunk counts, timestamp, completion flag | Index status for each workspace |
| `rag_chunks` (FTS5) | workspace ID, file path, chunk index, searchable content | Full-text search over extracted file content |

The database defaults to `data/veda.sqlite3`, unless `VEDA_DATA_DIR` is configured. Foreign-key cascades remove child records when a workspace or conversation is deleted, as defined by the schema.

## 3.5 Security and privacy design

The API binds to `127.0.0.1`, which limits normal network access to the local machine. It does not provide user authentication; the deployment is designed for a single local user rather than a shared or internet-facing server. Workspace path validation reduces the risk of a file tool escaping its selected root. Desktop tools use named application handlers instead of accepting arbitrary shell commands. Mathematical expressions are parsed by a restricted evaluator.

Local operation does not mean all project activity is offline from first launch. `start.bat` installs Python packages and `setup_assets.ps1` downloads missing runtime, model, Whisper, or Piper assets. Once installed, the UI assets and local inference path can work without internet. SQLite files are not encrypted by the application; Windows account and disk protections remain relevant.

## 3.6 User-interface design

The frontend is built with HTML, JavaScript, a locally bundled Tailwind stylesheet, local fonts, and VEDA icons. It contains a workspace and history sidebar, a conversation area, a message composer, model controls, settings, and dialogs for selecting folders and importing files. Window resizing adjusts layout sizes, including narrow windows. Dark and light themes are available. Chat exports preserve Markdown and code formatting.

### 3.6.1 Captured application screens

The following screenshots were supplied from the VEDA Windows application. They document the visible interface at capture time. Cropped control screenshots show individual UI elements; they are not substitutes for full-workflow test evidence.

![Figure 4. VEDA home screen with workspace sidebar and local model status](screenshots/home-screen.png)

*Figure 6. Home screen, selected workspace, and Local model status.*

![Figure 5. Workspace file list](screenshots/workspace-files-sidebar.png)

*Figure 7. Workspace sidebar showing files and chat history.*

![Figure 6. Chart output from the supplied North, South, and West values](screenshots/chart-output.png)

*Figure 8. Bar chart output showing the supplied values North 12, South 8, and West 15.*

![Figure 7. Chat options menu](screenshots/chat-options-menu.png)

*Figure 9. Chat options menu with settings and export actions.*

![Figure 8. Message composer controls](screenshots/message-composer.png)

*Figure 10. Message composer with model selection, Think mode, and local status.*

![Figure 9. Model switcher with Vision control](screenshots/model-vision-controls.png)

*Figure 11. Model switcher and Vision toggle.*

![Figure 10. AI provider settings](screenshots/ai-provider-settings.png)

*Figure 12. Provider settings screen. The Cloud API option shown here is a settings view and does not establish a working cloud connection.*

![Figure 11. General settings with speech-language controls](screenshots/speech-theme-settings.png)

*Figure 13. General preferences, Whisper readiness, and speech-language selection.*

![Figure 12. Model readiness panel](screenshots/model-readiness.png)

*Figure 14. Backend, speech, and local model readiness as displayed at capture time.*

![Figure 15. Notepad showing a summary file](screenshots/notepad-summary-output.png)

*Figure 15. A summary file open in Notepad. The screenshot proves only that this text was visible; it does not establish which operation generated it.*

![Figure 16. Workspace file read with the file contents shown in chat](screenshots/workspace-file-read.png)

*Figure 16. The workspace file-read conversation and `hello.py` contents visible in Notepad.*

![Figure 17. Chat answer explaining the five Vs of management](screenshots/chat-general-knowledge.png)

*Figure 17. General-knowledge response displayed in the chat interface.*

![Figure 18. Chat answer defining data analytics](screenshots/chat-data-analytics-explanation.png)

*Figure 18. Data-analytics explanation displayed in the chat interface.*

![Figure 19. Python file creation response and file open in Notepad](screenshots/python-file-creation.png)

*Figure 19. A response to a request to create `for.py`, with the file visible in Notepad.*

Remove paths and personal information that should not appear in a public report. The report still needs the approved architecture/workflow diagrams and screenshots of a verified successful file operation before formal submission.

# 4. Implementation

## 4.1 Technology stack

**Table 5. Main implementation modules**

| Component | Technology or file | Responsibility |
|---|---|---|
| API and orchestration | FastAPI, `app/app.py` | HTTP routes, request validation, database access, chat/model integration |
| Database | Python `sqlite3`, SQLite FTS5 | Workspace metadata, conversations, workflow plans, prompt skills, bounded agent-run history, and full-text index |
| Local language model | llama.cpp `llama-server`, GGUF | Local prompt generation through an HTTP interface [4] |
| Frontend | HTML, JavaScript, locally compiled Tailwind CSS | Chat, settings including MCP setup, workspace tree, file dialogs, response display |
| Retrieval | `tool/rag.py` | File discovery, supported extraction, chunking, indexing, search |
| MCP integration | `app/mcp_server.py`, `/api/mcp/config` | Copyable host configuration and local stdio server with read-only workspace listing, indexed search, and file reading |
| Request understanding | `tool/intent_router.py` | Selects relevant tool families from natural-language requests |
| Workflow | `tool/workflow.py`, `app/app.py` | Validates and executes bounded multi-step tasks; persists reusable plans locally and runs file tasks only in a selected workspace |
| Prompt skills | `app/app.py`, `frontend/app.js` | Stores local plain-language instructions and applies them to chat only when explicitly selected |
| Agent planning | `app/app.py`, `frontend/app.js` | Produces a six-step maximum preview, requires explicit approval before execution, and stores summary-only local run history |
| File and project tools | `tool/rag.py`, `tool/project_summary.py` | Workspace search, read/write operations, document extraction and summaries |
| Math and charts | `tool/math_tools.py`, `tool/visualization.py` | Safe arithmetic, statistics, and charts from supplied data |
| Desktop operations | `tool/windows.py`, `tool/system_tools.py`, `tool/quick_settings.ps1` | Allowlisted application opening, local system details, and Windows controls |
| Response formatting | `tool/response_formatter.py` | Normalises Markdown and structured tool output |
| Speech | faster-whisper and Piper packages/assets | Offline speech transcription and response synthesis |
| Setup and lifecycle | `start.bat`, `setup_assets.ps1`, `launch_veda.ps1`, `stop.bat`, `stop_veda.ps1` | Environment setup, asset download, background launch, and stop |

FastAPI exposes an OpenAPI schema and interactive API documentation; its route definitions use typed request and response handling [2]. The local model server uses llama.cpp, which provides HTTP endpoints for local GGUF model inference [4].

## 4.2 Workspace retrieval and document handling

VEDA keeps folder discovery separate from content indexing to avoid forcing a full indexing pass at every workspace selection. When automatic retrieval identifies a project-related prompt, the backend indexes the selected workspace if its index is incomplete and searches for up to five relevant chunks. Extracted text is stored in SQLite FTS5, which provides full-text matching through SQLite's virtual-table extension [3]. The user can also request an explicit index rebuild through settings.

Selectable PDF text is extracted locally with `pypdf`. DOCX and XLSX content is read from Office Open XML containers. Scanned PDFs need OCR, which the current project does not include. Images can be attached for vision questions only when a compatible vision projector is configured and enabled.

## 4.3 Natural-language tools

The intent router selects only relevant tool schemas for requests. The model can ask the backend to perform a supported operation, and the backend executes it and returns a structured result. The workflow tool executes multiple task steps in order, such as preparing a file and opening it in an approved application. Reusable plans are stored in the local SQLite database, capped at 10 steps, validated on save and run, and require confirmation in the interface. File paths are relative to the selected workspace and reject absolute paths and parent-directory traversal. The workflow engine stops at the first failed step and does not grant arbitrary command execution. If a requested file creation has no selected workspace, the project rejects that operation rather than quietly writing into its own data folder.

The math tool evaluates permitted arithmetic operations without Python `eval`. Statistics operate on values provided by the user or read from an accessible workspace file. The visualization tool validates chart values and labels against its input data before returning chart output.

### Read-only MCP access

The optional stdio MCP server lets a compatible host list workspace names, search an already-built RAG index, and read UTF-8 files through VEDA's loopback API. The Settings → MCP Integration panel displays the current VS Code host entry and its three read-only tools. The external MCP host launches and manages its own connection; VEDA does not claim that a host is connected. The server exposes no write, shell, or desktop-control tools, and file access remains workspace-bound. Since the connected host receives workspace excerpts and file contents, users should connect only hosts they trust and review that host's model-provider privacy settings.

### Local prompt skills

Users can create and edit local plain-language skill instructions, then explicitly select a skill for chat. Only the selected skill's name, description, and instructions are added to that request; skills are not automatically chosen, cannot grant tools or override VEDA restrictions, and are never executed as code. Skills are stored in the local database and included in data exports.

### Bounded planner-executor and starter library

The planner makes one structured proposal of at most six existing workflow actions. The interface displays each action and proposed file content before asking the user to approve execution. Plans do not run during generation; VEDA performs no automatic retries or replanning, and execution stops at the first failed step. The planner excludes actions whose generated content would not be reviewable before approval. Its request is sent to the configured AI provider, as disclosed in the interface.

The starter library seeds ten editable prompt skills for code explanations, project guidance, writing review, debugging, document summaries, study tutoring, tabular-data analysis, focused test design, milestone planning, and release notes. It also seeds seven create-only workspace templates for project checklists, meeting notes, bug reports, test plans, study plans, release readiness, and project handoffs. Pack upgrades add only the entries introduced by that version, without restoring deleted starters or overwriting existing customizations. The composer also provides reusable prompts for explanations, debugging, test design, and meeting-note summaries. Up to 50 completed run summaries are retained locally; active plans are bounded to 10 at a time, and full task content is removed after approval or cancellation. The data export includes reusable workflows, prompt skills, and agent run summaries.

## 4.4 Model and speech setup

The Windows setup script creates a project virtual environment, installs the packages in `requirements.txt`, and checks for the llama.cpp runtime and model assets. The current default chat asset is a Qwen3.5 2B Q4_K_M GGUF file, approximately 1.3 GB. Model files and runtime binaries are deliberately excluded from Git; setup downloads them separately. The optional vision projector remains unloaded unless Vision mode is enabled.

Microphone transcription uses faster-whisper with the multilingual `tiny` model for English, Hindi, and Marathi. faster-whisper is an implementation of Whisper using CTranslate2 [5]. Response read-aloud uses Piper voice assets for those three languages. Speech model weights and Piper voice files are local after their first successful download.

## 4.5 API route groups

**Table 6. API route groups**

| Route group | Example routes | Purpose |
|---|---|---|
| Health and bootstrap | `GET /api/health`, `GET /api/bootstrap` | Runtime and application startup status |
| Workspaces | `GET/POST/DELETE /api/workspaces` | Workspace registration and lifecycle |
| Folder selection | `POST /api/dialog/select-folder` | Native local folder picker |
| Workspace files | `/api/workspaces/{id}/browse`, `file-operation`, `import-files` | Browse, import, and operate on files |
| Desktop actions | `POST /api/desktop/action` | Open supported applications or folders |
| Conversations | `/api/conversations` and message subroutes | Chat history, revise, and deletion |
| Chat | `POST /api/chat`, `POST /v1/chat/completions` | VEDA chat and OpenAI-compatible local route |
| Agent runs | `/api/agent-runs/plan`, `/approve`, `/cancel`, and history routes | Bounded plan preview, explicit execution approval, and local run summaries |
| Models and runtime | `/api/models`, `/api/runtime/start`, `/api/runtime/stop`, `/api/runtime/vision` | Model library and inference lifecycle |
| Retrieval | `/api/rag/index/{id}`, `/api/rag/status/{id}`, `/api/rag/search` | Indexing and workspace search |
| Speech | `/api/audio/transcribe`, `/api/audio/speak` | Local speech input and output |

## 4.6 Project organisation

The root `README.md` describes installation, use, and configuration. The `app/` directory contains the FastAPI application. The `tool/` directory contains specialised tool modules and Windows helpers. The `frontend/` directory contains the static interface and licensed assets. `docs/` contains the RCUB reference and this implementation-based report. `test/` contains the automated tests. The `.gitignore` excludes the virtual environment, local application data, downloaded model files, runtime binaries, and temporary asset downloads.

# 5. Testing and evaluation

## 5.1 Test approach

The automated suite uses Python's `unittest` framework to exercise workspace, chat, file, model, math, visualization, desktop-tool, workflow-plan, MCP, prompt-skill, and bounded-agent behaviour. The tests use temporary workspace data and controlled model responses to validate application logic without requiring an actual model generation for each case. This gives repeatable checks for route and tool behaviour, but it does not replace usability testing on target computers or live inference measurements.

## 5.2 Test environment and result

**Historical baseline date:** 13 December 2026
**Current verification date:** 14 December 2026
**Python:** 3.14.10 in the project virtual environment  
**Dated baseline:** 38 tests run; 38 passed; 0 failed. The exact output and baseline coverage matrix are in the [VEDA Test Report](test-reports/VEDA-Test-Report-2026-12-13.md).
**Current verification:** 64 tests run; 64 passed; 0 failed. This includes RAG, provider, workflow-plan, MCP, prompt-skill, and Piper module-launch regression coverage; v1-to-v3 and v2-to-v3 starter-pack upgrades; planner limits and path/action validation; approval gating; interrupted-run recovery; summary-only run history; and export inclusion.
**Additional checks:** `pip check` reported no broken requirements. Four PowerShell scripts parsed successfully: `launch_veda.ps1`, `setup_assets.ps1`, `stop_veda.ps1`, and `tool/quick_settings.ps1`. `node --check frontend/app.js` passed during the related frontend verification.

The dated baseline could not independently reach `/api/health` because that review environment denied local socket access. The current running VEDA instance returned a healthy status with the local model ready. A disposable-workspace smoke test passed live create/read/append/edit/copy/move/delete operations and rejected a parent-directory traversal attempt with HTTP 400. After fixing explicit `read_workspace_file` routing, the live local model read a temporary file and returned its exact marker. A temporary chat after restart also returned the requested exact model marker.

The browser showed the MCP Integration settings panel, its current VS Code stdio configuration, and three read-only tools; copying the configuration reported success. A live stdio MCP client listed the three tools, listed the temporary workspace, and read its marker without exposing write tools. A Calculator launch through the Windows action endpoint returned success and a new process was observed and closed; Notepad was already running and was left untouched. Quick Settings were not changed.

The Piper Windows console launcher exited without generating a file; invoking the installed Python module fixed the backend. The live speech endpoint returned a WAV, and Whisper successfully transcribed Piper-generated English audio. A live microphone capture was stopped before upload; no ambient recording was submitted. Browser checks confirmed actionable permission-denial guidance, consistent Edit controls for skills and workflow plans, visible Edit/Run plan actions on a narrow layout, and working edit dialogs. These are bounded local smoke checks, not full speech-quality, PDF, remote-provider, external MCP-host, accessibility, or second-computer acceptance.

## 5.3 Automated coverage summary

**Table 7. Automated test result summary**

| Test area | Representative verified behaviour | Result |
|---|---|---|
| Workspace scan and lifecycle | File listing, refresh, workspace/chat deletion, selected-folder handling | Passed |
| File safety and import | Import, create/read/edit/delete, boundary checks, copy/move conflict handling | Passed |
| Retrieval and documents | RAG indexing, PDF-summary tool orchestration with mocked extraction, DOCX/XLSX extraction, source handling | Passed |
| Chat and model behaviour | Tool selection, context overflow retry, think mode, model startup selection, vision preference | Passed |
| Workflow and Windows actions | Multi-step execution, Notepad task routing, application allowlist, Quick Settings result reporting | Passed |
| Prompt skills | CRUD and validation, local export, explicit application to chat only | Passed |
| Bounded planner | Six-step plan validation, workspace path protections, explicit approval, cancellation, and summary-only history | Passed |
| Starter library | Initial seed and upgrade add-ons preserve existing edits and deletions | Passed |
| Math and visualization | Safe arithmetic, statistics, chart routing with supplied values | Passed |
| Response quality safeguards | Avoids invented file inventories and unverified workspace file mentions | Passed |
| **Total** | **Automated suite: 64 tests** | **64 passed** |

These results describe automated tests only. Attach the saved test output or screenshots as an appendix if the supervisor requires evidence. The report does not claim all possible Windows devices, installed applications, local models, or input documents have been manually tested.

The automated PDF-summary test uses mocked PDF extraction and mocked model replies. It does not establish that a real PDF is extracted and summarised successfully. The matching end-to-end acceptance test remains unrun and must not be reported as passing based only on the unit test. See the [test report](test-reports/VEDA-Test-Report-2026-12-13.md).

## 5.4 Acceptance checks to execute on the submission computer

The following acceptance checks are recommended before the academic demonstration. Record the actual date, Windows version, hardware, model file, expected result, actual result, pass/fail status, and screenshot or log for each run.

| ID | Procedure | Expected result |
|---|---|---|
| AT-01 | Start VEDA using `start.bat` from a clean project copy with network access | Dependencies/assets are installed or clearly reported; API starts in background and GUI opens |
| AT-02 | Stop VEDA using `stop.bat` | VEDA-managed API/model processes stop; unrelated applications remain open |
| AT-03 | Select an empty folder as a workspace and ask VEDA to create a named text or Python file | The file is created inside that folder and appears after refresh |
| AT-04 | Ask a question about a text file in the selected workspace | Retrieved answer is grounded in the file and identifies its source |
| AT-05 | Ask a general question with a workspace selected | The assistant answers from model knowledge without inventing file citations |
| AT-06 | Request copy and move operations, including an existing destination | Valid operations remain inside the workspace; existing destination is not overwritten |
| AT-07 | Request a chart from a small supplied dataset | Chart labels and values match the supplied data |
| AT-08 | Use microphone input and read a response in English, Hindi, and Marathi | Speech features work for installed voices/models and show a clear unavailable status if an asset is missing |
| AT-09 | Resize the app to a narrow window and scroll settings | Composer does not cover chat content; settings controls remain accessible |
| AT-10 | Disconnect the internet after setup and restart the GUI | Local UI assets load; local inference works when the runtime/model assets are available |

Do not mark these checks as passed until they have actually been performed on the intended machine.

## 5.5 Evaluation and limitations

The tests support the conclusion that core application logic for workspace safety, file operations, retrieval, conversation handling, local-model request preparation, and selected tools behaves as expected in controlled tests. They do not provide a measured response-time comparison, model accuracy study, security penetration test, or broad hardware compatibility evaluation. Local language-model responses can still be incorrect. Search quality depends on supported extraction and textual overlap with the user's question. Model performance depends on the chosen GGUF quantisation and computer hardware.

The API has no authentication and should not be exposed beyond the local machine without a separate security design. Local database records are not encrypted by VEDA. The OpenAI-compatible request path has mocked-response coverage, but a live remote provider has not been acceptance-tested. Scanned-PDF OCR, broader file extraction, cross-platform desktop automation, and hardware-specific benchmark data remain outside the verified implementation.

# 6. Conclusion and future work

VEDA AI integrates local language-model chat, optional OpenAI-compatible inference, workspace-aware retrieval, reusable bounded workflow plans, user-invoked local prompt skills, a user-approved bounded planner-executor, a read-only MCP interface with a copyable settings panel, and file and desktop tools. Its design keeps local inference available by default, separates project data from user-selected workspace output, and provides setup scripts for the backend, model runtime, speech assets, and graphical interface. The automated test suite currently passes all 64 tests included in the repository.

The next improvements should be selected after user testing and supervisor review. Useful areas include live provider acceptance testing, recording reproducible startup and GUI evidence, measuring model response time on documented hardware, improving OCR and document coverage, expanding accessibility and interface testing, reviewing local data protection, and documenting exact model and third-party license terms used for a release.

## 6.1 Future enhancements

1. Add automated GUI tests for startup, narrow-window layout, and common user journeys.
2. Add optional OCR for scanned PDFs and broader office/document parsing after evaluating library and data-handling requirements.
3. Add benchmark tooling that records hardware, model quantisation, prompt length, and generation settings.
4. Add database backup and export controls, and document data-retention behaviour.
5. Improve status and recovery messaging when model, speech, or runtime assets are missing.
6. Evaluate authentication and access controls before supporting any non-local deployment.
7. Complete the college-specific diagrams, screenshots, test evidence, and formatting required for the final dissertation.

# 7. References

Use the reference style required by the college. The numbered format below is a working list and may need conversion.

1. Rani Channamma University, Belagavi. *The Course Structure and Syllabus of Undergraduate B.C.A. Programme, State Education Policy, Academic Year 2026–27 and Onwards*. Project Work, course SEPBCASPEP 6.6. [Official syllabus PDF](https://rcub.ac.in/uploads/pdf/Syllabus/UG_SEP_Syllabus_1_to_6/BCA.pdf).
2. FastAPI. *First Steps*. [Official documentation](https://fastapi.tiangolo.com/tutorial/first-steps/).
3. SQLite. *FTS5 Extension*. [Official documentation](https://www.sqlite.org/fts5.html).
4. ggml-org. *llama.cpp HTTP Server*. [Official server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).
5. SYSTRAN. *faster-whisper: Faster Whisper Transcription with CTranslate2*. [Project repository](https://github.com/SYSTRAN/faster-whisper).
6. VEDA AI source code, tests, README, setup scripts, and third-party notices in this project repository. Record the release commit or archive version used for the submitted report.

# Appendix A: Setup and operation

1. Install Python 3.11 or newer on Windows.
2. Extract or clone the VEDA project folder to a writable local path.
3. Run `start.bat`. On a first run with internet access, it creates `.venv`, installs `requirements.txt`, and attempts to download missing runtime, model, and speech assets.
4. Wait for the VEDA application window and verify `http://127.0.0.1:8000/api/health` locally.
5. Select or create a workspace. Start or confirm a local model in Settings if one was not selected automatically.
6. Use the composer to ask a question or request a supported workspace operation.
7. Run `stop.bat` to stop VEDA's managed background services.

The `requirements.txt` file contains Python packages. llama.cpp, GGUF weights, Whisper weights, and Piper voices are runtime assets downloaded by `setup_assets.ps1`; they are not installed as Python requirements. Model and voice assets are excluded from Git and may be large or subject to separate licenses. Consult `README.md`, `models/README.md`, and `llama-server/README.md` for configuration and asset sources.

# Appendix B: Submission evidence checklist

- [x] Enter the supplied student name, USN, college, and department.
- [ ] Add the project guide's name and designation, and fill in approved title and submission dates.
- [ ] Insert the college-approved title page, certificate, declaration, and acknowledgement.
- [ ] Add an approved system context diagram, use-case model, workflow or sequence diagram, and database diagram where required.
- [x] Add genuine UI screenshots with captions; treat screenshots as visible-interface evidence, not proof of backend success.
- [ ] Add a verified successful file-operation screenshot and end-to-end PDF summary evidence if those functions are included in the final demonstration.
- [x] Preserve the automated test output and summary in the [test report](test-reports/VEDA-Test-Report-2026-12-13.md).
- [ ] Complete the manual acceptance-test table with actual results and screenshots from the submission computer.
- [ ] Record the test computer's Windows version, CPU, memory, GPU, Python version, model name, and model quantisation.
- [ ] Measure performance only with a recorded method and actual results; do not estimate or invent values.
- [ ] Add the project's actual schedule, group responsibilities, supervisor feedback, and project approvals.
- [ ] Confirm report length, margins, typography, binding, citation style, and required digital format with the college.
- [ ] Recheck third-party software, font, model, and voice attribution and license conditions before public distribution.
- [ ] Remove unresolved placeholders and verify the final exported PDF page by page.
