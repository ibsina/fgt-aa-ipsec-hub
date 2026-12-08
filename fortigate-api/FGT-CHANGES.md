# Changes made to the FortiGates (for API access)

Recorded for the lab. Only additive changes were made — no firewall policy,
route, VIP, or tunnel config was written (provisioning was run `--dry-run` only).

---

## 2026-12-08 (later) — current deployment, region ap-southeast-5

The lab was destroyed and redeployed, so the addresses and the API access below
supersede the block further down (that one was the earlier Seoul deployment).

**All units were destroyed again at 2026-12-08 15:2x UTC** (`destroy-20261208-1516.log`,
98 resources). The API users below live on those instances, so they are gone with them —
re-create them on the next `terraform apply` with `tools/fgt_api_user.py`. The EIPs and
tokens in `devices.json` are stale until then.

Current units (EIPs change on every redeploy):

| Unit | EIP | admin port | REST API user |
|---|---|---|---|
| hub1 (A/A, AS 7115) | 43.217.194.200 | 8443 | `admin-api` |
| hub2 (A/A, AS 7116) | 56.69.9.36 | 8443 | *(none)* |
| remote branch (AS 65010) | 56.69.218.176 | 8443 | `admin-api` |

- `admin-api` is a `config system api-user` with accprofile `admin-api`
  (`vpngrp`/`fwgrp`/`netgrp`/`sysgrp` read-write, `cli-config` enabled) and the
  token in `devices.json` (git/docker-ignored).
- Admin login on all three is still key-only from the Hermes host
  (`admin@<eip>` + `isina-key-my.pem`); no password account was added.
- **hub2 has no API user yet** — the branch↔hub2 tunnel is still manageable over
  SSH only. Add one with `tools/fgt_api_user.py` before automating hub2.
- Local certificates on hub1: `vpn-cert-2026`, `vpn-cert3-2026` (both self-signed
  and **CA:TRUE**, so neither is selectable as an IPsec certificate — see
  `docs/ROTATE-IPSEC-CERT.md`; the tunnels still authenticate with
  `Fortinet_Factory` + the `fgt-peer` user peer). No other state was changed on
  the units by the certificate work; every test certificate was removed.

---

## 2026-12-08 — earlier Seoul deployment (43.217.1.184 / 43.217.51.253 / 43.217.52.73)

Only additive changes were made — no firewall policy, route, VIP, or tunnel config
was written (provisioning was run `--dry-run` only).

Performed 2026-12-08 from the Hermes host (egress IP `54.180.138.29`).

### Added on hub1 (43.217.1.184), hub2 (43.217.51.253), remote (43.217.52.73)

1. **Dedicated admin account `api-admin`** (`config system admin`):
   - `accprofile super_admin`, `vdom root`
   - `trusthost1 54.180.138.29 255.255.255.255`
   - `ssh-public-key1` = public key of `isina-key-my.pem`
   - password set (policy-conforming; stored separately, not in this file)

2. **REST API user `hermes-api`** (`config system api-user`):
   - `accprofile super_admin`, accidental-omitted vdom (defaults to all)
   - `trusthost 54.180.138.29/32`
   - API key minted with `execute api-user generate-key hermes-api`
     (stored in `devices.json`, which is git/docker-ignored)

### Reverted / unchanged

- `pre-login-banner` was briefly disabled on hub1 to finish a session-auth test;
  it has been **re-enabled** — all three devices are back to `enable`.

### To revoke API access later

```
# on each FGT (SSH):
config system api-user
  delete hermes-api      # current deployment: admin-api
end
config system admin
  delete api-admin
end
```
