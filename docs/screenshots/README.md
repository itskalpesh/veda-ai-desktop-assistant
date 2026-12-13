# Project Screenshot Evidence

These PNG files are captures of VEDA's Windows interface, supplied for the RCUB project report. They document visible UI state; they do not independently prove a backend operation passed. The automated test transcript and test scope are recorded separately in [the VEDA test report](../test-reports/VEDA-Test-Report-2026-12-13.md).

| Image | Evidence shown | Use and qualification |
|---|---|---|
| [00-home-screen.png](00-home-screen.png) | VEDA home screen with the workspace sidebar and Local model status | Main application screen |
| [01-chart-output.png](01-chart-output.png) | Bar chart with North 12, South 8, and West 15 | Chart display; the prompt and labels are visible |
| [02-workspace-files-sidebar.png](02-workspace-files-sidebar.png) | Workspace file list and chat list | Cropped sidebar view |
| [03-chat-options-menu.png](03-chat-options-menu.png) | Chat options, model readiness, settings, and export menu | Cropped menu view |
| [04-message-composer.png](04-message-composer.png) | Composer, model selector, Think status, and Local badge | Cropped composer view |
| [05-model-switcher-vision.png](05-model-switcher-vision.png) | Model picker and Vision toggle state | Cropped model-menu view |
| [06-settings-ai-provider.png](06-settings-ai-provider.png) | Local GGUF and Cloud API provider settings | Shows the settings UI only; it does not prove Cloud API connectivity |
| [07-settings-general-speech.png](07-settings-general-speech.png) | Theme, Whisper status, speech-language controls | Settings UI visible at capture time |
| [08-settings-model-readiness.png](08-settings-model-readiness.png) | Backend, Whisper, Piper, and local model readiness | Runtime status view at capture time |
| [09-pdf-summary-chat-diagnostic.png](09-pdf-summary-chat-diagnostic.png) | Chat response declining to read `R-1.pdf` | Diagnostic/negative evidence; do not report this as a successful PDF summary test |
| [10-notepad-summary-output.png](10-notepad-summary-output.png) | `summary.md` text open in Notepad | Visible output only; this image alone does not establish which operation created the file |

The PDF conversation and Notepad output images should not be combined into a single passing end-to-end claim. Re-run the workflow with a clean sample PDF, capture the actual prompt, successful response with source, and resulting file, then replace or supplement these diagnostic images if the report needs to demonstrate PDF summarisation.
