# VEDA AI Test Report

**Execution date:** 13 December 2026  
**Scope:** Automated repository test suite and setup checks  
**Result:** 38 tests passed, 0 failed

## Test environment

| Item | Recorded value |
|---|---|
| Operating system | Windows |
| Python | 3.14.10 |
| Interpreter | Project virtual environment at `.venv` |
| Test framework | Python `unittest` |
| Test module | `test/test_veda_workspaces.py` |
| Command | `python -m unittest discover -s test -v` |

The full verbose output is preserved in [unittest-results-2026-12-13.txt](unittest-results-2026-12-13.txt). The test run completed with exit code 0 and reported 38 tests run, followed by `OK`.

## Results by feature area

| Feature area | Verified behaviour | Result |
|---|---|---|
| Workspace discovery | Folder scanning, refresh, hidden/dependency handling, and workspace lifecycle | Passed |
| File operations | Workspace-boundary validation, import, create/read/edit/delete, safe copy/move | Passed |
| Retrieval and documents | RAG indexing, source handling, mocked PDF-summary tool path, DOCX and XLSX extraction | Passed |
| Conversation handling | Chat/workspace deletion, deferred message loading, context-overflow retry | Passed |
| Model controls | Startup model selection, Think mode request behavior, projector opt-in | Passed |
| Tool selection and workflows | Natural-language routing, bounded tool schemas, ordered workflow steps | Passed |
| Windows actions | Allowlisted app actions, Notepad workflows, confirmed Quick Settings reporting | Passed |
| Math and charts | Restricted arithmetic, statistics, chart use of supplied values | Passed |
| Response safeguards | No invented workspace inventories or unverified file references | Passed |
| **Total** | **38 automated tests** | **38 passed** |

**PDF test qualification:** `test_ai_can_read_pdf_and_create_summary_in_selected_workspace` replaces the PDF extractor and model response with mocks. It verifies tool orchestration and file output, not extraction of a real PDF. The [diagnostic screenshot](../screenshots/09-pdf-summary-chat-diagnostic.png) records a real conversation where VEDA declined to read `R-1.pdf`; therefore, the end-to-end PDF-summary workflow remains unverified and must not be reported as passing based only on the unit test.

## Additional setup checks

- `pip check` reported no broken requirements in the project virtual environment.
- PowerShell parsing passed for `launch_veda.ps1`, `setup_assets.ps1`, the updated `stop_veda.ps1`, and `tool/quick_settings.ps1`.
- `node --check frontend/app.js` passed.

## Live Windows startup and chat check

After the automated run, VEDA was started with `start.bat` on the Windows project machine. The first shutdown check exposed an orphaned project-local llama-server process left from an earlier API run. `stop_veda.ps1` was updated to stop a model process only when its executable, configured local port, and model directory match this VEDA installation.

- `start.bat` completed its asset check and launched the GUI without opening a terminal window.
- `GET /api/health`, `GET /api/bootstrap`, and `GET /api/models` returned HTTP 200. The saved Qwen GGUF model auto-loaded with `ready: true` and `managed_by_veda: true`; Whisper and Piper reported ready, including English, Hindi, and Marathi voices.
- The VEDA window loaded in Edge. In a temporary, unsaved chat, the model returned the exact requested response before and after a full stop/restart.
- The updated `stop.bat` closed ports 8000 and 8081 and removed the server PID file. A subsequent `start.bat` restarted the API and model successfully.
- After the fix, all 38 automated tests passed again, `pip check` found no broken requirements, PowerShell parsing passed, and `node --check frontend/app.js` passed.

This live run verifies startup and a basic local-model reply. It is not a clean installation on a second computer, a full GUI acceptance run, or a speech-quality test.

## Checks not included in this result

These remain unverified:

- Manual clean-install and first-run asset downloads on a second Windows computer.
- Full GUI acceptance testing across window sizes and multiple Windows versions.
- Actual model quality, response latency, throughput, memory, and GPU benchmarks.
- Microphone and speaker acceptance tests for English, Hindi, and Marathi.
- OCR for scanned PDFs; OCR is not implemented in the current project.

## Recommended acceptance tests for RCUB evidence

Execute these on the computer used for the demonstration. Record the real OS build, hardware, selected model, date, actual result, and a genuine screenshot or log. Do not change a status to Pass before running the procedure.

| ID | Test | Expected evidence | Status |
|---|---|---|---|
| AT-01 | Start VEDA using `start.bat` | GUI home screen, HTTP 200 health/bootstrap/model endpoints, saved model ready | Passed on the project Windows machine; second-computer install not tested |
| AT-02 | Stop VEDA using `stop.bat` | API and verified VEDA model ports close; PID file is removed | Passed after fixing orphaned model cleanup |
| AT-03 | Create a file in a selected workspace by chat request | User prompt, assistant confirmation, and file visible in the chosen folder | Not run in this report |
| AT-04 | Ask a question answered from an indexed workspace file | Answer with the actual source file shown | Not run in this report |
| AT-05 | Copy and move files, including a destination conflict | Result and proof that an existing destination is not overwritten | Not run in this report |
| AT-06 | Generate a chart from a small supplied data set | Chart output with matching labels and values | Not run in this report |
| AT-07 | Use voice input and response read-aloud | Results for each installed language voice | Not run in this report |
| AT-08 | Resize to a narrow window and inspect settings/chat scrolling | Screenshot showing usable controls and no composer overlap | Not run in this report |
| AT-09 | Disconnect internet after assets are installed and start VEDA | Local UI and local inference status | Not run in this report |
| AT-10 | Summarise a real selectable-text PDF in a selected workspace | Accurate summary with the actual PDF cited and output file saved | Not run in this report; a captured conversation shows a refusal |

## Conclusion

The automated suite and the recorded live startup/chat/shutdown run provide evidence for the behaviours listed above. They do not establish successful installation on every target machine or replace the remaining RCUB demonstration, manual acceptance tests, screenshots, or supervisor review.
