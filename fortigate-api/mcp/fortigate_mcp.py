#!/usr/bin/env python3
"""fortigate_mcp.py - an MCP server to configure and manage a FortiGate over the
FortiOS REST API (the Swagger specs in this project's docs/).

Exposes the CMDB REST API as MCP tools so an MCP client (Claude Desktop, Hermes,
etc.) can read and change the firewall. Transport: stdio (default) or
streamable-http.

Connection config comes from the environment, so the same server can drive any
FortiGate:
  FGT_HOST, FGT_TOKEN            # or FGT_USER / FGT_PASS for session auth
  FGT_PORT (default 443), FGT_VDOM (default root), FGT_VERIFY (default 0)
  FGT_DEVICES                    # optional path to a JSON {name: {host, token, ...}}
                                 # enabling the `device` argument on every tool

Safety: set FGT_MCP_READ_ONLY=1 to expose only read/backup tools.

Run (stdio):            python3 mcp/fortigate_mcp.py
Run (http at :8811):    FGT_MCP_TRANSPORT=streamable-http FGT_MCP_PORT=8811 python3 mcp/fortigate_mcp.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fortiapi import FortiAPIError, FortiGate  # noqa: E402

# --- MCP server, compatible with mcp 1.x (FastMCP) and 2.x (MCPServer) --------
try:  # mcp < 2
    from mcp.server.fastmcp import FastMCP as _Server
    _V2 = False
except ImportError:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
    _V2 = True

READ_ONLY = os.environ.get("FGT_MCP_READ_ONLY", "0") == "1"
HOST = os.environ.get("FGT_MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("FGT_MCP_PORT", "8811"))
TRANSPORT = os.environ.get("FGT_MCP_TRANSPORT", "stdio")

if _V2:
    mcp = _Server(name="fortigate", version="1.0.0")
else:
    mcp = _Server("fortigate", host=HOST, port=PORT)


# --- connection helpers ------------------------------------------------------
def _devices():
    path = os.environ.get("FGT_DEVICES")
    if path and Path(path).exists():
        return json.loads(Path(path).read_text())
    return {}


def _client(device: str | None = None) -> FortiGate:
    """Build a client from FGT_DEVICES[device] or the FGT_* environment."""
    cfg = {}
    if device:
        devs = _devices()
        if device not in devs:
            raise ValueError(f"unknown device '{device}'; known: {list(devs)}")
        cfg = devs[device]
    host = cfg.get("host") or os.environ.get("FGT_HOST")
    if not host:
        raise ValueError("no host: set FGT_HOST or pass a device from FGT_DEVICES")
    return FortiGate(
        host=host,
        token=cfg.get("token") or os.environ.get("FGT_TOKEN"),
        username=cfg.get("username") or os.environ.get("FGT_USER"),
        password=cfg.get("password") or os.environ.get("FGT_PASS"),
        port=cfg.get("port") or os.environ.get("FGT_PORT", 443),
        vdom=cfg.get("vdom") or os.environ.get("FGT_VDOM", "root"),
        verify=bool(int(cfg.get("verify", os.environ.get("FGT_VERIFY", "0")))),
    )


def _j(x):
    return json.dumps(x, indent=2, default=str)


def _guard_write():
    if READ_ONLY:
        raise PermissionError("server is in read-only mode (FGT_MCP_READ_ONLY=1)")


# --- read tools --------------------------------------------------------------
@mcp.tool()
def fgt_status(device: str | None = None) -> str:
    """Check connectivity/auth and return the FortiGate system status (version,
    serial, hostname)."""
    return _j(_client(device).ping())


@mcp.tool()
def fgt_list(path: str, device: str | None = None, vdom: str | None = None) -> str:
    """List all objects in a CMDB table.

    `path` is the table path under /api/v2/cmdb, e.g. "firewall/address",
    "firewall/policy", "vpn.ipsec/phase1-interface", "router/static".
    """
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.list(path))


@mcp.tool()
def fgt_get(path: str, name: str, device: str | None = None, vdom: str | None = None) -> str:
    """Read a single object by its key.

    `path` is the CMDB table (e.g. "firewall/address"); `name` is the object's
    primary-key value (e.g. address name, or policyid as a string).
    """
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.get(path, name=name))


@mcp.tool()
def fgt_backup(device: str | None = None) -> str:
    """Download the full FortiGate configuration (global scope) as CLI text."""
    return _client(device).backup()


@mcp.tool()
def fgt_search(path: str, field: str, value: str, device: str | None = None) -> str:
    """Return objects in a table whose `field` equals `value` (client-side filter),
    e.g. fgt_search("firewall/address", "subnet", "10.0.0.10 255.255.255.255")."""
    rows = _client(device).list(path)
    return _j([r for r in rows if str(r.get(field)) == value])


# --- write tools -------------------------------------------------------------
@mcp.tool()
def fgt_create(path: str, object_json: str, device: str | None = None,
               vdom: str | None = None) -> str:
    """Create a new object in a CMDB table. `object_json` is the object body as a
    JSON string, e.g. '{"name":"web","subnet":"10.0.0.10/32"}'."""
    _guard_write()
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.create(path, json.loads(object_json)))


@mcp.tool()
def fgt_update(path: str, name: str, object_json: str, device: str | None = None,
               vdom: str | None = None) -> str:
    """Update (PUT) an existing object by its key. Only the fields you pass are
    changed; others are left as-is by FortiOS."""
    _guard_write()
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.update(path, name, json.loads(object_json)))


@mcp.tool()
def fgt_set(path: str, name: str, object_json: str, key: str = "name",
            device: str | None = None, vdom: str | None = None) -> str:
    """Idempotent create-or-update: updates the object if it exists, otherwise
    creates it (setting `key` to `name`)."""
    _guard_write()
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.set(path, name, json.loads(object_json), key=key))


@mcp.tool()
def fgt_delete(path: str, name: str, device: str | None = None,
               vdom: str | None = None) -> str:
    """Delete an object by its key. Destructive — requires write mode."""
    _guard_write()
    c = _client(device)
    if vdom:
        c.vdom = vdom
    return _j(c.delete(path, name))


@mcp.tool()
def fgt_apply_config(config_path: str, dry_run: bool = True,
                     device: str | None = None) -> str:
    """Apply a declarative YAML/JSON config file (see configs/example.yaml).
    Idempotent: creates missing objects, updates changed ones, leaves the rest.
    Defaults to dry_run=True — set dry_run=False to make changes."""
    _guard_write()
    import fgt_apply
    doc = fgt_apply.load(config_path)
    c = _client(device)
    if doc.get("vdom"):
        c.vdom = doc["vdom"]
    summary = fgt_apply.apply_doc(c, doc, dry_run=dry_run)
    return _j(summary)


def serve():
    if _V2:
        mcp.run(transport=TRANSPORT, host=HOST, port=PORT)
    else:
        mcp.run(transport=TRANSPORT)


if __name__ == "__main__":
    serve()
