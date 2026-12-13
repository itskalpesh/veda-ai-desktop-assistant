"""Workspace and local agent checks for VEDA."""

from __future__ import annotations

import importlib
import os
import shutil
import tempfile
import unittest
import uuid
import json
import io
import zipfile
from pathlib import Path
from unittest.mock import patch
from starlette.datastructures import UploadFile
from tool.visualization import build_chart_payload


TEST_TEMP_ROOT = Path(__file__).resolve().parents[1] / ".venv" / "Temp"
TEST_TEMP_ROOT.mkdir(parents=True, exist_ok=True)
TEST_DATA_ROOT = Path(tempfile.mkdtemp(prefix="veda-runtime-", dir=TEST_TEMP_ROOT))
os.environ["VEDA_DATA_DIR"] = str(TEST_DATA_ROOT / "data")
veda = importlib.import_module("app.app")


class WorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="workspace-", dir=TEST_DATA_ROOT)
        self.root = Path(self.temp.name)
        (self.root / "readme.md").write_text("# VEDA\nworkspace text for indexing", encoding="utf-8")
        (self.root / "asset.bin").write_bytes(b"\x00\x01")
        self.workspace = veda.create_workspace(veda.WorkspaceCreate(name=f"Test {uuid.uuid4().hex[:8]}", path=str(self.root)))
        self.workspace_id = self.workspace["id"]

    def tearDown(self) -> None:
        veda.delete_workspace(self.workspace_id)
        self.temp.cleanup()

    def test_folder_scan_lists_all_files_and_rag_index_is_explicit(self) -> None:
        self.assertEqual({item["name"] for item in self.workspace["files"]}, {"readme.md", "asset.bin"})
        indexed = veda.index_workspace(self.workspace_id)
        self.assertEqual(indexed["files_indexed"], 1)

    def test_refresh_finds_new_and_hidden_files_without_reindexing(self) -> None:
        (self.root / ".env.example").write_text("KEY=value", encoding="utf-8")
        (self.root / "nested").mkdir()
        (self.root / "nested" / "new.py").write_text("print(1)", encoding="utf-8")
        veda.refresh_workspace_files(self.workspace_id)
        names = {item["name"] for item in veda.get_workspace(self.workspace_id)["files"]}
        self.assertEqual(names, {"readme.md", "asset.bin", ".env.example", "nested/new.py"})

    def test_file_picker_import_copies_and_indexes_selected_files(self) -> None:
        file = tempfile.SpooledTemporaryFile()
        file.write(b"distinctive searchable workspace phrase")
        file.seek(0)
        upload = UploadFile(filename="picked.md", file=file)
        result = veda.import_workspace_files(self.workspace_id, [upload])
        file.close()
        self.assertEqual((self.root / "picked.md").read_bytes(), b"distinctive searchable workspace phrase")
        self.assertIn("picked.md", {item["name"] for item in result["files"]})
        self.assertTrue(veda.search_workspace_rag(self.workspace_id, "distinctive searchable"))

    def test_file_picker_can_select_existing_workspace_file_to_index(self) -> None:
        file = tempfile.SpooledTemporaryFile()
        file.write((self.root / "readme.md").read_bytes())
        file.seek(0)
        result = veda.import_workspace_files(self.workspace_id, [UploadFile(filename="readme.md", file=file)])
        file.close()
        self.assertEqual(len([item for item in result["files"] if item["name"] == "readme.md"]), 1)
        self.assertTrue(veda.search_workspace_rag(self.workspace_id, "workspace text"))

    def test_legacy_add_and_remove_file_routes_change_disk(self) -> None:
        added = veda.add_workspace_file(self.workspace_id, veda.WorkspaceFileCreate(name="new.py"))
        self.assertTrue((self.root / "new.py").is_file())
        veda.delete_workspace_file(self.workspace_id, added["id"])
        self.assertFalse((self.root / "new.py").exists())

    def test_file_operations_and_workspace_boundary(self) -> None:
        operation = veda.workspace_file_operation
        operation(self.workspace_id, veda.FileOperation(path="src", operation="mkdir"))
        operation(self.workspace_id, veda.FileOperation(path="src/calc.py", operation="write", content="print(1)"))
        self.assertEqual((self.root / "src" / "calc.py").read_text(encoding="utf-8"), "print(1)")
        operation(self.workspace_id, veda.FileOperation(path="src/calc.py", operation="append", content="\nprint(2)"))
        operation(self.workspace_id, veda.FileOperation(path="src/calc.py", operation="edit", find="print(2)", replace="print(3)"))
        result = operation(self.workspace_id, veda.FileOperation(path="src/calc.py", operation="read"))
        self.assertEqual(result["content"], "print(1)\nprint(3)")
        with self.assertRaises(veda.HTTPException) as error:
            operation(self.workspace_id, veda.FileOperation(path="../outside.txt", operation="write", content="no"))
        self.assertEqual(error.exception.status_code, 400)
        self.assertTrue(veda.search_workspace_rag(self.workspace_id, "print"))
        operation(self.workspace_id, veda.FileOperation(path="src/calc.py", operation="delete"))
        self.assertFalse((self.root / "src" / "calc.py").exists())
        self.assertFalse(veda.search_workspace_rag(self.workspace_id, "print"))

    def test_workspace_files_can_be_copied_and_moved_safely(self) -> None:
        operation = veda.workspace_file_operation
        (self.root / "move-me.md").write_text("distinctive move index phrase", encoding="utf-8")
        copied = operation(self.workspace_id, veda.FileOperation(path="move-me.md", operation="copy", destination="copies"))
        self.assertTrue((self.root / "copies" / "move-me.md").is_file())
        self.assertEqual(copied["destination"], "copies/move-me.md")
        moved = operation(self.workspace_id, veda.FileOperation(path="copies/move-me.md", operation="move", destination="archive/renamed.md"))
        self.assertFalse((self.root / "copies" / "move-me.md").exists())
        self.assertTrue((self.root / "archive" / "renamed.md").is_file())
        self.assertIn("archive/renamed.md", {item["path"] for item in veda.search_workspace_rag(self.workspace_id, "distinctive move index")})
        with self.assertRaises(veda.HTTPException) as error:
            operation(self.workspace_id, veda.FileOperation(path="move-me.md", operation="copy", destination="archive/renamed.md"))
        self.assertEqual(error.exception.status_code, 409)

    def test_docx_and_xlsx_are_extracted_for_rag(self) -> None:
        docx = io.BytesIO()
        with zipfile.ZipFile(docx, "w") as package:
            package.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Office searchable phrase</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(veda._extract_rag_text(Path("note.docx"), docx.getvalue()), "Office searchable phrase")
        xlsx = io.BytesIO()
        with zipfile.ZipFile(xlsx, "w") as package:
            package.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Results" sheetId="1" r:id="rId1"/></sheets></workbook>')
            package.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            package.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Revenue</t></is></c><c r="B1"><v>42</v></c></row></sheetData></worksheet>')
        extracted = veda._extract_rag_text(Path("stats.xlsx"), xlsx.getvalue())
        self.assertIn("Sheet: Results", extracted)
        self.assertIn("B1=42", extracted)

    def test_safe_math_and_statistics_tools(self) -> None:
        from tool.math_tools import analyze, calculate
        self.assertEqual(calculate("(2 + 3) * 4")["result"], 20)
        self.assertEqual(analyze([2, 4, 6])["mean"], 4)
        with self.assertRaises(ValueError):
            calculate("__import__('os').system('whoami')")
        with self.assertRaises(ValueError):
            calculate("2 ** 999999")

    def test_natural_language_routes_file_app_move_copy_and_math(self) -> None:
        cases = {
            "Open report.xlsx in Excel": "open_workspace_file_in_app",
            "Copy report.docx to archive": "copy_workspace_file",
            "Move report.py to scripts": "move_workspace_file",
            "Calculate 23 * 17": "calculate_expression",
        }
        for prompt, expected in cases.items():
            names = {tool["function"]["name"] for tool in veda.workspace_tools_for_prompt(prompt)}
            self.assertIn(expected, names, prompt)

    def test_workspace_and_chat_deletion(self) -> None:
        chat = veda.create_conversation(veda.ConversationCreate(title="remove me", workspace_id=self.workspace_id))
        veda.delete_conversation(chat["id"])
        self.assertNotIn(chat["id"], {item["id"] for item in veda.list_conversations()})
        veda.delete_workspace(self.workspace_id)
        self.assertIsNone(veda.get_workspace(self.workspace_id))
        self.workspace_id = "already-deleted"

    def test_conversation_summaries_load_messages_on_demand(self) -> None:
        chat = veda.create_conversation(veda.ConversationCreate(title="lazy history", workspace_id=self.workspace_id))
        with veda.connect_db() as connection:
            for role, content in (("user", "first"), ("assistant", "second")):
                connection.execute(
                    "INSERT INTO messages(id, conversation_id, role, content, created_at) VALUES(?, ?, ?, ?, ?)",
                    (veda.new_id("msg"), chat["id"], role, content, veda.utc_now()),
                )

        summary = next(item for item in veda.list_conversations() if item["id"] == chat["id"])
        self.assertNotIn("messages", summary)
        detail = veda.get_conversation_detail(chat["id"])
        self.assertEqual([item["text"] for item in detail["messages"]], ["first", "second"])
        veda.delete_conversation(chat["id"])

    def test_chat_executes_local_model_workspace_tool_calls(self) -> None:
        replies = iter([
            ({"content": None, "tool_calls": [{"id": "call-1", "type": "function", "function": {
                "name": "create_workspace_file",
                "arguments": '{"path":"answer.txt","content":"written by VEDA"}',
            }}]}, "mock-model"),
            ({"content": "Created `answer.txt` in this workspace.", "tool_calls": []}, "mock-model"),
        ])
        request = veda.ChatRequest(workspace_id=self.workspace_id, prompt="Create answer.txt", think_mode=False)
        with patch.object(veda.runtime, "health_check", return_value=True), patch.object(
            veda, "_call_llama_response", side_effect=lambda *args, **kwargs: next(replies)
        ):
            result = veda.chat(request)
        self.assertEqual((self.root / "answer.txt").read_text(encoding="utf-8"), "written by VEDA")
        self.assertIn("answer.txt", [item["name"] for item in result["workspace_files"]])
        self.assertIn("Created", result["assistant"]["content"])

    def test_chat_prompt_prevents_invented_workspace_file_lists(self) -> None:
        captured: dict[str, object] = {}

        def model_call(messages: list[dict[str, object]], *_args: object, **kwargs: object) -> tuple[dict[str, object], str]:
            captured["system"] = messages[0]["content"]
            captured["tools"] = kwargs.get("tools")
            return {"content": "Hello!", "tool_calls": []}, "mock-model"

        request = veda.ChatRequest(prompt="hi", temporary=True)
        with patch.object(veda.runtime, "health_check", return_value=True), patch.object(
            veda, "_call_llama_response", side_effect=model_call
        ):
            result = veda.chat(request)
        self.assertEqual(result["assistant"]["content"], "Hello!")
        system = str(captured["system"])
        self.assertIn("Never invent file names, paths, contents", system)
        self.assertIn("Never add an unsolicited workspace or file inventory", system)
        self.assertIsNone(captured["tools"])

    def test_data_classification_prompt_separates_classification_axes(self) -> None:
        captured: dict[str, object] = {}

        def model_call(messages: list[dict[str, object]], *_args: object, **_kwargs: object) -> tuple[dict[str, object], str]:
            captured["system"] = messages[0]["content"]
            return {"content": "Common dimensions include structure and sensitivity.", "tool_calls": []}, "mock-model"

        with patch.object(veda.runtime, "health_check", return_value=True), patch.object(
            veda, "_call_llama_response", side_effect=model_call
        ):
            veda.chat(veda.ChatRequest(prompt="list classification of data", temporary=True))
        system = str(captured["system"])
        self.assertIn("structure (structured, semi-structured, unstructured)", system)
        self.assertIn("processing stage (raw, processed, derived)", system)

    def test_unverified_workspace_file_mentions_are_removed(self) -> None:
        answer = (
            "Hello!\n\n*workspace_files*:\n"
            "• /workspace/files/README.md: System documentation\n"
            "• /workspace/config/settings.yaml: Model settings"
        )
        self.assertEqual(veda._remove_unverified_workspace_references(answer), "Hello!")
        classification = "Structured data (e.g. `workspace_files`) is stored in tables."
        self.assertEqual(
            veda._remove_unverified_workspace_references(classification),
            "Structured data is stored in tables.",
        )

    def test_chat_retries_context_overflow_with_compacted_history(self) -> None:
        history = [
            {"role": "user" if index % 2 == 0 else "assistant", "content": f"history-{index}: " + ("long context " * 500)}
            for index in range(12)
        ]
        request = veda.ChatRequest(prompt="What is the summary?", temporary=True, history=history)
        call_lengths: list[int] = []

        def model_call(messages: list[dict[str, object]], *_args: object, **_kwargs: object) -> tuple[dict[str, object], str]:
            call_lengths.append(sum(len(str(message.get("content") or "")) for message in messages))
            if len(call_lengths) == 1:
                raise veda.HTTPException(status_code=502, detail="Context size has been exceeded.")
            return {"content": "Here is the summary.", "tool_calls": []}, "mock-model"

        with patch.object(veda.runtime, "health_check", return_value=True), patch.object(
            veda, "_call_llama_response", side_effect=model_call
        ):
            result = veda.chat(request)
        self.assertEqual(len(call_lengths), 2)
        self.assertLess(call_lengths[1], call_lengths[0])
        self.assertEqual(result["assistant"]["content"], "Here is the summary.")

    def test_think_mode_controls_llama_reasoning_and_output_budget(self) -> None:
        class FakeResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"choices":[{"message":{"role":"assistant","content":"ok"}}],"model":"mock-model"}'

        for think_mode, expected_effort, expected_tokens in ((False, "none", 512), (True, "low", 1024)):
            with self.subTest(think_mode=think_mode), patch.object(veda.runtime, "health_check", return_value=True), patch.object(
                veda, "urlopen", return_value=FakeResponse()
            ) as mock_urlopen:
                veda._call_llama_response([], "mock-model", 0.6, think_mode=think_mode)
                request = mock_urlopen.call_args.args[0]
                payload = __import__("json").loads(request.data)
                self.assertEqual(payload["reasoning_effort"], expected_effort)
                self.assertEqual(payload["max_tokens"], expected_tokens)

    def test_startup_selects_last_model_or_only_available_model(self) -> None:
        first = self.root / "first.gguf"
        second = self.root / "second.gguf"
        first.touch(); second.touch()
        single, context = veda.startup_model_selection({}, [{"path": str(first)}])
        self.assertEqual(single, first.resolve())
        self.assertEqual(context, 4096)
        saved, context = veda.startup_model_selection({"last_model": str(second), "context_size": 8192}, [{"path": str(first)}, {"path": str(second)}])
        self.assertEqual(saved, second.resolve())
        self.assertEqual(context, 8192)
        missing, _ = veda.startup_model_selection({}, [{"path": str(first)}, {"path": str(second)}])
        self.assertIsNone(missing)

    def test_vision_projector_is_only_passed_when_enabled(self) -> None:
        model = veda.MODELS_DIR / "qwen3.5-2b-Q4_K_M.gguf"
        projector = veda.MODELS_DIR / "mmproj-qwen3.5-2b-F16.gguf"
        self.assertEqual(veda.LlamaRuntime.find_mmproj(model), projector.resolve())
        inventory_paths = {item["path"] for item in veda.model_inventory()}
        self.assertIn(str(model.resolve()), inventory_paths)
        self.assertNotIn(str(projector.resolve()), inventory_paths)

        class FakeProcess:
            stdout = None

            def poll(self):
                return None

        for enabled in (False, True):
            instance = veda.LlamaRuntime()
            with self.subTest(vision_enabled=enabled), patch.object(instance, "health_check", side_effect=[False, False]), patch.object(
                veda.subprocess, "Popen", return_value=FakeProcess()
            ) as popen, patch.object(veda, "DATA_DIR", self.root / f"settings-{enabled}"):
                (self.root / f"settings-{enabled}").mkdir()
                instance.start(model, 4096, enabled)
                command = popen.call_args.args[0]
                self.assertEqual("--mmproj" in command, enabled)
                self.assertEqual(instance.mmproj_path == projector.resolve(), enabled)

    def test_vision_preference_is_saved_without_loading_a_projector(self) -> None:
        previous = veda.runtime.vision_enabled
        settings_dir = self.root / "vision-settings"
        settings_dir.mkdir()
        try:
            with patch.object(veda, "DATA_DIR", settings_dir), patch.object(
                veda.runtime, "status", side_effect=lambda: {
                    "state": "stopped", "ready": False, "managed_by_veda": False,
                    "vision_enabled": veda.runtime.vision_enabled,
                }
            ):
                result = veda.set_runtime_vision(veda.VisionPreference(vision_enabled=True))
                settings = json.loads((settings_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertTrue(result["vision_enabled"])
            self.assertTrue(settings["vision_enabled"])
            self.assertIsNone(veda.runtime.mmproj_path)
        finally:
            veda.runtime.vision_enabled = previous

    def test_tool_schemas_are_selected_for_file_requests_only(self) -> None:
        self.assertIsNone(veda.workspace_tools_for_prompt("hi"))
        tools = veda.workspace_tools_for_prompt("Create calculator.py with a simple calculator")
        self.assertIn("create_workspace_file", {item["function"]["name"] for item in tools})
        self.assertIsNone(veda.workspace_tools_for_prompt("Show me Python code for a calculator"))

    def test_workflow_tool_runs_file_steps_in_order(self) -> None:
        result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
            "tasks": [
                {"action": "create_file", "path": "hello.py", "content": "print('hello')"},
                {"action": "append_file", "path": "hello.py", "content": "\nprint('world')"},
                {"action": "read_file", "path": "hello.py"},
            ]
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["completed"], 3)
        self.assertEqual((self.root / "hello.py").read_text(encoding="utf-8"), "print('hello')\nprint('world')")
        self.assertIn("Workflow results", result["formatted_summary"])

    def test_notepad_workflow_creates_and_opens_workspace_note(self) -> None:
        with patch.object(veda, "open_windows_app", return_value={"ok": True, "app": "notepad"}) as open_app:
            result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "path": "notes/ai-features.txt", "text": "AI features"}]
            })
        self.assertTrue(result["ok"])
        self.assertEqual((self.root / "notes" / "ai-features.txt").read_text(encoding="utf-8"), "AI features")
        open_app.assert_called_once_with("notepad", self.root / "notes" / "ai-features.txt")

    def test_desktop_workflow_tools_are_available_without_workspace(self) -> None:
        tools = veda.workspace_tools_for_prompt("open notepad and add text about AI features", has_workspace=False)
        names = {item["function"]["name"] for item in tools}
        self.assertIn("execute_workflow", names)
        self.assertNotIn("open_desktop_app", names)
        self.assertNotIn("create_workspace_file", names)

    def test_notepad_write_text_intent_is_detected_without_workspace(self) -> None:
        tools = veda.workspace_tools_for_prompt(
            "Open Notepad and add text inside it about AI features.", has_workspace=False
        )
        self.assertIn("execute_workflow", {item["function"]["name"] for item in tools})

    def test_notepad_code_request_selects_workflow_without_workspace(self) -> None:
        tools = veda.workspace_tools_for_prompt(
            "Open Notepad and write a Python hello program inside Notepad.", has_workspace=False
        )
        names = {item["function"]["name"] for item in tools}
        self.assertIn("execute_workflow", names)
        self.assertNotIn("open_desktop_app", names)

    def test_natural_language_variants_route_to_expected_tools(self) -> None:
        create = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "Could you please put hello.py in my selected folder and print Hello five times?", has_workspace=True
        )}
        self.assertIn("create_workspace_file", create)

        project_question = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "I want to understand what this project does.", has_workspace=True
        )}
        self.assertIn("read_workspace_file", project_question)

        how_to = veda.workspace_tools_for_prompt("How do I create a Python file?", has_workspace=True)
        self.assertIsNone(how_to)

        app_open = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "Please launch Calculator", has_workspace=False
        )}
        self.assertIn("open_desktop_app", app_open)

        summary = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "In my selected workspace, create a summary.md about the purpose of this project.", has_workspace=True
        )}
        self.assertEqual(summary, {"create_workspace_summary"})

    def test_local_system_and_path_requests_select_specific_tools(self) -> None:
        examples = {
            "display system info": "get_system_info",
            "info directory info": "list_local_directory",
            "E:/ total files & list those files": "list_local_directory",
            "find code.png": "find_local_files",
            "find images": "find_local_files",
            "open E:/QwenAi": "open_local_path",
            "open E:/QwenAi in vscode": "open_local_path",
            "Show current time": "get_current_time",
            "turn on battery saver": "set_quick_setting",
            "turn Wi-Fi off": "set_quick_setting",
            "enable Bluetooth": "set_quick_setting",
            "turn on mobile hotspot": "set_quick_setting",
            "volume +10": "adjust_system_volume",
            "volume -5": "adjust_system_volume",
        }
        for prompt, expected in examples.items():
            with self.subTest(prompt=prompt):
                names = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(prompt)}
                self.assertIn(expected, names)
        image_search = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "Find images in my selected workspace"
        )}
        self.assertEqual(image_search, {"find_local_files"})
        drive_listing = {item["function"]["name"] for item in veda.workspace_tools_for_prompt("E:/ total files & list those files")}
        self.assertNotIn("list_workspace_files", drive_listing)

    def test_local_directory_tools_list_count_and_find(self) -> None:
        (self.root / "code.png").write_bytes(b"image")
        (self.root / "nested").mkdir()
        (self.root / "nested" / "hello.py").write_text("print('hello')", encoding="utf-8")
        result = veda._execute_workspace_ai_tool(self.workspace_id, "list_local_directory", {"recursive": True})
        self.assertEqual(result["total_files"], 4)  # readme, asset, image, and nested source
        self.assertEqual(result["total_folders"], 1)
        found = veda._execute_workspace_ai_tool(self.workspace_id, "find_local_files", {"name": "code.png"})
        self.assertEqual(len(found["matches"]), 1)
        self.assertTrue(found["workspace_evidence"])
        images = veda._execute_workspace_ai_tool(self.workspace_id, "find_local_files", {"category": "image"})
        self.assertEqual(len(images["matches"]), 1)
        all_files = veda._execute_workspace_ai_tool(self.workspace_id, "find_local_files", {})
        self.assertEqual(all_files["scanned_files"], 4)
        with self.assertRaises(ValueError):
            veda._execute_workspace_ai_tool(self.workspace_id, "list_local_directory", {"path": "../"})

    def test_system_time_and_info_tools_return_local_values(self) -> None:
        clock = veda._execute_workspace_ai_tool("", "get_current_time", {})
        info = veda._execute_workspace_ai_tool("", "get_system_info", {})
        self.assertTrue(clock["time"])
        self.assertTrue(clock["timezone"])
        self.assertTrue(info["operating_system"])

    def test_quick_setting_helper_reports_only_confirmed_switches(self) -> None:
        completed = __import__("subprocess").CompletedProcess([], 0, stdout=json.dumps({
            "ok": True, "completed": True, "changed": True, "target": "wifi", "state": "off"
        }), stderr="")
        with patch("tool.system_tools.subprocess.run", return_value=completed) as run:
            result = veda._execute_workspace_ai_tool("", "set_quick_setting", {"target": "wifi", "state": "off"})
        self.assertTrue(result["completed"])
        self.assertEqual(result["state"], "off")
        self.assertIn("quick_settings.ps1", run.call_args.args[0][6])

    def test_ai_can_read_pdf_and_create_summary_in_selected_workspace(self) -> None:
        (self.root / "R-1.pdf").write_bytes(b"test pdf bytes")
        with patch.object(veda, "_extract_rag_text", return_value="Data Analytics with R Programming. This unit explains analytics and data classification."):
            read = veda._execute_workspace_ai_tool(
                self.workspace_id, "read_workspace_file", {"path": "R-1.pdf"}
            )
            self.assertIn("data classification", read["content"].casefold())
            (self.root / "summary.md").write_text("# Summary\n\n*", encoding="utf-8")

            with patch.object(
                veda,
                "_call_llama_response",
                side_effect=[
                    ({"content": "# Summary\n\n- Incomplete*"}, "mock-model"),
                    ({"content": "# Project Summary\n\nThis unit introduces data analytics using R and explains core data types and uses.\n\nSources: R-1.pdf"}, "mock-model"),
                ],
            ) as summary_call:
                result = veda._execute_workspace_ai_tool(
                    self.workspace_id,
                    "create_workspace_summary",
                    {"path": "summary.md"},
                    user_request="Create a summary about R-1.pdf",
                    model="mock-model",
                )
        saved = (self.root / "summary.md").read_text(encoding="utf-8")
        self.assertTrue(result["ok"])
        self.assertEqual(result["path"], "summary.md")
        self.assertIn("data analytics using R", saved)
        self.assertIn("- `R-1.pdf`", saved)
        self.assertNotIn("/workspace/", saved)
        summary_call.assert_called()  # The malformed first draft was retried.

    def test_chart_intent_routes_and_uses_only_prompt_data(self) -> None:
        tools = veda.workspace_tools_for_prompt(
            "Create a bar chart from this data (label, value): North, 12; South, 8; West, 15.",
            has_workspace=False,
        )
        names = {item["function"]["name"] for item in tools}
        self.assertIn("visualize_data", names)
        chart = build_chart_payload({
            "title": "Regional totals",
            "items": [{"label": "North", "value": 12}, {"label": "South", "value": 8}, {"label": "West", "value": 15}],
        }, "Create a bar chart from this data (label, value): North, 12; South, 8; West, 15.")
        self.assertEqual([item["value"] for item in chart["items"]], [12, 8, 15])
        with self.assertRaisesRegex(ValueError, "must come from"):
            build_chart_payload({
                "title": "Invented",
                "items": [{"label": "North", "value": 999}, {"label": "South", "value": 8}],
            }, "North, 12; South, 8")

    def test_notepad_code_placeholder_is_replaced_with_source_code(self) -> None:
        requested = "Open Notepad and write a Python hello program inside Notepad."
        with patch.object(
            veda,
            "_call_llama_response",
            return_value=({"content": '```python\nprint("Hello, world!")\n```'}, "mock-model"),
        ) as draft_call, patch.object(veda, "open_windows_app", return_value={"ok": True, "app": "notepad"}):
            result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "text": "I have opened Notepad. You can now type the Python hello program."}]
            }, user_request=requested, model="mock-model")
        notes = list((self.root / "notes").glob("*.py"))
        self.assertTrue(result["ok"])
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].read_text(encoding="utf-8"), 'print("Hello, world!")')
        draft_call.assert_called_once()

    def test_notepad_file_creation_without_workspace_is_rejected(self) -> None:
        notes_root = self.root / "veda-data"
        with patch.object(veda, "DATA_DIR", notes_root):
            result = veda._execute_workspace_ai_tool("", "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "path": "ai-features.txt", "text": "Local RAG and file tools"}]
            })
        self.assertFalse(result["ok"])
        self.assertIn("Select a workspace", result["steps"][0]["error"])
        self.assertFalse(notes_root.exists())

    def test_notepad_replaces_generic_placeholder_with_current_topic_draft(self) -> None:
        requested = "Open Notepad and add text inside it about AI features."
        with patch.object(
            veda,
            "_call_llama_response",
            return_value=({"content": "VEDA offers local chat, workspace retrieval, file tools, and safe desktop workflows."}, "mock-model"),
        ) as draft_call, patch.object(veda, "open_windows_app", return_value={"ok": True, "app": "notepad"}):
            result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "path": "ai-features.txt", "text": "python\nsimple\ncode"}]
            }, user_request=requested, model="mock-model")
        note = self.root / "ai-features.txt"
        self.assertTrue(result["ok"])
        self.assertIn("workspace retrieval", note.read_text(encoding="utf-8"))
        draft_call.assert_called_once()
        self.assertFalse(veda._notepad_text_needs_draft("This exact text", "Write this exact text in Notepad"))
        self.assertEqual(
            veda._clean_notepad_draft('Open Notepad and save this as "ai.txt":\n\n"AI can learn patterns and assist people."'),
            "AI can learn patterns and assist people.",
        )

    def test_formatter_and_windows_allowlist(self) -> None:
        self.assertEqual(veda.format_response("## Hello\r\n\r\n\r\nText"), "## Hello\n\nText")
        commands: list[list[str]] = []
        veda.open_windows_app("calculator", is_windows=True, popen=lambda args, **kwargs: commands.append(args))
        self.assertEqual(commands, [["calc.exe"]])
        with self.assertRaises(ValueError):
            veda.open_windows_app("powershell", is_windows=True, popen=lambda *_args, **_kwargs: None)


def tearDownModule() -> None:
    shutil.rmtree(TEST_DATA_ROOT, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
