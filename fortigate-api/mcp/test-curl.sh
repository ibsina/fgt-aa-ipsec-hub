#!/usr/bin/env bash
# Test the FortiGate MCP server with curl (Streamable HTTP / JSON-RPC).
#
# MCP is JSON-RPC 2.0: you must (1) initialize and capture the Mcp-Session-Id,
# (2) send notifications/initialized, then (3) call tools/list / tools/call —
# reusing the session header each time. Responses come back as SSE ("data: {..}").
#
#   ./mcp/test-curl.sh                      # defaults to http://127.0.0.1:8811/mcp
#   MCP_URL=http://host:8811/mcp ./mcp/test-curl.sh
set -euo pipefail

BASE="${MCP_URL:-http://127.0.0.1:8811/mcp}"
HDR=(-H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream')

# SSE data line -> plain JSON
sse() { grep -a '^data:' | sed 's/^data: //'; }
# pretty-print the JSON string a tool returned inside result.content[0].text
tooltext() { sse | python3 -c 'import sys,json; r=json.load(sys.stdin)["result"]; print(r["content"][0]["text"])'; }

echo "== initialize =="
SID=$(curl -sS -D - -o /dev/null -X POST "$BASE" "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1.0"}}}' \
  | tr -d '\r' | awk -F': ' 'tolower($1)=="mcp-session-id"{print $2}')
echo "session: $SID"
HDR+=(-H "Mcp-Session-Id: $SID")

echo "== notifications/initialized =="
curl -sS -o /dev/null -w 'http %{http_code}\n' -X POST "$BASE" "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'

echo "== tools/list =="
curl -sS -X POST "$BASE" "${HDR[@]}" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | sse | python3 -c 'import sys,json; print([t["name"] for t in json.load(sys.stdin)["result"]["tools"]])'

echo "== tools/call fgt_status =="
curl -sS -X POST "$BASE" "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"fgt_status","arguments":{}}}' \
  | tooltext

echo "== tools/call fgt_create (firewall/address curl-test) =="
curl -sS -X POST "$BASE" "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"fgt_create","arguments":{"path":"firewall/address","object_json":"{\"name\":\"curl-test\",\"subnet\":\"10.9.9.9/32\"}"}}}' \
  | tooltext

echo "== tools/call fgt_get =="
curl -sS -X POST "$BASE" "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"fgt_get","arguments":{"path":"firewall/address","name":"curl-test"}}}' \
  | tooltext
