#!/usr/bin/env python3
"""Clean re-test of the CMDB cert install: one FRESH cert per shape so that
duplicate-content detection (-56) cannot confound the result."""
import json
import os
import ssl
import subprocess
import sys
import urllib.request

FGT = "43.217.194.200"
TOKEN = sys.argv[1]
WORK = "/home/ubuntu/.hermes/cache/scratch/cmdbclean"
os.makedirs(WORK, exist_ok=True)
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def api(method, path, body=None):
    req = urllib.request.Request(
        f"https://{FGT}:8443/api/v2{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        method=method)
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=40) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"raw_http": e.code}


def fresh(tag):
    key, csr, crt, ext = (f"{WORK}/{tag}.key", f"{WORK}/{tag}.csr",
                          f"{WORK}/{tag}.crt", f"{WORK}/leaf.ext")
    with open(ext, "w") as fh:
        fh.write("basicConstraints=critical,CA:FALSE\n"
                 "keyUsage=critical,digitalSignature,keyEncipherment\n"
                 "extendedKeyUsage=serverAuth,clientAuth\n")
    subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
    subprocess.run(["openssl", "req", "-new", "-key", key, "-out", csr, "-subj", f"/CN={tag}"],
                   check=True, capture_output=True)
    subprocess.run(["openssl", "x509", "-req", "-in", csr, "-signkey", key, "-out", crt,
                    "-days", "365", "-sha256", "-extfile", ext], check=True, capture_output=True)
    return open(crt).read(), open(key).read()


cases = [
    ("A cert+key, no password", lambda c, k: {"name": "cl-a", "range": "vdom",
                                              "certificate": c, "private-key": k}),
    ("B cert+key+password set", lambda c, k: {"name": "cl-b", "range": "vdom",
                                              "certificate": c, "private-key": k,
                                              "password": "Ftnt123"}),
    ("C cert only, no key", lambda c, k: {"name": "cl-c", "range": "vdom",
                                          "certificate": c}),
    ("D no range field", lambda c, k: {"name": "cl-d", "certificate": c, "private-key": k}),
]
for label, build in cases:
    c, k = fresh(label.split()[0].lower())
    r = api("POST", "/cmdb/vpn.certificate/local?vdom=root", build(c, k))
    print(f"{label:26} status={r.get('status')} http={r.get('http_status')} "
          f"err={r.get('error')} cli_error={r.get('cli_error')}")
