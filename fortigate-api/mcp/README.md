# FortiGate MCP server

An MCP (Model Context Protocol) server that exposes the FortiOS REST API as
tools, so an MCP client (Claude Desktop, Hermes, Cursor, …) can **read and change
a FortiGate**. Runs either directly (`python3 mcp/fortigate_mcp.py`, stdio) or in
Docker (Streamable HTTP on `/mcp`).

## Tools

| Tool | Purpose |
|---|---|
| `fgt_status` | connectivity/auth check + version, serial |
| `fgt_list` | list a CMDB table (`firewall/address`, `firewall/policy`, …) |
| `fgt_get` | read one object by its key |
| `fgt_search` | filter a table by field == value |
| `fgt_backup` | download full config as CLI text |
| `fgt_create` | create an object from JSON |
| `fgt_update` | PUT-update an object |
| `fgt_set` | idempotent create-or-update |
| `fgt_delete` | delete an object |
| `fgt_apply_config` | apply a declarative YAML/JSON file (dry-run by default) |

Every tool takes an optional `device` argument to target a named FortiGate when
`FGT_DEVICES` points at a JSON file.

## Run with Docker

```bash
cd fortigate-api
export FGT_HOST=10.0.0.5 FGT_TOKEN=<api-token>      # one FortiGate
docker compose up --build -d
docker compose logs -f                                # -> Uvicorn on :8811
```

The server listens on `http://127.0.0.1:8811/mcp` (Streamable HTTP). Verify with
the bundled client:

```bash
python3 tests/test_mcp_client.py                      # initialize -> tools/list -> call
```

`devices.json` (mounted by compose) selects which FortiGate each call targets via
the `device` argument — see the section above.

## Add to Hermes as an MCP connection

```bash
hermes mcp add fortigate --url http://127.0.0.1:8811/mcp   # prompts: no auth, enable all tools
hermes mcp list          # fortigate ... ✓ enabled
hermes mcp test fortigate
```

The tools appear as `mcp_fortigate_*` (e.g. `mcp_fortigate_fgt_list`). Load them
with `/reload-mcp` or start a new Hermes session. Any MCP host works the same way
(Claude Desktop, Cursor, …) — point it at the same URL.

## Multiple FortiGates (`device` argument)

The compose file mounts `../devices.json` and sets `FGT_DEVICES=/app/devices.json`.
Every tool then accepts `device="hub1" | "hub2" | "remote"`. The lab's
`devices.json` holds the three live FortiGates (host, port 8443, API token).

Tokens are minted on FortiOS 8.0 with:
```bash
python3 tools/fgt_gen_token.py <fgt-ip> --ssh-user api-admin \
    --ssh-key /home/ubuntu/projects/fgt-aa-ipsec-hub/isina-key-my.pem \
    --admin-pass '<api-admin-password>' --api-user hermes-api \
    --trust <this-host-ip>/32 --port 8443
```

### Read-only mode

Set `FGT_MCP_READ_ONLY=1` to expose only `fgt_status`, `fgt_list`, `fgt_get`,
`fgt_search`, `fgt_backup` — the write tools return a permission error. Recommended
when letting an agent explore a production firewall.

## Run without Docker (stdio)

```bash
pip install -r mcp/requirements.txt
export FGT_HOST=10.0.0.5 FGT_TOKEN=<api-token>
python3 mcp/fortigate_mcp.py                          # speaks MCP over stdio
```

Client config (e.g. Claude Desktop `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "fortigate": {
      "command": "python3",
      "args": ["/home/ubuntu/projects/fgt-aa-ipsec-hub/fortigate-api/mcp/fortigate_mcp.py"],
      "env": { "FGT_HOST": "10.0.0.5", "FGT_TOKEN": "<api-token>" }
    }
  }
}
```

For HTTP transport, point an MCP client at `http://127.0.0.1:8811/mcp`.

## Configuration (env)

| Var | Meaning | Default |
|---|---|---|
| `FGT_HOST` | FortiGate IP/hostname | — (required) |
| `FGT_TOKEN` | REST API token | — |
| `FGT_USER` / `FGT_PASS` | session-auth credentials (if no token) | — |
| `FGT_PORT` | admin HTTPS port | `443` |
| `FGT_VDOM` | default VDOM | `root` |
| `FGT_VERIFY` | `1` to verify TLS cert | `0` |
| `FGT_DEVICES` | JSON file of named devices | — |
| `FGT_MCP_READ_ONLY` | `1` = read-only tools | `0` |
| `FGT_MCP_TRANSPORT` | `stdio` / `streamable-http` | `stdio` |
| `FGT_MCP_HOST` / `FGT_MCP_PORT` | HTTP bind | `127.0.0.1` / `8811` |

## Notes

- The server auto-detects MCP 1.x (FastMCP) or 2.x (MCPServer), so it runs on
  Python 3.12 (image) or 3.14 (host).
- It is a thin wrapper over `../fortiapi.py`; the REST contract is documented in
  `../docs/API-REFERENCE.md`.
- Binding the port to loopback by default; put TLS + auth (e.g. FortiWeb MCP
  Security / an API gateway) in front before exposing it.
