#!/usr/bin/env python3
"""Drive the containerized FortiGate MCP server with a real MCP client.

Runs the full MCP sequence a host would: initialize -> tools/list -> tools/call,
and asserts the tools actually mutate/read the (mock) FortiGate. Requires the MCP
server reachable at MCP_URL (default http://127.0.0.1:8811/mcp).

  python3 tests/test_mcp_client.py
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession

# mcp 1.x calls it streamablehttp_client (yields a 3-tuple); 2.x renamed it
# streamable_http_client (yields a TransportStreams). Support both.
try:
    from mcp.client.streamable_http import streamablehttp_client as _connect  # type: ignore
except ImportError:
    from mcp.client.streamable_http import streamable_http_client as _connect

URL = os.environ.get("MCP_URL", "http://127.0.0.1:8811/mcp")


def _conn(url):
    return _connect(url)


async def call(session, name, args):
    res = await session.call_tool(name, args)
    # FastMCP returns a list of content blocks; take the text payload.
    text = "".join(getattr(c, "text", "") for c in res.content)
    return text


async def main():
    async with _conn(URL) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = await s.list_tools()
            names = sorted(t.name for t in tools.tools)
            print("tools:", ", ".join(names))
            assert {"fgt_status", "fgt_list", "fgt_get", "fgt_create",
                    "fgt_update", "fgt_set", "fgt_delete", "fgt_backup",
                    "fgt_search", "fgt_apply_config"} <= set(names), names

            status = json.loads(await call(s, "fgt_status", {}))
            assert status["results"]["version"] == "v8.0.3", status
            print("fgt_status ->", status["results"])

            await call(s, "fgt_create", {"path": "firewall/address",
                                         "object_json": json.dumps(
                                             {"name": "mcp-web", "subnet": "10.0.0.10/32"})})
            got = json.loads(await call(s, "fgt_get",
                                        {"path": "firewall/address", "name": "mcp-web"}))
            assert got["subnet"] == "10.0.0.10/32", got
            print("fgt_get ->", got)

            await call(s, "fgt_update", {"path": "firewall/address", "name": "mcp-web",
                                         "object_json": json.dumps({"subnet": "10.0.0.11/32"})})
            got = json.loads(await call(s, "fgt_get",
                                        {"path": "firewall/address", "name": "mcp-web"}))
            assert got["subnet"] == "10.0.0.11/32", got
            print("fgt_update ->", got["subnet"])

            found = json.loads(await call(s, "fgt_search",
                                          {"path": "firewall/address",
                                           "field": "name", "value": "mcp-web"}))
            assert len(found) == 1, found
            print("fgt_search ->", len(found), "match")

            await call(s, "fgt_delete", {"path": "firewall/address", "name": "mcp-web"})
            print("fgt_delete -> ok")

            print("\nPASS - MCP server drives the FortiOS API end to end")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print("FAIL:", repr(e))
        sys.exit(1)
