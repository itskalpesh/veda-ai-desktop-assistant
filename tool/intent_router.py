"""Map natural-language requests to the smallest relevant VEDA tool set."""

from __future__ import annotations

import re


FILE_EXTENSIONS = r"(?:html?|css|js|ts|tsx|jsx|py|json|xml|sql|md|txt|csv|ya?ml|toml|sh|bat|log|pdf|docx|xlsx|jpg|jpeg|png|pptx|ppt|doc|xls)"
APP_NAMES = ("notepad", "calculator", "calc", "paint", "mspaint", "file explorer", "explorer", "vscode", "vs code", "visual studio code", "excel", "word", "ms word", "powerpoint", "power point", "access", "chrome", "edge")
APP_VERBS = ("open", "launch", "start", "run", "use")
WRITE_VERBS = ("write", "type", "add", "put", "enter", "insert", "create", "make")
MUTATION_VERBS = (
    "create", "make", "write", "save", "generate", "build", "draft", "add", "append", "edit",
    "update", "modify", "delete", "remove", "rename", "move", "copy", "put", "place", "prepare", "set up", "setup",
)
READ_VERBS = (
    "read", "show", "list", "find", "search", "review", "inspect", "explain", "summarize",
    "analyse", "analyze", "check", "open", "look at", "understand", "describe", "tell me about",
    "what is", "what's in", "what does",
)
FILE_CONTEXT = (
    "file", "files", "folder", "directory", "workspace", "project", "repository", "repo", "codebase",
    "document", "documents", "readme", "source file", "existing code", "my code", "this code", "selected folder",
)
WORKSPACE_QUERY_TERMS = (
    "what", "why", "how", "which", "where", "when", "who", "does", "is", "are",
    "explain", "describe", "summarize", "summarise", "summary", "purpose", "contents",
    "contains", "tell me about", "about", "analyze", "analyse", "review", "compare",
    "according to", "based on", "key points", "translate",
)
MULTI_STEP_MARKERS = (
    "workflow", "automation", "multiple tasks", "multi-step", "several tasks", "step by step", "after that",
    "and then", " then ", "after creating", "next open", "also open", "and open", "and create",
)


