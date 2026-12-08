#!/usr/bin/env python3
"""fgt_apply.py - apply a declarative config file to a FortiGate via the REST API.

The file (YAML or JSON) describes CMDB tables and the objects you want present.
Every object is applied idempotently: missing -> created, changed -> updated,
identical -> left alone. Nothing is ever deleted unless you pass --prune.

Format:
    vdom: root
    objects:
      - path: firewall/address        # CMDB path under /api/v2/cmdb
        key: name                     # primary-key field (default: name)
        items:
          - {name: web-server, subnet: 10.0.0.10/32, comment: "via API"}
      - path: firewall/addrgrp
        items:
          - name: web-servers
            member: [{name: web-server}]
      - path: firewall/policy
        key: policyid                 # numeric key for policies
        items:
          - policyid: 100
            name: allow-web
            srcintf: [{name: port2}]
            dstintf: [{name: port1}]
            srcaddr: [{name: all}]
            dstaddr: [{name: web-server}]
            service: [{name: HTTPS}]
            action: accept
            schedule: always
            nat: enable

Usage:
    export FGT_HOST=... FGT_TOKEN=...
    python3 fgt_apply.py configs/example.yaml --dry-run
    python3 fgt_apply.py configs/example.yaml
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fortiapi import FortiAPIError, client_from_env


def load(path):
    text = Path(path).read_text()
    if path.endswith((".yaml", ".yml")):
        try:
            import yaml
        except ImportError:
            sys.exit("PyYAML not installed; use a .json config or `pip install pyyaml`")
        return yaml.safe_load(text)
    return json.loads(text)


_IGNORE = ("q_origin_key", "q_type", "uuid", "psksecret")


def _clean(v):
    """Normalize a live/desired value for comparison:
    - drop FortiOS-injected metadata (q_origin_key, q_type, uuid);
    - drop psksecret, which the device returns masked as 'ENC XXXX' and can never
      be read back, so comparing it would flag phase1 as changed on every run;
    - stringify numbers (FortiOS returns e.g. dpd-retryinterval as "2", not 2)."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if k not in _IGNORE}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return str(v)
    return v


def subset_changed(existing, desired):
    """True if any desired key/field differs from the live object (after stripping
    device metadata and normalizing nested lists/dicts)."""
    if not isinstance(existing, dict):
        return True
    cur = _clean(existing)
    for k, v in desired.items():
        if k in _IGNORE:
            continue
        if _clean(cur.get(k)) != _clean(v):
            return True
    return False


def apply_doc(fgt, doc, dry_run=False, prune=False):
    summary = {"created": 0, "updated": 0, "unchanged": 0, "deleted": 0, "errors": 0}
    for section in doc.get("objects", []):
        path = section["path"]
        key = section.get("key", "name")
        items = section.get("items", [])
        for item in items:
            mkey = item[key]
            try:
                live = fgt.get(path, name=mkey)
            except FortiAPIError as e:
                if e.status_code == 404:
                    live = None
                else:
                    print(f"  ! {path}/{mkey}: {e}")
                    summary["errors"] += 1
                    continue
            if live is None:
                print(f"  + create {path}/{mkey}")
                if not dry_run:
                    payload = dict(item)
                    fgt.create(path, payload)
                summary["created"] += 1
            elif subset_changed(live, item):
                print(f"  ~ update {path}/{mkey}")
                if not dry_run:
                    fgt.update(path, mkey, item)
                summary["updated"] += 1
            else:
                print(f"  = {path}/{mkey} unchanged")
                summary["unchanged"] += 1

        if prune:
            managed = {i[key] for i in items}
            for live in fgt.list(path):
                lm = live.get(key)
                if lm not in managed and live.get("comment", "").startswith("managed:"):
                    print(f"  - prune {path}/{lm}")
                    if not dry_run:
                        fgt.delete(path, lm)
                    summary["deleted"] += 1
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune", action="store_true",
                    help="delete objects tagged comment=managed:* not in the file")
    ap.add_argument("--vdom")
    args = ap.parse_args()

    doc = load(args.config)
    fgt = client_from_env(vdom=args.vdom or doc.get("vdom"))
    fgt.login()
    print(f"Applying {args.config} to {fgt.host} (vdom={fgt.vdom})"
          + (" [dry-run]" if args.dry_run else ""))
    summary = apply_doc(fgt, doc, dry_run=args.dry_run, prune=args.prune)
    print("Summary: " + ", ".join(f"{k}={v}" for k, v in summary.items()))
    sys.exit(1 if summary["errors"] else 0)


if __name__ == "__main__":
    main()
