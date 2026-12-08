#!/usr/bin/env python3
"""Verify the MCP server against the real multi-device map (devices.json).

Calls fgt_status / fgt_list with device=hub1|hub2|remote and asserts each live
FortiGate responds. Requires the container running with FGT_DEVICES mounted:

  MCP_URL=http://127.0.0.1:8811/mcp python3 tests/test_mcp_devices.py
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamablehttp_client as _connect  # type: ignore
except ImportError:
    from mcp.client.streamable_http import streamable_http_client as _connect

URL = os.environ.get("MCP_URL", "http://127.0.0.1:8811/mcp")
DEVICES = os.environ.get("FGT_TEST_DEVICES", "hub1,hub2,remote").split(",")


async def call(session, name, args):
    res = await session.call_tool(name, args)
    return json.loads("".join(getattr(c, "text", "") for c in res.content))


async def main():
    async with _connect(URL) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as s:
            await s.initialize()
            for dev in DEVICES:
                st = await call(s, "fgt_status", {"device": dev})
                r = st["results"]
                print(f"  {dev:7} -> {r['hostname']:22} {r['model_number']:10} v{st['version']}")
            addrs = await call(s, "fgt_list", {"path": "firewall/address", "device": DEVICES[0]})
            print(f"  {DEVICES[0]} firewall/address count: {len(addrs)}")
            print("\nPASS - MCP drove all live FortiGates")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print("FAIL:", repr(e))
        sys.exit(1)
