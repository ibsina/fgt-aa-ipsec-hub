#!/usr/bin/env python3
"""Integration check: apply configs/example.yaml to the mock FortiOS server.

Confirms the real example config parses and that a first apply creates
everything, while a second apply is a no-op (idempotency).

Run:  python3 tests/test_integration.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_fortiapi import start_server  # noqa: E402
from fortiapi import FortiGate  # noqa: E402
import fgt_apply  # noqa: E402

TOKEN = "test-token-123"
CFG = Path(__file__).resolve().parent.parent / "configs/example.yaml"


def main():
    srv, port = start_server()
    fgt = FortiGate("127.0.0.1", token=TOKEN, port=port, vdom="root", verify=False)
    doc = fgt_apply.load(str(CFG))

    s1 = fgt_apply.apply_doc(fgt, doc)
    assert s1["created"] == len([i for o in doc["objects"] for i in o["items"]]), s1
    assert s1["errors"] == 0, s1

    s2 = fgt_apply.apply_doc(fgt, doc)
    assert s2["created"] == 0 and s2["updated"] == 0 and s2["unchanged"] == s1["created"], s2

    # policy uses a numeric key
    pol = fgt.get("firewall/policy", name="100")
    assert pol["name"] == "allow-web-inbound", pol

    srv.shutdown()
    print(f"PASS - example.yaml applied: {s1}")
    print(f"       second apply (idempotent): {s2}")


if __name__ == "__main__":
    main()
