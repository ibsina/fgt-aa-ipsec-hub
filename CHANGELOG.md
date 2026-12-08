# Changelog

Notable changes to this lab (FortiGate Active/Active IPsec hub + AWS Transit Gateway
Connect + remote-branch site-to-site IPsec, deployed via Terraform).

## 2026-12-08 - Malaysia (ap-southeast-5) deployment + security hardening

### Added
- **FGSP session sync** between the two standalone A/A hub FortiGates
  (`config system standalone-cluster` + `set session-pickup*`), so a session created on one
  hub is synchronised to the other. Includes the per-hub port3 crossover route required to
  make the peer link reachable (the hubs' port3 interfaces sit in different /28 subnets).
  Config sync is deliberately NOT enabled - the two hubs intentionally keep different configs.
- **Fast-failover tuning**: phase1 `set dpd on-demand` with `dpd-retrycount 2` /
  `dpd-retryinterval 2`; BGP `set keepalive-timer 1` / `set holdtime-timer 3` on all three
  FortiGates. This also drives the hub <-> AWS TGW BGP hold to 3s (TGW Connect defaults to
  10/30 but negotiates the lower proposed hold).
- **IPsec PQC (post-quantum)**: hybrid key exchange - `set addke1 ml-kem-1024` (FIPS 203,
  RFC 9370 ADDKE) and `set childless-ike enable` (RFC 6023) on phase1+phase2 of every
  branch<->hub tunnel, both ends. Verified `PQC-KEM (IKE): yes` / `PQC-KEM (all IPsec): yes`.
- **BGP TCP-AO** (RFC 5925) on the branch<->hub eBGP sessions: a `router key-chain "bgp-ao"`
  (cmac-aes128, key + accept/send lifetimes) referenced by `set auth-options`, with **no MD5
  fallback** (no `set password` anywhere).
- **IPsec X.509 (signature) authentication** on the branch<->hub tunnels instead of a PSK:
  a `user peer "fgt-peer"` bound to the built-in `Fortinet_CA`, and phase1 `set authmethod
  signature` + `set certificate "Fortinet_Factory"` + `set peer "fgt-peer"`. `gen-certs.sh`
  generates an optional custom CA + leaf certificates for an SCP/TFTP import variant.
- **App VPC web servers**: nginx on both App VPC Ubuntus serving a location page (private IP,
  VPC ID, subnet, region, AZ, instance id), installed at first boot via instance `user_data`
  (`app-web.sh`), exposed through hub HTTP VIP port-forwards (extport 8081 -> App VPC1,
  8082 -> App VPC2).
- Provisioning verify step now also emits `show vpn ipsec phase1-interface` and
  `diagnose vpn ike gateway list`.

### Changed
- **Region retargeted** from ap-northeast-2 (Seoul) to **ap-southeast-5 (Malaysia)**; EC2 key
  pair `isina-key-my` instead of `ibnu-seoul`; AZs ap-southeast-5a / ap-southeast-5c.
- **App VPC2 moved to az2** (ap-southeast-5c) to match the FGT2 hub: its subnet, Ubuntu VM,
  TGW VPC attachment and route-table association were all relocated. App VPC1 stays in az1.
  Terraform resources renamed accordingly (`cs2privatesubnetaz2`, `cs2privatecidraz2`,
  `cs2externalassociateaz2`).
- Remote branch FortiGate hostname `FGTVM-REMOTE-SINGTEL` -> `FGTVM-REMOTE-BRANCH`.

### Fixed
- FGSP peer link had no L3 path (hub port3 in different /28s) so session-sync counters stayed
  0 - added the port3 crossover static route on each hub.
- Hub HTTPS/SSH VIPs to the App Ubuntus: root-caused the return-path asymmetry and documented
  that the VIP forwards only through the hub AWS TGW selects for the return path.
- App-Ubuntu first-boot nginx install race (user_data runs before the TGW Connect peers exist)
  - documented; re-run with `terraform apply -replace=aws_instance.app1ubuntu
  -replace=aws_instance.app2ubuntu`.

### Operational notes
- `terraform apply` = 98 resources; the two TGW Connect peers are the long pole (~10 min).
- EIP quota in ap-southeast-5 is tight (stack uses 4; default quota 5).
- Teardown via `terraform destroy` verified clean: 0 EIPs, only the default VPC remains, TGW
  deleted, no orphan EBS volumes.
- Orphaned IAM roles from past applies (`fgthaiamrole*` / `fgtiamhaprofile*`) accumulate
  because the TF `random_string` suffix regenerates each apply; cost nothing.

## Earlier baseline - Seoul (ap-northeast-2)
- Initial A/A hub + TGW Connect + remote-branch IPsec lab (98 resources).
- `t3.small` hub sizing; `set asymroute enable` on the hubs (required for A/A flows);
  remote-branch Ubuntu reachable directly via its own EIP (SSH restricted to `ssh_allowed_cidrs`).
- Removed duplicate TGW default route-table association/propagation.
- Sibling `fortigate-api/` (FortiGate REST API + MCP server) lives in this repo.
