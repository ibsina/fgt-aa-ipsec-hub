# Changes made to the FortiGates (for API access)

Recorded for the lab. Only additive changes were made — no firewall policy,
route, VIP, or tunnel config was written (provisioning was run `--dry-run` only).

Performed 2026-12-08 from the Hermes host (egress IP `54.180.138.29`).

## Added on hub1 (43.217.1.184), hub2 (43.217.51.253), remote (43.217.52.73)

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

## Reverted / unchanged

- `pre-login-banner` was briefly disabled on hub1 to finish a session-auth test;
  it has been **re-enabled** — all three devices are back to `enable`.

## To revoke API access later

```
# on each FGT (SSH):
config system api-user
  delete hermes-api
end
config system admin
  delete api-admin
end
```
