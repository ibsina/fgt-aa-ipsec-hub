#!/usr/bin/env python3
"""Generate a curated Markdown reference from the FortiOS 8.0 Swagger specs.

Reads the three attached CMDB specs (firewall / vpn / router) and emits, for each
config path: the HTTP methods available, the primary key, and the writable body
fields (name + type) for create/update. This turns multi-MB Swagger dumps into a
single greppable cheat-sheet you can consult while writing config.

Usage:  python3 tools/gen_reference.py <spec.json> [...] > docs/API-REFERENCE.md
"""
import json
import sys
from pathlib import Path

# Local copies of the FortiOS 8.0.3 CMDB Swagger specs, kept in this directory
# (untracked — they are inputs, not deliverables). Override on the command line.
SPECS = [
    "FortiOS 8.0 FortiOS 8.0.3 Configuration API firewall.json",
    "FortiOS 8.0 FortiOS 8.0.3 Configuration API vpn.json",
    "FortiOS 8.0 FortiOS 8.0.3 Configuration API certificate.json",
    "FortiOS 8.0 FortiOS 8.0.3 Configuration API router.json",
]


def resolve_spec(p):
    """Spec paths in SPECS are relative to this repo's fortigate-api/ dir, so the
    generator works regardless of the current working directory."""
    path = Path(p)
    return path if path.is_absolute() else Path(__file__).resolve().parent.parent / p


def body_fields(op):
    """Return list of (field, type) from a create/update op's body schema."""
    for p in op.get("parameters", []):
        if p.get("in") == "body":
            props = (p.get("schema") or {}).get("properties") or {}
            out = []
            for k, v in props.items():
                t = v.get("type") or ("enum" if v.get("enum") else "object")
                out.append((k, t))
            return out
    return []


def primary_key(path):
    """Last {token} in the item path, e.g. /firewall/address/{name} -> name."""
    seg = path.rstrip("/").split("/")[-1]
    return seg.strip("{}") if seg.startswith("{") else None


def main():
    specs = sys.argv[1:] or SPECS
    print("# FortiOS 8.0 Configuration API — Curated Reference\n")
    names = " / ".join(resolve_spec(s).stem.split("API ")[-1] for s in specs)
    print(f"Generated from the FortiOS 8.0.3 CMDB Swagger specs ({names}).")
    print("Base URL: `https://<fgt>:<port>/api/v2/cmdb`. Auth: `Authorization: Bearer ***")
    print("(required on 8.0.2 — the `?access_token=<token>` query form returns 401);")
    print("optional `&vdom=<name>` (default `root`).\n")
    print("| Method | Meaning |")
    print("|---|---|")
    print("| GET (collection) | list all objects |")
    print("| GET (item) | read one object by key |")
    print("| POST (collection) | create object(s) |")
    print("| PUT (item) | update one object |")
    print("| DELETE (item) | delete one object |\n")

    for spec_path in specs:
        data = json.loads(resolve_spec(spec_path).read_text())
        name = Path(spec_path).name
        title = data.get("info", {}).get("title", "FortiOS CMDB")
        print(f"\n## Spec: `{name}`\n")
        for path, ops in sorted(data.get("paths", {}).items()):
            if path.endswith("}") or any(p.endswith("}") for p in ops):
                continue
            pk = primary_key(path) if path.rstrip("/").split("/")[-1].startswith("{") else None
            methods = ",".join(sorted(k.upper() for k in ops if k in
                                      ("get", "post", "put", "delete", "patch")))
            print(f"### `{path}`")
            print(f"Methods: {methods}")
            post = ops.get("post") or ops.get("put") or {}
            summary = (post.get("summary") or "").split("\n")[0].strip()
            if summary:
                print(f"Summary: {summary}")
            fields = body_fields(post)
            if fields:
                print(f"Body fields ({len(fields)}): "
                      + ", ".join(f"`{f}`" for f, _ in fields[:40])
                      + (" ..." if len(fields) > 40 else ""))
            print()


if __name__ == "__main__":
    main()
