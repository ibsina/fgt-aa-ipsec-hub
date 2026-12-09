#!/usr/bin/env python3
"""fortiapi.py - a small, dependency-free FortiOS REST API client + CLI.

Talks to the FortiOS CMDB / monitor REST API (base path /api/v2). Works with
either an API token (recommended) or username/password session login. Every
request can target a VDOM.

Auth (choose one):
  * API token  : Authorization: Bearer <token>   (or ?access_token=<token>)
  * Session    : POST /logincheck with username/password -> session cookie

Config is read from the environment so scripts stay clean:
  FGT_HOST      FortiGate IP / hostname           (required)
  FGT_TOKEN     API token for a REST API admin    (token auth)
  FGT_USER      admin username                    (session auth)
  FGT_PASS      admin password                    (session auth)
  FGT_PORT      admin HTTPS port                  (default 443)
  FGT_VDOM      default VDOM                      (default "root")
  FGT_VERIFY    "1" to verify TLS cert            (default: skip; FGTs self-sign)

CLI examples:
  fortiapi.py ping
  fortiapi.py list firewall/address
  fortiapi.py get firewall/address --name web-server
  fortiapi.py set firewall/address --name web-server \
      --json '{"subnet":"10.0.0.10/32","comment":"created via API"}'
  fortiapi.py delete firewall/address --name web-server
  fortiapi.py backup backup.conf
  fortiapi.py raw GET /api/v2/monitor/system/status
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar


class FortiAPIError(RuntimeError):
    """Raised when the FortiGate returns a non-success status."""

    def __init__(self, status_code, body, url):
        self.status_code = status_code
        self.body = body
        self.url = url
        super().__init__(f"HTTP {status_code} for {url}: {body}")


class FortiGate:
    def __init__(self, host, token=None, username=None, password=None,
                 port=443, vdom="root", verify=False, timeout=30):
        self.host = host
        self.port = int(port)
        self.vdom = vdom
        self.token = token
        self.username = username
        self.password = password
        self.timeout = timeout
        self.base = f"https://{host}:{port}"
        self._ctx = ssl.create_default_context()
        if not verify:
            self._ctx.check_hostname = False
            self._ctx.verify_mode = ssl.CERT_NONE
        # Cookie jar only needed for session auth.
        self._jar = CookieJar()
        self._csrf = None
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self._ctx),
            urllib.request.HTTPCookieProcessor(self._jar),
        )

    # ---- low level ------------------------------------------------------
    def _request(self, method, path, params=None, data=None, raw=False):
        """Send one request. `path` may be a full '/api/...' path or a bare
        cmdb path like 'firewall/address' (auto-prefixed with /api/v2/cmdb)."""
        if not path.startswith("/api/"):
            path = "/api/v2/cmdb/" + path.lstrip("/")
        params = dict(params or {})
        if self.vdom is not None and "vdom" not in params:
            params["vdom"] = self.vdom
        if self.token and "access_token" not in params:
            # Token in the query string is universally supported across versions.
            params["access_token"] = self.token
        query = ("?" + urllib.parse.urlencode(params, doseq=True)) if params else ""
        url = self.base + path + query

        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        elif self._csrf and method in ("POST", "PUT", "DELETE"):
            # Session auth: FortiOS requires the CSRF token on mutating requests.
            headers["X-CSRFTOKEN"] = self._csrf
        body = None
        if data is not None:
            if isinstance(data, (dict, list)):
                body = json.dumps(data).encode()
                headers["Content-Type"] = "application/json"
            else:
                body = data.encode() if isinstance(data, str) else data

        # Force a fresh TCP connection per request: FortiOS closes idle keep-alive
        # sockets, and reusing one yields "Remote end closed connection without
        # response" on the next call.
        headers.setdefault("Connection", "close")
        req = urllib.request.Request(url, data=body, method=method, headers=headers)

        # FortiOS sometimes drops the admin HTTPS connection without a response while
        # it is busy (e.g. a config change flushes IKE and reloads the mgmt daemons).
        # Retry those transient drops; a create that DID land comes back as a duplicate
        # (-5), which the caller already handles.
        attempts = 3
        for attempt in range(1, attempts + 1):
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    payload = resp.read()
                    if raw:
                        return resp.status, payload.decode("utf-8", "replace")
                    return resp.status, json.loads(payload or b"{}")
            except urllib.error.HTTPError as e:
                payload = e.read().decode("utf-8", "replace")
                raise FortiAPIError(e.code, payload, url) from None
            except (http.client.RemoteDisconnected, http.client.BadStatusLine,
                    ConnectionResetError, BrokenPipeError,
                    urllib.error.URLError) as e:
                if attempt >= attempts:
                    raise
                time.sleep(0.5 * attempt)

    # ---- auth -----------------------------------------------------------
    def login(self):
        """Establish a session (only needed for username/password auth).

        FortiOS 7.6.3+/8.0 removed the /logincheck session cookie; session login is
        now POST /api/v2/authentication with a JSON body plus Origin/Referer headers.
        The CSRF cookie returned is replayed as the X-CSRFTOKEN header on writes.
        """
        if self.token or not self.username:
            return self
        body = json.dumps({"username": self.username,
                           "password": self.password or ""}).encode()
        req = urllib.request.Request(
            self.base + "/api/v2/authentication", data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "Origin": self.base, "Referer": self.base + "/login"})
        with self._opener.open(req, timeout=self.timeout) as resp:
            status = resp.status
            data = json.loads(resp.read() or b"{}")
        if data.get("status_message") != "LOGIN_SUCCESS" and data.get("status") != 6:
            raise FortiAPIError(status, json.dumps(data), self.base + "/api/v2/authentication")
        for c in self._jar:
            if c.name.startswith("ccsrf"):
                self._csrf = c.value
        return self

    def ping(self):
        """Return the system status dict (also validates auth)."""
        _, data = self._request("GET", "/api/v2/monitor/system/status")
        return data

    # ---- CMDB CRUD ------------------------------------------------------
    def get(self, path, name=None, params=None):
        """Read one object (name given) or list the whole table."""
        if name is not None:
            path = f"{path.rstrip('/')}/{urllib.parse.quote(str(name), safe='')}"
        _, data = self._request("GET", path, params=params)
        res = data.get("results")
        if isinstance(res, list) and len(res) == 1:
            return res[0]
        return res

    def list(self, path, params=None):
        """Return the list of objects in a table."""
        res = self.get(path, params=params)
        if res is None:
            return []
        return res if isinstance(res, list) else [res]

    def create(self, path, obj):
        """POST a new object (or a list of objects for batch create)."""
        _, data = self._request("POST", path, data=obj)
        return data

    def update(self, path, name, obj):
        """PUT (replace) an existing object by its key."""
        p = f"{path.rstrip('/')}/{urllib.parse.quote(str(name), safe='')}"
        _, data = self._request("PUT", p, data=obj)
        return data

    def delete(self, path, name):
        p = f"{path.rstrip('/')}/{urllib.parse.quote(str(name), safe='')}"
        _, data = self._request("DELETE", p)
        return data

    def set(self, path, name, obj, key="name"):
        """Idempotent create-or-update: PUT if it exists, else POST."""
        try:
            self.get(path, name=name)
            return self.update(path, name, obj)
        except FortiAPIError as e:
            if e.status_code == 404:
                payload = dict(obj)
                payload.setdefault(key, name)
                return self.create(path, payload)
            raise

    # ---- whole-config backup / restore ---------------------------------
    def backup(self, scope="global"):
        _, text = self._request("GET", "/api/v2/monitor/system/config/backup",
                                params={"scope": scope}, raw=True)
        return text

    def restore(self, config_text):
        _, data = self._request("POST", "/api/v2/monitor/system/config/restore",
                                data=config_text)
        return data


def client_from_env(**overrides):
    return FortiGate(
        host=overrides.get("host") or os.environ["FGT_HOST"],
        token=overrides.get("token") or os.environ.get("FGT_TOKEN"),
        username=overrides.get("username") or os.environ.get("FGT_USER"),
        password=overrides.get("password") or os.environ.get("FGT_PASS"),
        port=overrides.get("port") or os.environ.get("FGT_PORT", 443),
        vdom=overrides.get("vdom") or os.environ.get("FGT_VDOM", "root"),
        verify=bool(int(os.environ.get("FGT_VERIFY", "0"))),
    )


def _cli():
    ap = argparse.ArgumentParser(description="FortiOS REST API CLI")
    ap.add_argument("--vdom", help="VDOM to target (default $FGT_VDOM or root)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ping")
    p = sub.add_parser("list"); p.add_argument("path")
    p = sub.add_parser("get"); p.add_argument("path"); p.add_argument("--name")
    p = sub.add_parser("set"); p.add_argument("path"); p.add_argument("--name", required=True)
    p.add_argument("--json", required=True, help="object body as JSON")
    p = sub.add_parser("delete"); p.add_argument("path"); p.add_argument("--name", required=True)
    p = sub.add_parser("backup"); p.add_argument("file")
    p = sub.add_parser("raw"); p.add_argument("method"); p.add_argument("path")
    p.add_argument("--data")

    args = ap.parse_args()
    fgt = client_from_env(vdom=args.vdom) if args.vdom else client_from_env()
    if args.cmd != "backup":
        fgt.login()

    if args.cmd == "ping":
        print(json.dumps(fgt.ping(), indent=2))
    elif args.cmd == "list":
        print(json.dumps(fgt.list(args.path), indent=2))
    elif args.cmd == "get":
        print(json.dumps(fgt.get(args.path, name=args.name), indent=2))
    elif args.cmd == "set":
        print(json.dumps(fgt.set(args.path, args.name, json.loads(args.json)), indent=2))
    elif args.cmd == "delete":
        print(json.dumps(fgt.delete(args.path, args.name), indent=2))
    elif args.cmd == "backup":
        with open(args.file, "w") as fh:
            fh.write(fgt.backup())
        print(f"wrote {args.file}")
    elif args.cmd == "raw":
        data = json.loads(args.data) if args.data else None
        _, out = fgt._request(args.method.upper(), args.path, data=data)
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    try:
        _cli()
    except (FortiAPIError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