def route_user_request(prompt: str, has_workspace: bool = True) -> set[str]:
    """Select tools from action, target, and sequence language instead of exact phrases."""
    text = " ".join(str(prompt or "").casefold().split())
    if not text:
        return set()
    tools: set[str] = set()
    if re.search(r"\b(?:current\s+)?time\b|\bwhat time is it\b|\bdate today\b", text):
        tools.add("get_current_time")
    if re.search(r"\b(system|computer|device)\s+(?:info|information|specs|details)\b|\bdisplay system info\b", text):
        tools.add("get_system_info")
    radio_phrase = re.search(
        r"\b(?:turn\s+(?:on|off)|switch\s+(?:on|off)|enable|disable|activate|deactivate|toggle)\b.{0,36}"
        r"\b(wi[ -]?fi|wireless|bluetooth|bt|energy saver|battery saver|power saver|mobile hotspot|hotspot)\b"
        r"|\b(wi[ -]?fi|wireless|bluetooth|bt|energy saver|battery saver|power saver|mobile hotspot|hotspot)\s+(?:on|off|toggle)\b",
        text,
    )
    if radio_phrase:
        tools.add("set_quick_setting")
    if re.search(r"\bvolume\s*[+-]\s*\d{1,3}\b|\b(?:increase|raise|lower|decrease|turn up|turn down)\b.{0,30}\bvolume\b|\bvolume\b.{0,24}\b(?:up|down|increase|decrease)\b", text):
        tools.add("adjust_system_volume")
    explicit_path = bool(re.search(r"(?:[a-z]:[/\\]|\\\\[^\\]+\\[^\\]+)", text, re.IGNORECASE))
    explicit_workspace = bool(re.search(r"\b(?:selected|active|my)\s+workspace\b", text))
    workspace_tools_allowed = has_workspace and (not explicit_path or explicit_workspace)
    if re.search(r"\b(?:list|show|scan|count|total)\b.{0,60}\b(?:files|folder|directory|contents)\b|\btotal files\b|\bdirectory info\b|\bfolder info\b", text):
        tools.add("list_local_directory")
    search_intent = re.search(r"\b(?:find|search(?: for)?|locate|look for)\b.{0,100}\b(?:[\w.-]+\.[a-z0-9]{1,8}|files?|images?|imgs?|photos?|pictures?|videos?|audio|documents?|code(?:\s+files?)?)\b", text)
    list_media_intent = re.search(r"\b(?:list|show)\b.{0,100}\b(?:files?|images?|imgs?|photos?|pictures?|videos?|audio|documents?|code\s+files?)\b", text)
    local_search_requested = bool(search_intent or list_media_intent)
    if local_search_requested:
        tools.add("find_local_files")
    if re.search(r"\b(?:open|launch|show)\b", text) and (explicit_path or re.search(r"\b(?:in\s+)?(?:vscode|vs code|visual studio code|file explorer|explorer)\b", text)):
        tools.add("open_local_path")
    if re.search(r"\b(?:calculate|compute|what is|what's|evaluate)\b", text) and re.search(r"\d\s*[+*/^%-]|\b(?:sqrt|mean|median|average|standard deviation|variance)\b", text):
        tools.add("calculate_expression")
    if re.search(r"\b(?:statistics|statistical|analyze|analyse|mean|median|average|standard deviation|variance|describe|summary stats)\b", text) and (re.search(r"\d", text) or re.search(rf"\b[\w.-]+\.{FILE_EXTENSIONS}\b", text)):
        tools.add("analyze_statistics")
    if re.search(r"\bhow\s+(do|can|should|would)\s+i\b|\bhow\s+to\b|\btell\s+me\s+how\b", text):
        return set()

    has_filename = bool(re.search(rf"\b[\w.-]+\.{FILE_EXTENSIONS}\b", text))
    has_file_context = any(term in text for term in FILE_CONTEXT) or has_filename
    mutates = any(re.search(rf"\b{re.escape(verb)}\b", text) for verb in MUTATION_VERBS) or bool(
        re.search(r"\b(?:want|need)\s+(?:a|an|new|to\s+(?:create|make|write|save|generate|build|prepare|set\s+up))\b", text)
    )
    reads = any(re.search(rf"\b{re.escape(verb)}\b", text) for verb in READ_VERBS)
    file_change = mutates and has_file_context
    explicit_read_tool = bool(re.search(r"\bread_workspace_file\b", text))
    file_read = (reads and has_file_context and not local_search_requested) or explicit_read_tool
    file_open = bool(re.search(r"\b(?:open|launch|view|show)\b", text) and has_filename)
    summary_task = (
        has_workspace
        and mutates
        and bool(re.search(r"\b(?:summary|summarize|summarise)\b", text))
        and (has_file_context or bool(re.search(r"\bproject\b", text)))
    )
    if summary_task:
        return {"create_workspace_summary"}

    mentions_app = any(name in text for name in APP_NAMES)
    opens_app = mentions_app and any(re.search(rf"\b{verb}\b", text) for verb in APP_VERBS)
    notepad_content = "notepad" in text and (
        any(re.search(rf"\b{verb}\b", text) for verb in WRITE_VERBS)
        or bool(re.search(r"\bnotepad\b.{0,45}\b(with|containing)\b.{0,30}\b(text|code|program|script|note)\b", text))
    )

    multi_step = any(marker in text for marker in MULTI_STEP_MARKERS)
    workflow = notepad_content or (multi_step and (file_change or file_read or opens_app))
    format_request = any(phrase in text for phrase in (
        "format response", "format the answer", "format this", "format as", "organize this response",
        "clean up this answer", "make this readable",
    ))
    chart_request = any(re.search(rf"\b{verb}\b", text) for verb in (
        "chart", "charts", "graph", "graphs", "plot", "visualize", "visualise",
    ))

    if workspace_tools_allowed and (file_read or file_change or (chart_request and has_file_context)):
        tools.update({"list_workspace_files", "read_workspace_file"})
    if workspace_tools_allowed and file_change:
        tools.update({
            "create_workspace_file", "write_workspace_file", "append_workspace_file",
            "edit_workspace_file", "delete_workspace_file",
        })
    if workspace_tools_allowed and file_open and not explicit_path:
        tools.add("open_workspace_file_in_app")
    if workspace_tools_allowed and re.search(r"\b(?:copy|duplicate)\b", text) and has_filename:
        tools.add("copy_workspace_file")
    if workspace_tools_allowed and re.search(r"\bmove\b", text) and has_filename:
        tools.add("move_workspace_file")
    if opens_app and not notepad_content and not file_open and not explicit_path:
        tools.add("open_desktop_app")
    if workspace_tools_allowed and re.search(r"\b(?:open|show)\b.{0,30}\b(?:workspace|project)\s+folder\b", text):
        tools.add("open_workspace_folder")
    if workflow:
        tools.add("execute_workflow")
    if format_request:
        tools.add("format_response")
    if chart_request:
        tools.add("visualize_data")
    return tools


def should_use_workspace_rag(prompt: str, has_workspace: bool = True) -> bool:
    """Automatically retrieve workspace evidence for contextual questions only."""
    text = " ".join(str(prompt or "").casefold().split())
    if not has_workspace or not text:
        return False
    if re.search(r"\bhow\s+(do|can|should|would)\s+i\b|\bhow\s+to\b|\btell\s+me\s+how\b", text):
        return False
    # Exact file operations and generated summaries read their target files directly.
    if route_user_request(text, has_workspace=True) & {"create_workspace_summary"}:
        return False
    # Named file reads use the direct file tool, whose result is more precise than
    # broad retrieval and avoids appending unrelated RAG citations.
    if route_user_request(text, has_workspace=True) & {"read_workspace_file"}:
        return False
    asks_about_workspace = bool(re.search(
        r"\b(?:this|that|the|my|selected|current)\s+(?:workspace|project|folder|directory|repository|repo|codebase|file|document)\b"
        r"|\bworkspace\b|\bproject\b|\brepository\b|\bcodebase\b|\bselected folder\b",
        text,
    ))
    names_a_file = bool(re.search(rf"\b[\w.-]+\.{FILE_EXTENSIONS}\b", text))
    asks_a_question = "?" in text or any(
        re.search(rf"\b{re.escape(term)}\b", text) for term in WORKSPACE_QUERY_TERMS
    )
    return asks_a_question and (asks_about_workspace or names_a_file)
