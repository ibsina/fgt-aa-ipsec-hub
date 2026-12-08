#!/usr/bin/env python3
"""Run the mock FortiOS CMDB server on 127.0.0.1:9443 for manual/container tests.

  python3 tests/serve_mock.py &
  FGT_HOST=127.0.0.1 FGT_PORT=9443 FGT_TOKEN=test-token-123 python3 fortiapi.py ping

Token: test-token-123 (fixed).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fortiapi  # noqa: E402
from http.server import HTTPServer  # noqa: E402
import ssl  # noqa: E402
import tempfile  # noqa: E402
import subprocess  # noqa: E402


def main():
    # Bind 0.0.0.0 so a sibling container (the MCP server) can reach it.
    srv = HTTPServer(("0.0.0.0", 9443), test_fortiapi.Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cert = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    key = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key.name, "-out", cert.name, "-days", "1",
                    "-subj", "/CN=127.0.0.1"], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ctx.load_cert_chain(cert.name, key.name)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    print("mock FortiOS on https://0.0.0.0:9443 (token test-token-123)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
