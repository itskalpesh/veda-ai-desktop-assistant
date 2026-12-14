# Project Screenshot Evidence

These PNG files are captures of VEDA's Windows interface, supplied for the RCUB project report. They document visible UI state; they do not independently prove a backend operation passed. The automated test transcript and test scope are recorded separately in [the VEDA test report](../test-reports/VEDA-Test-Report-2026-12-13.md).

| Image | Evidence shown | Use and qualification |
|---|---|---|
| [home-screen.png](home-screen.png) | VEDA home screen with the workspace sidebar and Local model status | Main application screen |
| [chart-output.png](chart-output.png) | Bar chart with North 12, South 8, and West 15 | Chart display; the prompt and labels are visible |
| [workspace-files-sidebar.png](workspace-files-sidebar.png) | Workspace file list and chat list | Cropped sidebar view |
| [chat-options-menu.png](chat-options-menu.png) | Chat options, model readiness, settings, and export menu | Cropped menu view |
| [message-composer.png](message-composer.png) | Composer, model selector, Think status, and Local badge | Cropped composer view |
| [model-vision-controls.png](model-vision-controls.png) | Model picker and Vision toggle state | Cropped model-menu view |
| [ai-provider-settings.png](ai-provider-settings.png) | Local GGUF and earlier Cloud API settings UI | Captured before OpenAI-compatible provider support; the screenshot does not prove connectivity |
| [speech-theme-settings.png](speech-theme-settings.png) | Theme, Whisper status, speech-language controls | Settings UI visible at capture time |
| [model-readiness.png](model-readiness.png) | Backend, Whisper, Piper, and local model readiness | Runtime status view at capture time |
| [notepad-summary-output.png](notepad-summary-output.png) | `summary.md` text open in Notepad | Visible output only; this image alone does not establish which operation created the file |
| [workspace-file-read.png](workspace-file-read.png) | Workspace file-read conversation with `hello.py` contents and Notepad visible | UI capture; not independent backend verification |
| [chat-general-knowledge.png](chat-general-knowledge.png) | Chat response explaining the five Vs of management | General chat UI capture |
| [chat-data-analytics-explanation.png](chat-data-analytics-explanation.png) | Chat response defining data analytics and its core steps | General chat UI capture |
| [python-file-creation.png](python-file-creation.png) | Response creating `for.py`, with the file open in Notepad | UI capture; not independent backend verification |

All captures show visible UI state and should be treated as illustrative evidence, not standalone proof that an operation passed. The real PDF-summary workflow remains unverified; the automated PDF-summary test uses mocked extraction and model responses.
