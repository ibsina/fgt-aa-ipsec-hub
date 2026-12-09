# FortiGate Configuration Automation via REST API

Toolkit that drives a FortiGate through the FortiOS **CMDB REST API**
(`/api/v2/cmdb`) instead of SSH/CLI pushes, plus an **MCP server** (Docker-ready)
so an AI agent can configure and manage the firewall. Built against the FortiOS
**8.0.3** CMDB Swagger specs (firewall / vpn / certificate / router) kept in this
directory — `tools/gen_reference.py` regenerates `docs/API-REFERENCE.md` from them
(`python3 tools/gen_reference.py > docs/API-REFERENCE.md`; the spec files themselves
are gitignored).

Lives under the `fgt-aa-ipsec-hub` project so the site-to-site IPsec/eBGP lab is
provisioned over the API rather than `paramiko`.

```
fortigate-api/
├── fortiapi.py              # REST client + CLI (token or session auth, VDOM-aware)
├── fgt_apply.py             # apply a declarative YAML/JSON config, idempotently
├── provision_fgt_api.py     # push the IPsec+BGP+policy+VIP lab config via the API
├── devices.example.json     # per-FortiGate host + API token (for the provisioner/MCP)
├── docker-compose.yml       # run the MCP server (Streamable HTTP /mcp)
├── configs/example.yaml     # example declarative config
├── mcp/
│   ├── fortigate_mcp.py     # MCP server (10 tools; mcp 1.x/2.x compatible)
│   ├── Dockerfile           # python:3.12-slim image
│   ├── requirements.txt
│   └── README.md            # MCP + Docker usage
├── tools/
│   ├── fgt_api_user.py      # one-time: create a REST API admin token over SSH
│   └── gen_reference.py     # regenerate docs/API-REFERENCE.md from the Swagger specs
├── test-cert-rotate/
│   └── demo-cert-rotate.py  # end-to-end cert-rotation demo: trap -> leaf -> flip -> verify (--commit)
├── docs/API-REFERENCE.md    # curated endpoint + body-field cheat-sheet
└── tests/                   # mock-FortiOS server + 4 test suites (no device needed)
```

## Quick start

```bash
PY=/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3

# 1. One-time: create a REST API token (the only step that touches SSH).
$PY tools/fgt_api_user.py <fgt-host> --trust 10.0.0.0/16
export FGT_HOST=<fgt-host> FGT_TOKEN=<token>

# 2. Talk to the API.
$PY fortiapi.py ping
$PY fortiapi.py list firewall/address
$PY fortiapi.py set firewall/address --name web --json '{"subnet":"10.0.0.10/32"}'

# 3. Apply a declarative config.
$PY fgt_apply.py configs/example.yaml --dry-run
$PY fgt_apply.py configs/example.yaml
```

## Provision the IPsec/eBGP lab over the API

`provision_fgt_api.py` is the API replacement for the SSH `provision_fgt.py`: it
reads terraform outputs for the peer EIPs and pushes phase1/phase2 tunnels, tunnel
interfaces, firewall policies, VIPs, and the BGP singleton to `hub1`, `hub2`, and
`remote` — idempotently.

```bash
cp devices.example.json devices.json     # fill in each token
$PY provision_fgt_api.py --dry-run
$PY provision_fgt_api.py                 # applies + verifies tunnels/BGP
```

## MCP server (configure & manage the FGT from an agent)

Exposes the API as 10 MCP tools (`fgt_status`, `fgt_list`, `fgt_get`,
`fgt_search`, `fgt_backup`, `fgt_create`, `fgt_update`, `fgt_set`, `fgt_delete`,
`fgt_apply_config`). See [`mcp/README.md`](mcp/README.md).

```bash
export FGT_HOST=<fgt-host> FGT_TOKEN=<token>
docker compose up --build -d            # Streamable HTTP at http://127.0.0.1:8811/mcp
python3 tests/test_mcp_client.py        # initialize -> tools/list -> call
```

Set `FGT_MCP_READ_ONLY=1` to expose only read/backup tools.

## Verify without a device

All four suites run against a mock HTTPS FortiOS server — no hardware needed:

```bash
$PY tests/test_fortiapi.py         # client CRUD, auth, VDOM, 404, batch create
$PY tests/test_integration.py      # example.yaml applied + idempotent re-apply
$PY tests/test_provision_api.py    # IPsec/BGP/policy object building
python3 tests/test_mcp_client.py   # MCP client drives the (containerized) server
```

## Auth notes

- **Token (preferred):** `Authorization: Bearer <token>`. The client also appends the
  `access_token` query param (the swagger `securityDefinition`), which costs nothing — but
  **the header is what authenticates**: on 8.0.2 a request carrying only
  `?access_token=<token>` returns 401 on every endpoint. Hand-written curl must send the header.
- **Session:** set `FGT_USER`/`FGT_PASS`; the client POSTs `/logincheck`.
- **TLS:** FortiGates self-sign — verification off unless `FGT_VERIFY=1`.
- **VDOM:** every call carries `?vdom=<name>` (`root` default); override `--vdom`.
- **Transient drops are retried.** FortiOS sometimes closes the admin HTTPS connection
  without a response while it is busy — a config change (e.g. a `user peer` CA edit or a phase1
  flip) flushes IKE and reloads the mgmt daemons. The client sends `Connection: close` and retries
  such drops up to 3x, so a rotation doesn't die on one lost response.

## Guides

- [`docs/ROTATE-IPSEC-CERT.md`](docs/ROTATE-IPSEC-CERT.md) — rotate the certificate
  used by an IPsec VPN (openssl + curl, install → phase1 flip → verify → cleanup).
  Runnable: [`examples/rotate-ipsec-cert.sh`](examples/rotate-ipsec-cert.sh) — reads the live
  phase1, the user-peer object and its CA first, then supports `--snapshot-only`, `--dry-run`,
  `--rollback <snapshot>` and `--retire-old`.
- [`test-cert-rotate/demo-cert-rotate.py`](test-cert-rotate/demo-cert-rotate.py) — the same flow
  as a live demo, auto-loading hosts/tokens from `devices.json`. Rotates every phase1 on one unit
  or, with `--all`, **every FortiGate at once**. Default mode rolls back (leaves the unit
  unchanged); **`--commit`** installs one shared demo CA on all units, signs a per-unit leaf from
  it, flips every phase1 and **keeps the rotation so every VPN ends up on the new cert** (writes a
  `demo-commit-<ts>.snapshot.json` you can feed back with `--restore` to undo in one command).
  For a live pair, **`--rolling`** rotates the targets **one at a time**, waiting for each unit's
  VPN to come back before touching the next, and **`--persist-ca`** keeps the CA in
  `test-cert-rotate/demo-ca/` so later runs only swap a *leaf* — the peers' trust never changes, so
  a `--rolling --persist-ca hub1 hub2` roll re-leafs one hub, waits, then the other, with no
  tunnel torn down by a trust change.
- [`docs/API-REFERENCE.md`](docs/API-REFERENCE.md) — curated CMDB endpoint/field reference.

## Regenerating the reference

```bash
$PY tools/gen_reference.py > docs/API-REFERENCE.md
```
