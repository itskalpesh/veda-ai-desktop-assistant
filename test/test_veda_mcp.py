"""MCP protocol and read-only VEDA workspace server checks."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from app import mcp_server


class VedaMcpServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_server_exposes_only_read_only_workspace_tools(self) -> None:
        async with Client(mcp_server.mcp) as client:
            result = await client.list_tools()

        self.assertEqual(
            {tool.name for tool in result.tools},
            {"list_workspaces", "search_workspace", "read_workspace_file"},
        )

    async def test_server_starts_over_stdio(self) -> None:
        parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(Path(mcp_server.__file__).resolve())],
        )
        async with Client(parameters) as client:
            result = await client.list_tools()

        self.assertEqual(
            {tool.name for tool in result.tools},
            {"list_workspaces", "search_workspace", "read_workspace_file"},
        )

    async def test_workspace_listing_does_not_expose_local_paths(self) -> None:
        with patch.object(mcp_server, "_veda_api_request", return_value=[
            {"id": "ws-example", "name": "Example", "path": "C:\\private\\workspace"},
        ]) as api_request:
            async with Client(mcp_server.mcp) as client:
                result = await client.call_tool("list_workspaces", {})

        api_request.assert_called_once_with("/api/workspaces")
        self.assertEqual(
            result.structured_content,
            {"workspaces": [{"id": "ws-example", "name": "Example"}]},
        )

    async def test_search_uses_bounded_rag_endpoint(self) -> None:
        with patch.object(mcp_server, "_veda_api_request", return_value={"results": [{"path": "guide.md"}]}) as api_request:
            async with Client(mcp_server.mcp) as client:
                result = await client.call_tool(
                    "search_workspace",
                    {"workspace_id": "ws-example", "query": "local retrieval", "limit": 2},
                )

        api_request.assert_called_once_with(
            "/api/rag/search",
            {"workspace_id": "ws-example", "query": "local retrieval", "limit": 2},
        )
        self.assertEqual(
            result.structured_content,
            {"workspace_id": "ws-example", "results": [{"path": "guide.md"}]},
        )

    async def test_file_read_rejects_traversal_before_api_call(self) -> None:
        with patch.object(mcp_server, "_veda_api_request") as api_request:
            async with Client(mcp_server.mcp) as client:
                result = await client.call_tool(
                    "read_workspace_file",
                    {"workspace_id": "ws-example", "path": "../outside.txt"},
                )

        self.assertTrue(result.is_error)
        api_request.assert_not_called()

    async def test_file_read_uses_workspace_bound_read_operation(self) -> None:
        with patch.object(
            mcp_server,
            "_veda_api_request",
            return_value={"path": "docs/guide.txt", "content": "workspace text"},
        ) as api_request:
            async with Client(mcp_server.mcp) as client:
                result = await client.call_tool(
                    "read_workspace_file",
                    {"workspace_id": "ws-example", "path": "docs/guide.txt"},
                )

        api_request.assert_called_once_with(
            "/api/workspaces/ws-example/file-operation",
            {"path": "docs/guide.txt", "operation": "read"},
        )
        self.assertEqual(
            result.structured_content,
            {"path": "docs/guide.txt", "content": "workspace text"},
        )


if __name__ == "__main__":
    unittest.main()
