"""Workspace and local agent checks for VEDA."""

from __future__ import annotations

import importlib
import os
import shutil
import sqlite3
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

    def test_rag_search_diversifies_redundant_chunks(self) -> None:
        repeated = "alpha beta gamma delta epsilon zeta"
        (self.root / "first.md").write_text(repeated, encoding="utf-8")
        (self.root / "duplicate.md").write_text(repeated, encoding="utf-8")
        (self.root / "different.md").write_text("alpha beta unique topic lambda theta", encoding="utf-8")
        veda.index_workspace(self.workspace_id)

        results = veda.search_workspace_rag(self.workspace_id, "alpha beta", limit=2)

        self.assertEqual(len(results), 2)
        self.assertEqual(set(results[0]), {"path", "chunk", "excerpt"})
        self.assertNotEqual(results[0]["path"], results[1]["path"])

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
        result = analyze([4, 8, 10, 14])
        self.assertEqual(result["mean"], 9)
        self.assertAlmostEqual(result["population_standard_deviation"], 13 ** 0.5)
        self.assertAlmostEqual(result["sample_standard_deviation"], (52 / 3) ** 0.5)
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

    def test_named_workspace_file_read_skips_broad_rag_retrieval(self) -> None:
        from tool.intent_router import should_use_workspace_rag
        prompt = "In my selected workspace, read hello.py and show its exact contents."
        self.assertFalse(should_use_workspace_rag(prompt))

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

    def test_openai_compatible_provider_saves_configuration_without_api_key(self) -> None:
        old_api_key = veda.PROVIDER_API_KEY
        try:
            with tempfile.TemporaryDirectory(dir=TEST_DATA_ROOT) as settings_dir, patch.object(
                veda, "DATA_DIR", Path(settings_dir)
            ):
                veda.PROVIDER_API_KEY = ""
                result = veda.configure_provider(veda.ProviderSettingsUpdate(
                    mode="openai_compatible",
                    base_url="https://api.example.test/v1",
                    model="example-model",
                    api_key="test-secret",
                ))
                saved = json.loads((Path(settings_dir) / "settings.json").read_text(encoding="utf-8"))
                self.assertEqual(result["mode"], "openai_compatible")
                self.assertTrue(result["api_key_configured"])
                self.assertEqual(saved["provider"]["model"], "example-model")
                self.assertNotIn("api_key", saved)
                self.assertNotIn("test-secret", json.dumps(saved))
                retained = veda.configure_provider(veda.ProviderSettingsUpdate(
                    mode="openai_compatible",
                    base_url="https://api.example.test/v1",
                    model="example-model",
                ))
                self.assertTrue(retained["api_key_configured"])
                local = veda.configure_provider(veda.ProviderSettingsUpdate(mode="local"))
                self.assertFalse(local["api_key_configured"])
        finally:
            veda.PROVIDER_API_KEY = old_api_key

    def test_openai_compatible_provider_requires_https_for_remote_urls(self) -> None:
        with self.assertRaises(veda.HTTPException) as error:
            veda._validate_openai_compatible_base_url("http://provider.example.test/v1")
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(
            veda._validate_openai_compatible_base_url("http://127.0.0.1:8080/v1"),
            "http://127.0.0.1:8080/v1",
        )

    def test_openai_compatible_provider_sends_chat_and_tool_requests(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def read(self, _limit: int) -> bytes:
                return b'{"choices":[{"message":{"role":"assistant","content":null,"tool_calls":[{"id":"call-1"}]}}],"model":"example-model"}'

        old_api_key = veda.PROVIDER_API_KEY
        try:
            with tempfile.TemporaryDirectory(dir=TEST_DATA_ROOT) as settings_dir, patch.object(
                veda, "DATA_DIR", Path(settings_dir)
            ):
                veda.PROVIDER_API_KEY = ""
                veda.configure_provider(veda.ProviderSettingsUpdate(
                    mode="openai_compatible",
                    base_url="https://api.example.test/v1",
                    model="example-model",
                    api_key="test-secret",
                ))
                with patch.object(veda, "_open_provider_request", return_value=FakeResponse()) as open_request, patch.object(
                    veda.runtime, "health_check"
                ) as local_health:
                    message, model = veda._call_llama_response(
                        [{"role": "user", "content": "hello"}],
                        "ignored-local-model",
                        0.4,
                        tools=[{"type": "function"}],
                    )
                request = open_request.call_args.args[0]
                request_payload = json.loads(request.data)
                self.assertEqual(request.full_url, "https://api.example.test/v1/chat/completions")
                self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
                self.assertEqual(request_payload["model"], "example-model")
                self.assertIn("tools", request_payload)
                self.assertEqual(model, "example-model")
                self.assertEqual(message["tool_calls"], [{"id": "call-1"}])
                local_health.assert_not_called()
        finally:
            veda.PROVIDER_API_KEY = old_api_key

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

    def test_piper_uses_python_module_instead_of_windows_launcher(self) -> None:
        voice_path = self.root / "voice.onnx"
        voice_path.touch()
        Path(f"{voice_path}.json").write_text("{}", encoding="utf-8")
        output_path = self.root / "speech.wav"

        def fake_run(command: list[str], **_kwargs: object) -> object:
            output_path.write_bytes(b"RIFFtest")
            return veda.subprocess.CompletedProcess(command, 0, "", "")

        with patch.dict(veda.os.environ, {"VEDA_PIPER_EXE": ""}), patch.object(
            veda.importlib.util, "find_spec", side_effect=lambda name: object() if name == "piper_tts" else None
        ), patch.object(veda.shutil, "which", return_value="piper.exe") as which, patch.object(
            veda, "PIPER_VOICE_PATHS", {"en": voice_path}
        ), patch.object(veda.subprocess, "run", side_effect=fake_run) as run:
            veda._synthesize_speech("Hello", output_path, "en")

        command = run.call_args.args[0]
        self.assertEqual(command[:3], [veda.sys.executable, "-m", "piper_tts"])
        self.assertTrue(output_path.is_file())
        which.assert_not_called()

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

    def test_prompt_skill_crud_and_validation(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        payload = veda.PromptSkillPayload(
            name=f"Skill {suffix}",
            description="Explain a concept",
            instructions="Use a short definition and one clear example.",
        )
        created = veda.create_prompt_skill(payload)
        try:
            self.assertEqual(created["instructions"], payload.instructions)
            self.assertIn(created["id"], {item["id"] for item in veda.get_prompt_skills()})
            exported = json.loads(veda.export_data().body)
            self.assertIn(created["id"], {item["id"] for item in exported["prompt_skills"]})
            with self.assertRaises(veda.HTTPException) as duplicate:
                veda.create_prompt_skill(payload)
            self.assertEqual(duplicate.exception.status_code, 409)

            updated = veda.update_prompt_skill(created["id"], veda.PromptSkillPayload(
                name=f"Updated skill {suffix}",
                description="Updated description",
                instructions="Explain with numbered steps.",
            ))
            self.assertEqual(updated["description"], "Updated description")
            self.assertEqual(updated["instructions"], "Explain with numbered steps.")

            with self.assertRaises(veda.HTTPException) as empty_instructions:
                veda.create_prompt_skill(veda.PromptSkillPayload(
                    name=f"Empty skill {suffix}",
                    instructions="   ",
                ))
            self.assertEqual(empty_instructions.exception.status_code, 422)

            veda.delete_prompt_skill(created["id"])
            with self.assertRaises(veda.HTTPException) as missing:
                veda.update_prompt_skill(created["id"], payload)
            self.assertEqual(missing.exception.status_code, 404)
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM prompt_skills WHERE id = ?", (created["id"],))

    def test_starter_skills_and_workflow_plans_are_seeded_once(self) -> None:
        expected_skills = {
            "Explain code clearly",
            "Workspace project guide",
            "Review writing",
            "Debug an error",
            "Summarize a document",
            "Study tutor",
            "Analyze tabular data",
            "Design focused tests",
            "Plan a project milestone",
            "Prepare release notes",
        }
        expected_plans = {
            "Create a project checklist",
            "Create a meeting notes template",
            "Create a bug report template",
            "Create a test plan template",
            "Create a study plan template",
            "Create a release checklist",
            "Create a project handoff template",
        }
        for plan_id, _, _, tasks in (
            veda.STARTER_WORKFLOW_PLANS
            + veda.STARTER_WORKFLOW_PLAN_ADDITIONS_V2
            + veda.STARTER_WORKFLOW_PLAN_ADDITIONS
        ):
            with self.subTest(plan=plan_id):
                self.assertEqual(veda.validate_workflow_tasks(tasks), tasks)
                self.assertTrue(all(task["action"] == "create_file" for task in tasks))
        skills_before = {skill["name"] for skill in veda.get_prompt_skills()}
        plans_before = {plan["name"] for plan in veda.get_workflow_plans()}
        self.assertTrue(expected_skills.issubset(skills_before))
        self.assertTrue(expected_plans.issubset(plans_before))

        with veda.connect_db() as connection:
            veda._seed_starter_content(connection)

        self.assertEqual({skill["name"] for skill in veda.get_prompt_skills()}, skills_before)
        self.assertEqual({plan["name"] for plan in veda.get_workflow_plans()}, plans_before)

    def test_mcp_config_uses_current_interpreter_and_read_only_server_entry(self) -> None:
        result = veda.get_mcp_config()
        server = result["configuration"]["servers"]["veda"]

        self.assertEqual(result["transport"], "stdio")
        self.assertTrue(result["host_managed"])
        self.assertEqual(server["type"], "stdio")
        self.assertEqual(server["command"], veda.sys.executable)
        self.assertEqual(server["args"], ["-m", "app.mcp_server"])
        self.assertEqual(server["cwd"], str(veda.ROOT_DIR))
        self.assertEqual(
            result["tools"],
            ["list_workspaces", "search_workspace", "read_workspace_file"],
        )

    def test_starter_pack_upgrade_preserves_existing_customizations_and_deletions(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE prompt_skills (
                id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT, instructions TEXT,
                created_at TEXT, updated_at TEXT
            );
            CREATE TABLE workflow_plans (
                id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT, tasks_json TEXT,
                created_at TEXT, updated_at TEXT
            );
            CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )
        now = veda.utc_now()
        for skill_id, name, description, instructions in (
            veda.STARTER_PROMPT_SKILLS + veda.STARTER_PROMPT_SKILL_ADDITIONS_V2
        ):
            connection.execute(
                "INSERT INTO prompt_skills VALUES (?, ?, ?, ?, ?, ?)",
                (skill_id, name, description, instructions, now, now),
            )
        for plan_id, name, description, tasks in (
            veda.STARTER_WORKFLOW_PLANS + veda.STARTER_WORKFLOW_PLAN_ADDITIONS_V2
        ):
            connection.execute(
                "INSERT INTO workflow_plans VALUES (?, ?, ?, ?, ?, ?)",
                (plan_id, name, description, json.dumps(tasks), now, now),
            )
        connection.execute(
            "INSERT INTO app_metadata VALUES ('starter_pack_version', ?)",
            (veda.STARTER_PACK_VERSION_V2,),
        )
        connection.execute(
            "UPDATE prompt_skills SET instructions = ? WHERE id = ?",
            ("My customized instructions", "starter-skill-explain-code-v1"),
        )
        connection.execute(
            "DELETE FROM prompt_skills WHERE id = ?",
            ("starter-skill-project-guide-v1",),
        )
        connection.execute(
            "DELETE FROM prompt_skills WHERE id = ?",
            ("starter-skill-data-analysis-v2",),
        )
        connection.execute(
            "UPDATE workflow_plans SET description = ? WHERE id = ?",
            ("My customized plan", "starter-plan-project-checklist-v1"),
        )
        connection.execute(
            "DELETE FROM workflow_plans WHERE id = ?",
            ("starter-plan-meeting-notes-v1",),
        )
        connection.execute(
            "DELETE FROM workflow_plans WHERE id = ?",
            ("starter-plan-study-plan-v2",),
        )

        try:
            veda._seed_starter_content(connection)

            edited_skill = connection.execute(
                "SELECT instructions FROM prompt_skills WHERE id = ?",
                ("starter-skill-explain-code-v1",),
            ).fetchone()
            self.assertEqual(edited_skill["instructions"], "My customized instructions")
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM prompt_skills WHERE id = ?",
                ("starter-skill-project-guide-v1",),
            ).fetchone())
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM prompt_skills WHERE id = ?",
                ("starter-skill-data-analysis-v2",),
            ).fetchone())
            edited_plan = connection.execute(
                "SELECT description FROM workflow_plans WHERE id = ?",
                ("starter-plan-project-checklist-v1",),
            ).fetchone()
            self.assertEqual(edited_plan["description"], "My customized plan")
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM workflow_plans WHERE id = ?",
                ("starter-plan-meeting-notes-v1",),
            ).fetchone())
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM workflow_plans WHERE id = ?",
                ("starter-plan-study-plan-v2",),
            ).fetchone())
            for skill_id, *_ in veda.STARTER_PROMPT_SKILL_ADDITIONS:
                self.assertIsNotNone(connection.execute(
                    "SELECT 1 FROM prompt_skills WHERE id = ?", (skill_id,)
                ).fetchone())
            for plan_id, *_ in veda.STARTER_WORKFLOW_PLAN_ADDITIONS:
                self.assertIsNotNone(connection.execute(
                    "SELECT 1 FROM workflow_plans WHERE id = ?", (plan_id,)
                ).fetchone())

            added_skill_id = veda.STARTER_PROMPT_SKILL_ADDITIONS[0][0]
            connection.execute("DELETE FROM prompt_skills WHERE id = ?", (added_skill_id,))
            veda._seed_starter_content(connection)
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM prompt_skills WHERE id = ?", (added_skill_id,)
            ).fetchone())
        finally:
            connection.close()

    def test_starter_pack_upgrade_from_v1_adds_all_later_entries(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE prompt_skills (
                id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT, instructions TEXT,
                created_at TEXT, updated_at TEXT
            );
            CREATE TABLE workflow_plans (
                id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT, tasks_json TEXT,
                created_at TEXT, updated_at TEXT
            );
            CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )
        now = veda.utc_now()
        for skill_id, name, description, instructions in veda.STARTER_PROMPT_SKILLS:
            connection.execute(
                "INSERT INTO prompt_skills VALUES (?, ?, ?, ?, ?, ?)",
                (skill_id, name, description, instructions, now, now),
            )
        for plan_id, name, description, tasks in veda.STARTER_WORKFLOW_PLANS:
            connection.execute(
                "INSERT INTO workflow_plans VALUES (?, ?, ?, ?, ?, ?)",
                (plan_id, name, description, json.dumps(tasks), now, now),
            )
        connection.execute(
            "INSERT INTO app_metadata VALUES ('starter_pack_version', ?)",
            (veda.STARTER_PACK_VERSION_V1,),
        )
        connection.execute(
            "UPDATE prompt_skills SET instructions = ? WHERE id = ?",
            ("My v1 customization", "starter-skill-explain-code-v1"),
        )
        connection.execute(
            "DELETE FROM workflow_plans WHERE id = ?",
            ("starter-plan-meeting-notes-v1",),
        )

        try:
            veda._seed_starter_content(connection)

            edited_skill = connection.execute(
                "SELECT instructions FROM prompt_skills WHERE id = ?",
                ("starter-skill-explain-code-v1",),
            ).fetchone()
            self.assertEqual(edited_skill["instructions"], "My v1 customization")
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM workflow_plans WHERE id = ?",
                ("starter-plan-meeting-notes-v1",),
            ).fetchone())
            for skill_id, *_ in (
                veda.STARTER_PROMPT_SKILL_ADDITIONS_V2
                + veda.STARTER_PROMPT_SKILL_ADDITIONS
            ):
                self.assertIsNotNone(connection.execute(
                    "SELECT 1 FROM prompt_skills WHERE id = ?", (skill_id,)
                ).fetchone())
            for plan_id, *_ in (
                veda.STARTER_WORKFLOW_PLAN_ADDITIONS_V2
                + veda.STARTER_WORKFLOW_PLAN_ADDITIONS
            ):
                self.assertIsNotNone(connection.execute(
                    "SELECT 1 FROM workflow_plans WHERE id = ?", (plan_id,)
                ).fetchone())
        finally:
            connection.close()

    def test_agent_planning_requires_explicit_approval_and_saves_summary_history(self) -> None:
        task_content = "Write a concise project overview."
        proposed_tasks = [{
            "action": "create_file",
            "path": "AGENT-OVERVIEW.md",
            "content": task_content,
        }]
        planned_response = {
            "tool_calls": [{
                "id": "plan-1",
                "type": "function",
                "function": {
                    "name": "propose_workflow",
                    "arguments": json.dumps({"tasks": proposed_tasks}),
                },
            }]
        }
        with patch.object(veda, "_call_llama_response", return_value=(planned_response, "mock-model")) as planner:
            run = veda.plan_agent_run(veda.AgentPlanRequest(
                request="Create an overview file",
                workspace_id=self.workspace_id,
                model="mock-model",
            ))
        try:
            self.assertEqual(run["status"], "awaiting_approval")
            self.assertEqual(run["tasks"], proposed_tasks)
            self.assertFalse((self.root / "AGENT-OVERVIEW.md").exists())
            planner.assert_called_once()

            with self.assertRaises(veda.HTTPException) as missing_consent:
                veda.approve_agent_run(run["id"], veda.AgentRunApprovalRequest(confirmed=False))
            self.assertEqual(missing_consent.exception.status_code, 400)
            self.assertFalse((self.root / "AGENT-OVERVIEW.md").exists())

            completed = veda.approve_agent_run(run["id"], veda.AgentRunApprovalRequest(confirmed=True))
            self.assertEqual(completed["status"], "completed")
            self.assertEqual((self.root / "AGENT-OVERVIEW.md").read_text(encoding="utf-8"), task_content)
            self.assertEqual(completed["result_summary"], "Completed all 1 approved steps.")

            history = next(item for item in veda.get_agent_runs() if item["id"] == run["id"])
            self.assertEqual(history["tasks"], [])
            self.assertEqual(history["steps"], [{
                "action": "create_file",
                "path": "AGENT-OVERVIEW.md",
                "status": "completed",
            }])
            with veda.connect_db() as connection:
                saved = connection.execute(
                    "SELECT request_text, tasks_json FROM agent_runs WHERE id = ?", (run["id"],)
                ).fetchone()
            self.assertIsNone(saved["request_text"])
            self.assertIsNone(saved["tasks_json"])
            exported = json.loads(veda.export_data().body)
            self.assertIn(run["id"], {item["id"] for item in exported["agent_runs"]})

            with self.assertRaises(veda.HTTPException) as repeated_approval:
                veda.approve_agent_run(run["id"], veda.AgentRunApprovalRequest(confirmed=True))
            self.assertEqual(repeated_approval.exception.status_code, 409)
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM agent_runs WHERE id = ?", (run["id"],))

    def test_agent_plan_rejects_unsafe_paths_and_cancel_preserves_only_summary(self) -> None:
        invalid_response = {
            "tool_calls": [{
                "function": {
                    "name": "propose_workflow",
                    "arguments": json.dumps({"tasks": [
                        {"action": "create_file", "path": "../outside.txt", "content": "blocked"}
                    ]}),
                },
            }]
        }
        with patch.object(veda, "_call_llama_response", return_value=(invalid_response, "mock-model")):
            with self.assertRaises(veda.HTTPException) as invalid_plan:
                veda.plan_agent_run(veda.AgentPlanRequest(request="Write a file", workspace_id=self.workspace_id))
        self.assertEqual(invalid_plan.exception.status_code, 502)

        dynamically_generated_response = {
            "tool_calls": [{
                "function": {
                    "name": "propose_workflow",
                    "arguments": json.dumps({"tasks": [
                        {"action": "write_text_in_notepad", "text": "Draft a summary later"}
                    ]}),
                },
            }]
        }
        with patch.object(veda, "_call_llama_response", return_value=(dynamically_generated_response, "mock-model")):
            with self.assertRaises(veda.HTTPException) as unreviewable_action:
                veda.plan_agent_run(veda.AgentPlanRequest(request="Write and open a summary", workspace_id=self.workspace_id))
        self.assertEqual(unreviewable_action.exception.status_code, 502)

        pending_response = {
            "tool_calls": [{
                "function": {
                    "name": "propose_workflow",
                    "arguments": json.dumps({"tasks": [
                        {"action": "create_file", "path": "CANCELLED.txt", "content": "private draft"}
                    ]}),
                },
            }]
        }
        with patch.object(veda, "_call_llama_response", return_value=(pending_response, "mock-model")):
            run = veda.plan_agent_run(veda.AgentPlanRequest(request="Create a file", workspace_id=self.workspace_id))
        try:
            cancelled = veda.cancel_agent_run(run["id"])
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertEqual(cancelled["tasks"], [])
            self.assertFalse((self.root / "CANCELLED.txt").exists())
            with veda.connect_db() as connection:
                saved = connection.execute(
                    "SELECT request_text, tasks_json FROM agent_runs WHERE id = ?", (run["id"],)
                ).fetchone()
            self.assertIsNone(saved["request_text"])
            self.assertIsNone(saved["tasks_json"])
            with self.assertRaises(veda.HTTPException) as second_cancel:
                veda.cancel_agent_run(run["id"])
            self.assertEqual(second_cancel.exception.status_code, 409)
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM agent_runs WHERE id = ?", (run["id"],))

    def test_agent_execution_stops_at_first_failure_without_retrying(self) -> None:
        proposed_tasks = [
            {"action": "create_file", "path": "one.txt", "content": "first"},
            {"action": "create_file", "path": "two.txt", "content": "second"},
            {"action": "create_file", "path": "three.txt", "content": "third"},
        ]
        planned_response = {
            "tool_calls": [{
                "function": {
                    "name": "propose_workflow",
                    "arguments": json.dumps({"tasks": proposed_tasks}),
                },
            }]
        }
        with patch.object(veda, "_call_llama_response", return_value=(planned_response, "mock-model")):
            run = veda.plan_agent_run(veda.AgentPlanRequest(
                request="Create three files",
                workspace_id=self.workspace_id,
            ))
        try:
            with patch.object(
                veda, "_execute_workflow_task", return_value={"ok": False, "error": "raw failure detail"}
            ) as execute_task:
                result = veda.approve_agent_run(run["id"], veda.AgentRunApprovalRequest(confirmed=True))
            execute_task.assert_called_once()
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["steps"], [
                {"action": "create_file", "path": "one.txt", "status": "failed"},
                {"action": "create_file", "path": "two.txt", "status": "not_run"},
                {"action": "create_file", "path": "three.txt", "status": "not_run"},
            ])
            self.assertNotIn("raw failure detail", result["result_summary"])
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM agent_runs WHERE id = ?", (run["id"],))

    def test_agent_plans_enforce_six_step_limit(self) -> None:
        def planner_response(tasks: list[dict[str, str]]) -> tuple[dict[str, object], str]:
            return {
                "tool_calls": [{
                    "function": {
                        "name": "propose_workflow",
                        "arguments": json.dumps({"tasks": tasks}),
                    },
                }]
            }, "mock-model"

        six_tasks = [
            {"action": "create_file", "path": f"step-{index}.txt", "content": "preview"}
            for index in range(6)
        ]
        with patch.object(veda, "_call_llama_response", return_value=planner_response(six_tasks)):
            run = veda.plan_agent_run(veda.AgentPlanRequest(request="Create six files", workspace_id=self.workspace_id))
        try:
            self.assertEqual(len(run["tasks"]), 6)
            self.assertEqual(run["status"], "awaiting_approval")
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM agent_runs WHERE id = ?", (run["id"],))

        seven_tasks = six_tasks + [{"action": "create_file", "path": "step-6.txt", "content": "preview"}]
        with patch.object(veda, "_call_llama_response", return_value=planner_response(seven_tasks)):
            with self.assertRaises(veda.HTTPException) as too_many_steps:
                veda.plan_agent_run(veda.AgentPlanRequest(request="Create seven files", workspace_id=self.workspace_id))
        self.assertEqual(too_many_steps.exception.status_code, 502)

    def test_interrupted_agent_run_is_marked_failed_without_resume(self) -> None:
        run_id = f"agent-interrupted-{uuid.uuid4().hex[:8]}"
        now = veda.utc_now()
        with veda.connect_db() as connection:
            connection.execute(
                """INSERT INTO agent_runs(
                       id, request_summary, request_text, tasks_json, steps_json, status, created_at, updated_at
                   ) VALUES(?, ?, ?, ?, '[]', 'running', ?, ?)""",
                (
                    run_id,
                    "Create a file",
                    "Create a file with private draft text",
                    json.dumps([{"action": "create_file", "path": "interrupted.txt", "content": "private draft"}]),
                    now,
                    now,
                ),
            )
        try:
            veda.init_db()
            history = next(item for item in veda.get_agent_runs() if item["id"] == run_id)
            self.assertEqual(history["status"], "failed")
            self.assertEqual(history["tasks"], [])
            self.assertIn("did not resume", history["result_summary"])
            with veda.connect_db() as connection:
                saved = connection.execute(
                    "SELECT request_text, tasks_json FROM agent_runs WHERE id = ?", (run_id,)
                ).fetchone()
            self.assertIsNone(saved["request_text"])
            self.assertIsNone(saved["tasks_json"])
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM agent_runs WHERE id = ?", (run_id,))

    def test_chat_applies_only_the_explicitly_selected_prompt_skill(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        skill = veda.create_prompt_skill(veda.PromptSkillPayload(
            name=f"Explain concepts {suffix}",
            description="",
            instructions="Define technical terms before using them.",
        ))
        captured_systems: list[str] = []

        def model_call(messages: list[dict[str, object]], *_args: object, **_kwargs: object) -> tuple[dict[str, object], str]:
            captured_systems.append(str(messages[0]["content"]))
            return {"content": "A concise explanation.", "tool_calls": []}, "mock-model"

        try:
            with patch.object(veda.runtime, "health_check", return_value=True), patch.object(
                veda, "_call_llama_response", side_effect=model_call
            ):
                veda.chat(veda.ChatRequest(prompt="Explain recursion", skill_id=skill["id"], temporary=True))
                veda.chat(veda.ChatRequest(prompt="Explain recursion", temporary=True))

            self.assertIn("Define technical terms before using them.", captured_systems[0])
            self.assertIn(skill["name"], captured_systems[0])
            self.assertNotIn("Define technical terms before using them.", captured_systems[1])
            with self.assertRaises(veda.HTTPException) as missing_skill:
                veda.chat(veda.ChatRequest(prompt="Explain recursion", skill_id="missing-skill", temporary=True))
            self.assertEqual(missing_skill.exception.status_code, 404)
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM prompt_skills WHERE id = ?", (skill["id"],))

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

    def test_workflow_plan_crud_and_validation(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        payload = veda.WorkflowPlanPayload(
            name=f"Plan {suffix}",
            description="Create a workspace note",
            tasks=[{"action": "write_file", "path": "notes/result.txt", "content": "saved"}],
        )
        created = veda.create_workflow_plan(payload)
        try:
            self.assertEqual(created["tasks"], payload.tasks)
            self.assertIn(created["id"], {item["id"] for item in veda.get_workflow_plans()})
            exported = json.loads(veda.export_data().body)
            self.assertIn(created["id"], {item["id"] for item in exported["workflow_plans"]})
            with self.assertRaises(veda.HTTPException) as duplicate:
                veda.create_workflow_plan(payload)
            self.assertEqual(duplicate.exception.status_code, 409)

            updated = veda.update_workflow_plan(created["id"], veda.WorkflowPlanPayload(
                name=f"Renamed {suffix}",
                description="Updated note",
                tasks=[{"action": "write_file", "path": "notes/updated.txt", "content": "updated"}],
            ))
            self.assertEqual(updated["name"], f"Renamed {suffix}")
            self.assertEqual(updated["description"], "Updated note")

            with self.assertRaises(veda.HTTPException) as invalid:
                veda.create_workflow_plan(veda.WorkflowPlanPayload(
                    name=f"Unsafe {suffix}",
                    tasks=[{"action": "write_file", "path": "../outside.txt", "content": "no"}],
                ))
            self.assertEqual(invalid.exception.status_code, 422)

            veda.delete_workflow_plan(created["id"])
            with self.assertRaises(veda.HTTPException) as missing:
                veda.update_workflow_plan(created["id"], payload)
            self.assertEqual(missing.exception.status_code, 404)
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM workflow_plans WHERE id = ?", (created["id"],))

    def test_workflow_plan_runs_in_selected_workspace_and_stops_on_failure(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        plan = veda.create_workflow_plan(veda.WorkflowPlanPayload(
            name=f"Run plan {suffix}",
            tasks=[
                {"action": "create_file", "path": "plan-output.txt", "content": "first"},
                {"action": "append_file", "path": "plan-output.txt", "content": " second"},
            ],
        ))
        try:
            with self.assertRaises(veda.HTTPException) as missing_workspace:
                veda.run_workflow_plan(plan["id"], veda.WorkflowPlanRunRequest())
            self.assertEqual(missing_workspace.exception.status_code, 422)

            result = veda.run_workflow_plan(plan["id"], veda.WorkflowPlanRunRequest(workspace_id=self.workspace_id))
            self.assertTrue(result["ok"])
            self.assertEqual(result["completed"], 2)
            self.assertEqual((self.root / "plan-output.txt").read_text(encoding="utf-8"), "first second")
            self.assertIn("plan-output.txt", {item["name"] for item in result["workspace_files"]})

            with patch.object(veda, "_execute_workflow_task", return_value={"ok": False, "error": "stop here"}) as run_step:
                stopped = veda.run_workflow_plan(plan["id"], veda.WorkflowPlanRunRequest(workspace_id=self.workspace_id))
            self.assertFalse(stopped["ok"])
            self.assertEqual(len(stopped["steps"]), 1)
            run_step.assert_called_once()
        finally:
            with veda.connect_db() as connection:
                connection.execute("DELETE FROM workflow_plans WHERE id = ?", (plan["id"],))

    def test_notepad_workflow_creates_and_opens_workspace_note(self) -> None:
        with patch.object(veda, "open_windows_app", return_value={"ok": True, "app": "notepad"}) as open_app:
            result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "path": "notes/ai-features.txt", "text": "AI features"}]
            })
        self.assertTrue(result["ok"])
        self.assertEqual((self.root / "notes" / "ai-features.txt").read_text(encoding="utf-8"), "AI features")
        open_app.assert_called_once_with("notepad", self.root / "notes" / "ai-features.txt")

    def test_unsaved_notepad_draft_stays_outside_workspace(self) -> None:
        opened_paths: list[Path] = []

        def fake_desktop_action(payload):
            path = Path(payload.file_path)
            opened_paths.append(path)
            return {"ok": True, "app": "notepad", "file_path": str(path)}

        with patch.object(veda, "desktop_action", side_effect=fake_desktop_action):
            result = veda._execute_workspace_ai_tool(self.workspace_id, "execute_workflow", {
                "tasks": [{"action": "write_text_in_notepad", "text": "VEDA desktop workflow test"}]
            }, user_request="Open Notepad and write exactly this one-line note: VEDA desktop workflow test. Do not save a file.")
        self.assertTrue(result["ok"])
        self.assertTrue(result["steps"][0]["result"]["temporary"])
        self.assertEqual(opened_paths[0].read_text(encoding="utf-8"), "VEDA desktop workflow test")
        self.assertFalse((self.root / "notes").exists())
        opened_paths[0].unlink(missing_ok=True)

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

        explicit_read = {item["function"]["name"] for item in veda.workspace_tools_for_prompt(
            "In the selected workspace, use the read_workspace_file tool on probe.txt.", has_workspace=True
        )}
        self.assertIn("read_workspace_file", explicit_read)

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
