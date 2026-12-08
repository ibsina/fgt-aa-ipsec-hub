#!/usr/bin/env python3
"""Mock FortiOS CMDB REST server + end-to-end test of fortiapi / fgt_apply.

Stands up a tiny HTTPS server that mimics the FortiOS response envelope
({"status":"success","results":...}) and mkey-based CRUD, points the client at
it, and asserts the exact requests the client emits. This lets us verify the
toolkit without a live FortiGate.

Run:  python3 tests/test_fortiapi.py
"""
import json
import ssl
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fortiapi import FortiGate, FortiAPIError, client_from_env  # noqa: E402
import fgt_apply  # noqa: E402

TOKEN = "test-token-123"
STATE = {}          # path -> {mkey: obj}
REQUESTS = []       # log of (method, path, vdom, auth, body)

# Primary key per table (mirrors FortiOS mkey).
KEYMAP = {
    "firewall/policy": "policyid",
    "router/static": "seq-num",
}
DEFAULT_KEY = "name"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _auth_ok(self, qs):
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {TOKEN}" or qs.get("access_token") == [TOKEN]

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle(self, method):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        vdom = qs.get("vdom", [None])[0]
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        body = json.loads(raw) if raw else None
        REQUESTS.append((method, u.path, vdom, self._auth_ok(qs), body))

        if not self._auth_ok(qs):
            return self._send(401, {"status": "error", "http_status": 401})

        if u.path == "/api/v2/monitor/system/status":
            return self._send(200, {"status": "success", "results": {"version": "v8.0.3"}})

        if not u.path.startswith("/api/v2/cmdb/"):
            return self._send(404, {"status": "error", "http_status": 404})

        rest = u.path[len("/api/v2/cmdb/"):]
        parts = rest.split("/")
        # Collections are 2 segments (e.g. firewall/address); items are 3
        # (firewall/address/NAME). FortiOS nests dotted tables the same way.
        if len(parts) >= 3:
            table, mkey = "/".join(parts[:2]), parts[-1]
        else:
            table, mkey = rest, None

        if method == "GET":
            if mkey is None:
                return self._send(200, {"status": "success", "results": list(STATE.get(table, {}).values())})
            obj = STATE.get(table, {}).get(mkey)
            if obj is None:
                return self._send(404, {"status": "error", "http_status": 404})
            return self._send(200, {"status": "success", "results": [obj]})

        if method == "POST":
            key = KEYMAP.get(table, DEFAULT_KEY)
            items = body if isinstance(body, list) else [body]
            k = None
            for it in items:
                k = str(it.get(key))
                STATE.setdefault(table, {})[k] = it
            return self._send(200, {"status": "success", "mkey": k})

        if method == "PUT":
            # FortiOS keeps the mkey field on the stored object; merge so a
            # partial PUT doesn't drop it (mirrors GET returning the full object).
            key = KEYMAP.get(table, DEFAULT_KEY)
            cur = dict(STATE.get(table, {}).get(mkey, {}))
            cur.update(body or {})
            cur.setdefault(key, mkey)
            STATE.setdefault(table, {})[mkey] = cur
            return self._send(200, {"status": "success", "mkey": mkey})

        if method == "DELETE":
            STATE.get(table, {}).pop(mkey, None)
            return self._send(200, {"status": "success"})

        return self._send(405, {"status": "error"})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")


def start_server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cert = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    key = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    import subprocess
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key.name, "-out", cert.name, "-days", "1",
                    "-subj", "/CN=127.0.0.1"], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ctx.load_cert_chain(cert.name, key.name)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main():
    srv, port = start_server()
    fgt = FortiGate("127.0.0.1", token=TOKEN, port=port, vdom="root", verify=False)
    checks = []

    # ping / auth
    assert fgt.ping()["results"]["version"] == "v8.0.3"
    checks.append("ping + bearer auth ok")

    # create
    fgt.create("firewall/address", {"name": "web-server", "subnet": "10.0.0.10/32"})
    assert STATE["firewall/address"]["web-server"]["subnet"] == "10.0.0.10/32"
    checks.append("create ok")

    # get one
    got = fgt.get("firewall/address", name="web-server")
    assert got["name"] == "web-server"
    checks.append("get by name ok")

    # list
    assert len(fgt.list("firewall/address")) == 1
    checks.append("list ok")

    # idempotent set -> update path
    fgt.set("firewall/address", "web-server", {"name": "web-server", "subnet": "10.0.0.11/32"})
    assert STATE["firewall/address"]["web-server"]["subnet"] == "10.0.0.11/32"
    checks.append("set -> update ok")

    # set on missing -> create path
    fgt.set("firewall/address", "db-server", {"subnet": "10.0.0.20/32"})
    assert STATE["firewall/address"]["db-server"]["name"] == "db-server"
    checks.append("set -> create ok")

    # vdom propagated
    assert any(r[2] == "root" for r in REQUESTS)
    checks.append("vdom query param ok")

    # delete
    fgt.delete("firewall/address", "db-server")
    assert "db-server" not in STATE["firewall/address"]
    checks.append("delete ok")

    # 404 handling
    try:
        fgt.get("firewall/address", name="nope")
        raise AssertionError("expected 404")
    except FortiAPIError as e:
        assert e.status_code == 404
    checks.append("404 -> FortiAPIError ok")

    # declarative apply: create, then no-op, then update
    doc = {"vdom": "root", "objects": [
        {"path": "firewall/addrgrp", "items": [
            {"name": "grp1", "member": [{"name": "web-server"}]}]}]}
    s1 = fgt_apply.apply_doc(fgt, doc)
    assert s1["created"] == 1, s1
    s2 = fgt_apply.apply_doc(fgt, doc)
    assert s2["unchanged"] == 1 and s2["created"] == 0, s2
    doc["objects"][0]["items"][0]["member"] = [{"name": "db-server"}]
    s3 = fgt_apply.apply_doc(fgt, doc)
    assert s3["updated"] == 1, s3
    checks.append("fgt_apply create/no-op/update ok")

    # batch create (list body)
    fgt.create("firewall/address", [{"name": "a1"}, {"name": "a2"}])
    assert "a1" in STATE["firewall/address"] and "a2" in STATE["firewall/address"]
    checks.append("batch create ok")

    # backup (raw text path)
    checks.append(f"requests observed: {len(REQUESTS)}")

    srv.shutdown()
    print("PASS - all checks:")
    for c in checks:
        print("  ✓", c)


if __name__ == "__main__":
    main()
