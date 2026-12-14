"""Local workspace retrieval-augmented generation indexing and search."""

from __future__ import annotations

import importlib.util
import io
import os
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable

from fastapi import HTTPException


RAG_EXTENSIONS = {
    ".txt", ".md", ".rst", ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css",
    ".json", ".csv", ".sql", ".yaml", ".yml", ".toml", ".xml", ".sh", ".bat", ".log", ".pdf",
    ".docx", ".xlsx", ".jpg", ".jpeg", ".png",
}
RAG_IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "models", "data", "llama-server"}
RAG_MAX_FILES = 3000
RAG_MAX_FILE_BYTES = 25 * 1024 * 1024
RAG_MAX_TOTAL_BYTES = 100 * 1024 * 1024
RAG_CHUNK_CHARS = 1200
RAG_CHUNK_OVERLAP = 180
RAG_SEARCH_CANDIDATE_MULTIPLIER = 5
RAG_MAX_SEARCH_CANDIDATES = 60
MAX_RAG_UPLOAD_BYTES = 25 * 1024 * 1024


class RagTool:
    """RAG operations with database and workspace access supplied by the API app."""

    def __init__(
        self,
        connect_db: Callable[[], Any],
        get_workspace: Callable[[str], dict[str, Any] | None],
        workspace_file_path: Callable[..., tuple[Path, Path]],
        new_id: Callable[[str], str],
        utc_now: Callable[[], str],
        workspace_files: Callable[[Path], list[Path]],
    ) -> None:
        self.connect_db = connect_db
        self.get_workspace = get_workspace
        self.workspace_file_path = workspace_file_path
        self.new_id = new_id
        self.utc_now = utc_now
        self.workspace_files = workspace_files

    @staticmethod
    def discover_files(root: Path) -> list[Path]:
        files: list[Path] = []
        root = root.resolve()
        for current, directories, names in os.walk(root, topdown=True, followlinks=False):
            directories[:] = [
                name for name in directories
                if name.casefold() not in RAG_IGNORED_DIRS and not name.startswith(".")
            ]
            current_path = Path(current)
            for name in names:
                path = current_path / name
                if path.suffix.casefold() not in RAG_EXTENSIONS or path.is_symlink():
                    continue
                try:
                    resolved = path.resolve()
                    if resolved.is_relative_to(root) and resolved.is_file():
                        files.append(resolved)
                except OSError:
                    continue
                if len(files) >= RAG_MAX_FILES:
                    return files
        return files

    def index_workspace(self, workspace_id: str) -> dict[str, Any]:
        workspace = self.get_workspace(workspace_id)
        if not workspace:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        root = Path(workspace["path"]).expanduser()
        if not root.is_dir():
            raise HTTPException(status_code=400, detail="The workspace folder does not exist or is not a directory.")

        files = self.discover_files(root)
        all_files = self.workspace_files(root)
        total_bytes = indexed_files = indexed_chunks = skipped_files = 0
        with self.connect_db() as connection:
            connection.execute("DELETE FROM rag_chunks WHERE workspace_id = ?", (workspace_id,))
            connection.execute("DELETE FROM workspace_files WHERE workspace_id = ?", (workspace_id,))
            for path in all_files:
                try:
                    connection.execute(
                        "INSERT INTO workspace_files(id, workspace_id, name, path, size_bytes, created_at) VALUES(?, ?, ?, ?, ?, ?)",
                        (self.new_id("file"), workspace_id, path.relative_to(root.resolve()).as_posix(), str(path), path.stat().st_size, self.utc_now()),
                    )
                except OSError:
                    continue
            for path in files:
                try:
                    size = path.stat().st_size
                    if size <= 0 or size > RAG_MAX_FILE_BYTES or total_bytes + size > RAG_MAX_TOTAL_BYTES:
                        skipped_files += 1
                        continue
                    content = self.extract_text(path, path.read_bytes())
                    if not content:
                        skipped_files += 1
                        continue
                    total_bytes += size
                    indexed_files += 1
                    relative_path = path.relative_to(root.resolve()).as_posix()
                    start = chunk_index = 0
                    while start < len(content):
                        chunk = content[start:start + RAG_CHUNK_CHARS].strip()
                        if chunk:
                            connection.execute(
                                "INSERT INTO rag_chunks(workspace_id, file_path, chunk_index, content) VALUES(?, ?, ?, ?)",
                                (workspace_id, relative_path, chunk_index, chunk),
                            )
                            indexed_chunks += 1
                        if start + RAG_CHUNK_CHARS >= len(content):
                            break
                        start += RAG_CHUNK_CHARS - RAG_CHUNK_OVERLAP
                        chunk_index += 1
                except (OSError, UnicodeError, RuntimeError, ValueError):
                    skipped_files += 1
            connection.execute(
                """INSERT INTO rag_indexes(workspace_id, files_indexed, chunks_indexed, indexed_at, complete)
                   VALUES(?, ?, ?, ?, 1)
                   ON CONFLICT(workspace_id) DO UPDATE SET
                       files_indexed = excluded.files_indexed,
                       chunks_indexed = excluded.chunks_indexed,
                       indexed_at = excluded.indexed_at,
                       complete = 1""",
                (workspace_id, indexed_files, indexed_chunks, self.utc_now()),
            )
        return {
            **self.status(workspace_id),
            "files_skipped": skipped_files,
            "bytes_indexed": total_bytes,
            "files": self.get_workspace(workspace_id)["files"],
        }

    @staticmethod
    def extract_text(path: Path, raw: bytes) -> str:
        suffix = path.suffix.casefold()
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise RuntimeError("PDF indexing requires the pypdf package.") from exc
            reader = PdfReader(io.BytesIO(raw), strict=False)
            return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        if suffix == ".docx":
            return RagTool._extract_docx(raw)
        if suffix == ".xlsx":
            return RagTool._extract_xlsx(raw)
        if suffix in {".jpg", ".jpeg", ".png"}:
            dimensions = ""
            if suffix == ".png" and len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n":
                dimensions = f", {int.from_bytes(raw[16:20], 'big')}×{int.from_bytes(raw[20:24], 'big')} pixels"
            return f"Image file: {path.name} ({len(raw)} bytes{dimensions}). Use an image-capable model to inspect visual content."
        if b"\x00" in raw[:8192]:
            return ""
        return raw.decode("utf-8-sig", errors="replace").strip()

    @staticmethod
    def _extract_docx(raw: bytes) -> str:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs = []
        for paragraph in document.iter(f"{namespace}p"):
            text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t")).strip()
            if text:
                paragraphs.append(text)
        return "\n".join(paragraphs)

    @staticmethod
    def _extract_xlsx(raw: bytes) -> str:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = set(archive.namelist())
            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                shared_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                shared_strings = ["".join(node.text or "" for node in item.iter() if node.tag.endswith("}t"))
                                  for item in shared_root if item.tag.endswith("}si")]
            workbook_sheets: list[tuple[str, str]] = []
            if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
                workbook = ET.fromstring(archive.read("xl/workbook.xml"))
                rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
                relation_targets = {
                    rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
                    for rel in rels if rel.attrib.get("Id")
                }
                rel_id = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
                for sheet in workbook.iter():
                    if sheet.tag.endswith("}sheet"):
                        target = relation_targets.get(sheet.attrib.get(rel_id, ""), "")
                        if target:
                            sheet_path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
                            if sheet_path.startswith("xl/worksheets/") and sheet_path in names:
                                workbook_sheets.append((sheet.attrib.get("name", "Sheet"), sheet_path))
            if not workbook_sheets:
                workbook_sheets = [(Path(name).stem, name) for name in sorted(names)
                                   if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")]
            output: list[str] = []
            for sheet_name, sheet_path in workbook_sheets:
                output.append(f"Sheet: {sheet_name}")
                root = ET.fromstring(archive.read(sheet_path))
                row_count = 0
                for row in root.iter():
                    if not row.tag.endswith("}row"):
                        continue
                    cells = []
                    for cell in row:
                        if not cell.tag.endswith("}c"):
                            continue
                        reference = cell.attrib.get("r", "")
                        cell_type = cell.attrib.get("t", "")
                        value_node = next((child for child in cell if child.tag.endswith("}v")), None)
                        inline_node = next((child for child in cell if child.tag.endswith("}is")), None)
                        if cell_type == "s" and value_node is not None:
                            try:
                                value = shared_strings[int(value_node.text or "0")]
                            except (ValueError, IndexError):
                                value = value_node.text or ""
                        elif inline_node is not None:
                            value = "".join(node.text or "" for node in inline_node.iter() if node.tag.endswith("}t"))
                        else:
                            value = value_node.text if value_node is not None else ""
                        if reference and value:
                            cells.append(f"{reference}={value}")
                    if cells:
                        output.append(" | ".join(cells))
                        row_count += 1
                        if row_count >= 20_000:
                            output.append("[Worksheet truncated at 20,000 non-empty rows]")
                            break
            return "\n".join(output)[:2_000_000]

    def index_file(self, workspace_id: str, path: Path) -> dict[str, Any]:
        root, target = self.workspace_file_path(workspace_id, str(path), allow_missing=False)
        relative = target.relative_to(root).as_posix()
        chunks: list[tuple[int, str]] = []
        size = target.stat().st_size
        if target.suffix.casefold() in RAG_EXTENSIONS and 0 < size <= RAG_MAX_FILE_BYTES:
            try:
                content = self.extract_text(target, target.read_bytes())
            except (OSError, ValueError, UnicodeError, RuntimeError):
                content = ""
            start = chunk_index = 0
            while start < len(content):
                chunk = content[start:start + RAG_CHUNK_CHARS].strip()
                if chunk:
                    chunks.append((chunk_index, chunk))
                if start + RAG_CHUNK_CHARS >= len(content):
                    break
                start += RAG_CHUNK_CHARS - RAG_CHUNK_OVERLAP
                chunk_index += 1

        with self.connect_db() as connection:
            connection.execute("DELETE FROM rag_chunks WHERE workspace_id = ? AND file_path = ?", (workspace_id, relative))
            connection.executemany(
                "INSERT INTO rag_chunks(workspace_id, file_path, chunk_index, content) VALUES(?, ?, ?, ?)",
                ((workspace_id, relative, index, chunk) for index, chunk in chunks),
            )
            counts = connection.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT file_path) AS files FROM rag_chunks WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
            connection.execute(
                """INSERT INTO rag_indexes(workspace_id, files_indexed, chunks_indexed, indexed_at, complete)
                   VALUES(?, ?, ?, ?, 0)
                   ON CONFLICT(workspace_id) DO UPDATE SET
                     files_indexed = excluded.files_indexed,
                     chunks_indexed = excluded.chunks_indexed,
                     indexed_at = excluded.indexed_at,
                     complete = 0""",
                (workspace_id, counts["files"], counts["chunks"], self.utc_now()),
            )
        warning = None
        if target.suffix.casefold() == ".pdf" and not chunks:
            warning = (
                "PDF text extraction requires pypdf. Restart VEDA after installing dependencies."
                if importlib.util.find_spec("pypdf") is None
                else "No selectable text was extracted from the PDF; scanned-image PDFs need OCR."
            )
        return {**self.status(workspace_id), "file_path": relative, "indexed_chunks": len(chunks), "warning": warning}

    def remove_file(self, workspace_id: str, path: Path) -> None:
        workspace = self.get_workspace(workspace_id)
        if not workspace:
            return
        root = Path(workspace["path"]).resolve()
        candidate = path.resolve()
        if not candidate.is_relative_to(root):
            return
        relative = candidate.relative_to(root).as_posix()
        with self.connect_db() as connection:
            connection.execute("DELETE FROM rag_chunks WHERE workspace_id = ? AND file_path = ?", (workspace_id, relative))
            counts = connection.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT file_path) AS files FROM rag_chunks WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
            connection.execute(
                "UPDATE rag_indexes SET files_indexed = ?, chunks_indexed = ?, indexed_at = ?, complete = 0 WHERE workspace_id = ?",
                (counts["files"], counts["chunks"], self.utc_now(), workspace_id),
            )

    def search(self, workspace_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
        terms = re.findall(r"[\w]{2,}", query.casefold(), flags=re.UNICODE)[:12]
        if not terms or limit <= 0:
            return []
        match_query = " OR ".join(f'"{term}"*' for term in dict.fromkeys(terms))
        candidate_limit = min(limit * RAG_SEARCH_CANDIDATE_MULTIPLIER, RAG_MAX_SEARCH_CANDIDATES)
        with self.connect_db() as connection:
            rows = connection.execute(
                """SELECT file_path, CAST(chunk_index AS INTEGER) AS chunk_index,
                          content,
                          snippet(rag_chunks, 3, '', '', ' … ', 24) AS excerpt
                   FROM rag_chunks
                   WHERE workspace_id = ? AND content MATCH ?
                   ORDER BY bm25(rag_chunks)
                   LIMIT ?""",
                (workspace_id, match_query, candidate_limit),
            ).fetchall()
        selected = self._select_diverse_results(rows, limit)
        return [{"path": row["file_path"], "chunk": row["chunk_index"], "excerpt": row["excerpt"]} for row in selected]

    @staticmethod
    def _select_diverse_results(candidates: list[Any], limit: int) -> list[Any]:
        if limit <= 0 or len(candidates) <= limit:
            return candidates[:max(0, limit)]

        token_sets = [
            set(re.findall(r"[\w]{2,}", str(candidate["content"]).casefold(), flags=re.UNICODE))
            for candidate in candidates
        ]
        selected: list[int] = []
        remaining = list(range(len(candidates)))
        while remaining and len(selected) < limit:
            def score(candidate_index: int) -> float:
                relevance = 1 - candidate_index / len(candidates)
                redundancy = 0.0
                for selected_index in selected:
                    union = token_sets[candidate_index] | token_sets[selected_index]
                    overlap = len(token_sets[candidate_index] & token_sets[selected_index]) / len(union) if union else 0.0
                    same_file = candidates[candidate_index]["file_path"] == candidates[selected_index]["file_path"]
                    adjacent_chunks = abs(
                        int(candidates[candidate_index]["chunk_index"])
                        - int(candidates[selected_index]["chunk_index"])
                    ) == 1
                    if same_file and adjacent_chunks:
                        overlap = max(overlap, 0.4)
                    redundancy = max(redundancy, overlap)
                return 0.65 * relevance - 0.35 * redundancy

            next_index = max(remaining, key=score)
            selected.append(next_index)
            remaining.remove(next_index)
        return [candidates[index] for index in selected]

    def status(self, workspace_id: str) -> dict[str, Any]:
        with self.connect_db() as connection:
            counts = connection.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT file_path) AS files FROM rag_chunks WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
            index = connection.execute(
                "SELECT files_indexed, chunks_indexed, indexed_at, complete FROM rag_indexes WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
        return {
            "workspace_id": workspace_id,
            "files_indexed": counts["files"],
            "chunks_indexed": counts["chunks"],
            "indexed": bool(index),
            "complete": bool(index["complete"]) if index else False,
            "indexed_at": index["indexed_at"] if index else None,
        }
