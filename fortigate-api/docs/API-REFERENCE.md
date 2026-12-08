# FortiOS 8.0 Configuration API — Curated Reference

Generated from the FortiOS 8.0.3 CMDB Swagger specs (firewall / vpn / certificate / router).
Base URL: `https://<fgt>:<port>/api/v2/cmdb`. Auth: `Authorization: Bearer ***
(required on 8.0.2 — the `?access_token=<token>` query form returns 401);
optional `&vdom=<name>` (default `root`).

| Method | Meaning |
|---|---|
| GET (collection) | list all objects |
| GET (item) | read one object by key |
| POST (collection) | create object(s) |
| PUT (item) | update one object |
| DELETE (item) | delete one object |


## Spec: `FortiOS 8.0 FortiOS 8.0.3 Configuration API firewall.json`

### `/firewall.ipmacbinding/setting`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (3): `bindthroughfw`, `bindtofw`, `undefinedhost`

### `/firewall.ipmacbinding/table`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `seq-num`, `ip`, `mac`, `name`, `status`

### `/firewall.schedule/group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (6): `name`, `member`, `uuid`, `fabric-object`, `fabric-force-sync`, `color`

### `/firewall.schedule/onetime`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (10): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `start`, `start-utc`, `end`, `end-utc`, `color`, `expiration-days`

### `/firewall.schedule/recurring`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (8): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `start`, `end`, `day`, `color`

### `/firewall.service/category`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `comment`

### `/firewall.service/custom`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (29): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `proxy`, `category`, `protocol`, `helper`, `iprange`, `fqdn`, `protocol-number`, `icmptype`, `icmpcode`, `tcp-portrange`, `udp-portrange`, `udplite-portrange`, `sctp-portrange`, `tcp-halfclose-timer`, `tcp-halfopen-timer`, `tcp-timewait-timer`, `tcp-rst-timer`, `udp-idle-timer`, `session-ttl`, `check-reset-range`, `comment`, `color`, `app-service-type`, `app-category`, `application`

### `/firewall.service/group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (8): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `proxy`, `member`, `comment`, `color`

### `/firewall.shaper/per-ip-shaper`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (13): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `max-bandwidth`, `bandwidth-unit`, `max-concurrent-session`, `max-concurrent-tcp-session`, `max-concurrent-udp-session`, `diffserv-forward`, `diffserv-reverse`, `diffservcode-forward`, `diffservcode-rev`

### `/firewall.shaper/traffic-shaper`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (22): `name`, `guaranteed-bandwidth`, `maximum-bandwidth`, `bandwidth-unit`, `priority`, `per-policy`, `uuid`, `fabric-object`, `fabric-force-sync`, `diffserv`, `diffservcode`, `dscp-marking-method`, `exceed-bandwidth`, `exceed-dscp`, `maximum-dscp`, `cos-marking`, `cos-marking-method`, `cos`, `exceed-cos`, `maximum-cos`, `overhead`, `exceed-class-id`

### `/firewall.ssh/host-key`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `name`, `status`, `type`, `nid`, `usage`, `ip`, `port`, `hostname`, `public-key`

### `/firewall.ssh/local-ca`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `password`, `private-key`, `public-key`, `source`

### `/firewall.ssh/local-key`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `password`, `private-key`, `public-key`, `source`

### `/firewall.ssh/setting`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (9): `caname`, `untrusted-caname`, `hostkey-rsa2048`, `hostkey-dsa1024`, `hostkey-ecdsa256`, `hostkey-ecdsa384`, `hostkey-ecdsa521`, `hostkey-ed25519`, `host-trusted-checking`

### `/firewall.ssl/setting`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (13): `proxy-connect-timeout`, `ssl-dh-bits`, `ssl-send-empty-frags`, `no-matching-cipher-action`, `cert-manager-cache-timeout`, `resigned-short-lived-certificate`, `cert-cache-capacity`, `cert-cache-timeout`, `session-cache-capacity`, `session-cache-timeout`, `kxp-queue-threshold`, `ssl-queue-threshold`, `abbreviate-handshake`

### `/firewall.wildcard-fqdn/custom`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `uuid`, `wildcard-fqdn`, `color`, `comment`

### `/firewall.wildcard-fqdn/group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `uuid`, `member`, `color`, `comment`

### `/firewall/DoS-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (10): `policyid`, `status`, `name`, `comments`, `interface`, `custom-tags`, `srcaddr`, `dstaddr`, `service`, `anomaly`

### `/firewall/DoS-policy6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (10): `policyid`, `status`, `name`, `comments`, `interface`, `custom-tags`, `srcaddr`, `dstaddr`, `service`, `anomaly`

### `/firewall/access-proxy-ssh-client-cert`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `name`, `source-address`, `permit-x11-forwarding`, `permit-agent-forwarding`, `permit-port-forwarding`, `permit-pty`, `permit-user-rc`, `cert-extension`, `auth-ca`

### `/firewall/access-proxy-virtual-host`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (8): `name`, `ssl-certificate`, `host`, `host-type`, `replacemsg-group`, `empty-cert-action`, `user-agent-detect`, `client-cert`

### `/firewall/address`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (54): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `fabric-object-source`, `subnet`, `type`, `route-tag`, `sub-type`, `clearpass-spt`, `macaddr`, `addr-8021x`, `start-ip`, `end-ip`, `fqdn`, `country`, `wildcard-fqdn`, `cache-ttl`, `wildcard`, `sdn`, `fsso-group`, `sso-attribute-value`, `interface`, `tenant`, `organization`, `epg-name`, `subnet-name`, `sdn-tag`, `policy-group`, `obj-tag`, `obj-type`, `tag-detection-level`, `tag-type`, `hw-vendor`, `hw-version`, `os`, `sw-version`, `agent-id`, `comment`, `associated-interface` ...

### `/firewall/address6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (40): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `type`, `sub-type`, `route-tag`, `macaddr`, `addr-8021x`, `sdn`, `ip6`, `wildcard`, `start-ip`, `end-ip`, `fqdn`, `country`, `cache-ttl`, `display-with`, `custom-tags`, `managed-subnetwork-size`, `ipam-allocate-unique`, `passive-fqdn-learning`, `color`, `obj-id`, `tagging`, `comment`, `template`, `subnet-segment`, `host-type`, `host`, `tenant`, `epg-name`, `sdn-tag`, `filter`, `list`, `sdn-addr-type`, `obj-tag`, `tag-detection-level`, `tag-type`, `obsolete`

### `/firewall/address6-template`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `ip6`, `subnet-segment-count`, `subnet-segment`

### `/firewall/addrgrp`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (15): `name`, `type`, `category`, `allow-routing`, `member`, `comment`, `uuid`, `fabric-object`, `fabric-force-sync`, `exclude`, `exclude-member`, `color`, `tagging`, `display-with`, `custom-tags`

### `/firewall/addrgrp6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (14): `name`, `type`, `category`, `uuid`, `fabric-object`, `fabric-force-sync`, `color`, `comment`, `member`, `exclude`, `exclude-member`, `tagging`, `display-with`, `custom-tags`

### `/firewall/auth-portal`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (4): `groups`, `portal-addr`, `portal-addr6`, `identity-based-route`

### `/firewall/central-snat-map`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (23): `policyid`, `uuid`, `status`, `type`, `srcintf`, `dstintf`, `custom-tags`, `orig-addr`, `orig-addr6`, `dst-addr`, `dst-addr6`, `protocol`, `orig-port`, `nat`, `nat46`, `nat64`, `nat-ippool`, `nat-ippool6`, `port-preserve`, `port-random`, `nat-port`, `dst-port`, `comments`

### `/firewall/city`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/country`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `id`, `name`, `region`

### `/firewall/custom-tag`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `abbreviation`, `comment`, `color`, `uuid`, `fabric-object`, `fabric-force-sync`

### `/firewall/decrypted-traffic-mirror`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `dstmac`, `traffic-type`, `traffic-source`, `interface`

### `/firewall/dnstranslation`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `id`, `src`, `dst`, `netmask`

### `/firewall/global`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (1): `banned-ip-persistency`

### `/firewall/identity-based-route`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/firewall/interface-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (24): `policyid`, `uuid`, `status`, `comments`, `logtraffic`, `interface`, `srcaddr`, `dstaddr`, `service`, `application-list-status`, `application-list`, `ips-sensor-status`, `ips-sensor`, `dsri`, `av-profile-status`, `av-profile`, `webfilter-profile-status`, `webfilter-profile`, `casb-profile-status`, `casb-profile`, `emailfilter-profile-status`, `emailfilter-profile`, `dlp-profile-status`, `dlp-profile`

### `/firewall/interface-policy6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (24): `policyid`, `uuid`, `status`, `comments`, `logtraffic`, `interface`, `srcaddr6`, `dstaddr6`, `service6`, `application-list-status`, `application-list`, `ips-sensor-status`, `ips-sensor`, `dsri`, `av-profile-status`, `av-profile`, `webfilter-profile-status`, `webfilter-profile`, `casb-profile-status`, `casb-profile`, `emailfilter-profile-status`, `emailfilter-profile`, `dlp-profile-status`, `dlp-profile`

### `/firewall/internet-service`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (12): `id`, `name`, `icon-id`, `direction`, `database`, `ip-range-number`, `extra-ip-range-number`, `ip-number`, `ip6-range-number`, `extra-ip6-range-number`, `singularity`, `obsolete`

### `/firewall/internet-service-addition`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `id`, `comment`, `entry`

### `/firewall/internet-service-append`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (3): `addr-mode`, `match-port`, `append-port`

### `/firewall/internet-service-botnet`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-custom`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `reputation`, `comment`, `entry`

### `/firewall/internet-service-custom-group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (6): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `comment`, `member`

### `/firewall/internet-service-definition`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `entry`

### `/firewall/internet-service-extension`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `id`, `comment`, `entry`, `disable-entry`

### `/firewall/internet-service-fortiguard`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comment`, `entry`

### `/firewall/internet-service-group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `comment`, `direction`, `member`

### `/firewall/internet-service-ipbl-reason`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-ipbl-vendor`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-name`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `type`, `internet-service-id`, `country-id`, `region-id`, `city-id`

### `/firewall/internet-service-owner`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-reputation`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `id`, `uuid`, `fabric-object`, `fabric-force-sync`, `description`

### `/firewall/internet-service-sld`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

### `/firewall/internet-service-subapp`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `sub-app`

### `/firewall/ip-translation`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `transid`, `type`, `startip`, `endip`, `map-startip`

### `/firewall/ippool`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (30): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `type`, `startip`, `endip`, `startport`, `endport`, `source-startip`, `source-endip`, `block-size`, `port-per-user`, `num-blocks-per-user`, `pba-timeout`, `pba-interim-log`, `permit-any-host`, `arp-reply`, `arp-intf`, `associated-interface`, `comments`, `nat64`, `add-nat64-route`, `source-prefix6`, `client-prefix-length`, `tcp-session-quota`, `udp-session-quota`, `icmp-session-quota`, `privileged-port-use-pba`, `subnet-broadcast-in-ippool`

### `/firewall/ippool6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (12): `name`, `type`, `uuid`, `fabric-object`, `fabric-force-sync`, `startip`, `endip`, `internal-prefix`, `external-prefix`, `comments`, `nat46`, `add-nat46-route`

### `/firewall/ldb-monitor`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (14): `name`, `type`, `interval`, `timeout`, `retry`, `port`, `src-ip`, `http-get`, `http-match`, `http-max-redirects`, `dns-protocol`, `dns-request-domain`, `dns-match-ip`, `vrf-select`

### `/firewall/local-in-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (24): `policyid`, `uuid`, `ha-mgmt-intf-only`, `intf`, `custom-tags`, `srcaddr`, `srcaddr-negate`, `dstaddr`, `internet-service-src`, `internet-service-src-name`, `internet-service-src-group`, `internet-service-src-custom`, `internet-service-src-custom-group`, `internet-service-src-fortiguard`, `dstaddr-negate`, `action`, `service`, `service-negate`, `internet-service-src-negate`, `schedule`, `status`, `virtual-patch`, `logtraffic`, `comments`

### `/firewall/local-in-policy6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (23): `policyid`, `uuid`, `intf`, `custom-tags`, `srcaddr`, `srcaddr-negate`, `dstaddr`, `internet-service6-src`, `internet-service6-src-name`, `internet-service6-src-group`, `internet-service6-src-custom`, `internet-service6-src-custom-group`, `internet-service6-src-fortiguard`, `dstaddr-negate`, `action`, `service`, `service-negate`, `internet-service6-src-negate`, `schedule`, `status`, `virtual-patch`, `logtraffic`, `comments`

### `/firewall/multicast-address`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (11): `name`, `type`, `subnet`, `start-ip`, `end-ip`, `comment`, `associated-interface`, `color`, `tagging`, `display-with`, `custom-tags`

### `/firewall/multicast-address6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `ip6`, `comment`, `color`, `tagging`, `display-with`, `custom-tags`

### `/firewall/multicast-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (22): `id`, `uuid`, `name`, `comments`, `status`, `srcintf`, `dstintf`, `custom-tags`, `srcaddr`, `dstaddr`, `snat`, `snat-ip`, `dnat`, `action`, `protocol`, `start-port`, `end-port`, `utm-status`, `ips-sensor`, `logtraffic`, `auto-asic-offload`, `traffic-shaper`

### `/firewall/multicast-policy6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (18): `id`, `uuid`, `status`, `name`, `srcintf`, `dstintf`, `custom-tags`, `srcaddr`, `dstaddr`, `action`, `protocol`, `start-port`, `end-port`, `utm-status`, `ips-sensor`, `logtraffic`, `auto-asic-offload`, `comments`

### `/firewall/network-service-dynamic`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `sdn`, `comment`, `filter`

### `/firewall/on-demand-sniffer`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (8): `name`, `interface`, `max-packet-count`, `hosts`, `ports`, `protocols`, `non-ip-packet`, `advanced-filter`

### `/firewall/policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (194): `policyid`, `status`, `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `srcintf`, `dstintf`, `action`, `nat64`, `nat46`, `pcp-outbound`, `pcp-inbound`, `pcp-poolname`, `ztna-status`, `ztna-device-ownership`, `custom-tags`, `srcaddr`, `dstaddr`, `srcaddr6`, `dstaddr6`, `ztna-ems-tag`, `ztna-ems-tag-secondary`, `ztna-ems-tag6`, `ztna-tags-match-logic`, `ztna-geo-tag`, `ztna-destination`, `internet-service`, `internet-service-name`, `internet-service-group`, `internet-service-custom`, `network-service-dynamic`, `internet-service-custom-group`, `internet-service-src`, `internet-service-src-name`, `internet-service-src-group`, `internet-service-src-custom`, `network-service-src-dynamic`, `internet-service-src-custom-group`, `reputation-minimum` ...

### `/firewall/profile-group`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (25): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `profile-protocol-options`, `ssl-ssh-profile`, `av-profile`, `webfilter-profile`, `dnsfilter-profile`, `emailfilter-profile`, `dlp-profile`, `file-filter-profile`, `ips-sensor`, `application-list`, `voip-profile`, `ips-voip-filter`, `sctp-filter-profile`, `diameter-filter-profile`, `virtual-patch-profile`, `icap-profile`, `videofilter-profile`, `waf-profile`, `ssh-filter-profile`, `casb-profile`, `telemetry-profile`

### `/firewall/profile-protocol-options`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (21): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `comment`, `replacemsg-group`, `oversize-log`, `switching-protocols-log`, `http`, `ftp`, `imap`, `mapi`, `pop3`, `smtp`, `nntp`, `ssh`, `dns`, `cifs`, `websocket`, `mail-signature`, `rpc-over-http`

### `/firewall/proxy-address`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (23): `name`, `uuid`, `type`, `host`, `host-regex`, `path`, `query`, `referrer`, `category`, `method`, `ua`, `ua-min-ver`, `ua-max-ver`, `header-name`, `header`, `case-sensitivity`, `header-group`, `color`, `tagging`, `comment`, `application`, `display-with`, `custom-tags`

### `/firewall/proxy-address6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (23): `name`, `uuid`, `type`, `host`, `host-regex`, `path`, `query`, `referrer`, `category`, `method`, `ua`, `ua-min-ver`, `ua-max-ver`, `header-name`, `header`, `case-sensitivity`, `header-group`, `color`, `tagging`, `comment`, `application`, `display-with`, `custom-tags`

### `/firewall/proxy-addrgrp`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `name`, `type`, `uuid`, `member`, `color`, `tagging`, `comment`, `display-with`, `custom-tags`

### `/firewall/proxy-addrgrp6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `name`, `type`, `uuid`, `member`, `color`, `tagging`, `comment`, `display-with`, `custom-tags`

### `/firewall/proxy-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (86): `uuid`, `policyid`, `name`, `proxy`, `access-proxy`, `access-proxy6`, `ztna-proxy`, `ztna-destination`, `srcintf`, `dstintf`, `custom-tags`, `srcaddr`, `poolname`, `poolname6`, `dstaddr`, `ztna-ems-tag`, `ztna-tags-match-logic`, `device-ownership`, `url-risk`, `internet-service`, `internet-service-negate`, `internet-service-name`, `internet-service-group`, `internet-service-custom`, `internet-service-custom-group`, `internet-service-fortiguard`, `internet-service6`, `internet-service6-negate`, `internet-service6-name`, `internet-service6-group`, `internet-service6-custom`, `internet-service6-custom-group`, `internet-service6-fortiguard`, `service`, `srcaddr-negate`, `dstaddr-negate`, `ztna-ems-tag-negate`, `service-negate`, `action`, `status` ...

### `/firewall/region`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `id`, `name`, `city`

### `/firewall/security-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (83): `uuid`, `policyid`, `name`, `comments`, `srcintf`, `dstintf`, `custom-tags`, `srcaddr`, `srcaddr-negate`, `dstaddr`, `dstaddr-negate`, `srcaddr6`, `srcaddr6-negate`, `dstaddr6`, `dstaddr6-negate`, `internet-service`, `internet-service-name`, `internet-service-negate`, `internet-service-group`, `internet-service-custom`, `internet-service-custom-group`, `internet-service-fortiguard`, `internet-service-src`, `internet-service-src-name`, `internet-service-src-negate`, `internet-service-src-group`, `internet-service-src-custom`, `internet-service-src-custom-group`, `internet-service-src-fortiguard`, `internet-service6`, `internet-service6-name`, `internet-service6-negate`, `internet-service6-group`, `internet-service6-custom`, `internet-service6-custom-group`, `internet-service6-fortiguard`, `internet-service6-src`, `internet-service6-src-name`, `internet-service6-src-negate`, `internet-service6-src-group` ...

### `/firewall/shaping-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (46): `id`, `uuid`, `name`, `comment`, `status`, `ip-version`, `traffic-type`, `srcaddr`, `dstaddr`, `srcaddr6`, `dstaddr6`, `internet-service`, `internet-service-name`, `internet-service-group`, `internet-service-custom`, `internet-service-custom-group`, `internet-service-fortiguard`, `internet-service-src`, `internet-service-src-name`, `internet-service-src-group`, `internet-service-src-custom`, `internet-service-src-custom-group`, `internet-service-src-fortiguard`, `service`, `schedule`, `users`, `groups`, `application`, `app-category`, `app-group`, `url-category`, `srcintf`, `dstintf`, `tos-mask`, `tos`, `tos-negate`, `traffic-shaper`, `traffic-shaper-reverse`, `per-ip-shaper`, `class-id` ...

### `/firewall/shaping-profile`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (6): `profile-name`, `comment`, `type`, `npu-offloading`, `default-class-id`, `shaping-entries`

### `/firewall/sniffer`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (30): `id`, `uuid`, `status`, `logtraffic`, `ipv6`, `non-ip`, `interface`, `host`, `port`, `protocol`, `vlan`, `application-list-status`, `application-list`, `ips-sensor-status`, `ips-sensor`, `dsri`, `av-profile-status`, `av-profile`, `webfilter-profile-status`, `webfilter-profile`, `emailfilter-profile-status`, `emailfilter-profile`, `dlp-profile-status`, `dlp-profile`, `ip-threatfeed-status`, `ip-threatfeed`, `file-filter-profile-status`, `file-filter-profile`, `ips-dos-status`, `anomaly`

### `/firewall/ssl-server`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (14): `name`, `ip`, `port`, `ssl-mode`, `add-header-x-forwarded-proto`, `mapped-port`, `ssl-cert`, `ssl-dh-bits`, `ssl-algorithm`, `ssl-client-renegotiation`, `ssl-min-version`, `ssl-max-version`, `ssl-send-empty-frags`, `url-rewrite`

### `/firewall/ssl-ssh-profile`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (32): `name`, `uuid`, `fabric-object`, `fabric-force-sync`, `comment`, `ssl`, `https`, `ftps`, `imaps`, `pop3s`, `smtps`, `ssh`, `dot`, `allowlist`, `block-blocklisted-certificates`, `ssl-exempt`, `ech-outer-sni`, `server-cert-mode`, `use-ssl-server`, `caname`, `untrusted-caname`, `server-cert`, `ssl-server`, `ssl-exemption-ip-rating`, `ssl-exemption-log`, `ssl-anomaly-log`, `ssl-negotiation-log`, `ssl-server-cert-log`, `ssl-handshake-log`, `rpc-over-https`, `mapi-over-https`, `supported-alpn`

### `/firewall/traffic-class`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `class-id`, `class-name`, `uuid`, `fabric-object`, `fabric-force-sync`

### `/firewall/ttl-policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (8): `id`, `status`, `action`, `srcintf`, `srcaddr`, `service`, `schedule`, `ttl`

### `/firewall/vendor-mac`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `id`, `name`, `mac-number`, `obsolete`

### `/firewall/vendor-mac-summary`
Methods: GET,PUT
Summary: Update this specific resource.

### `/firewall/vip`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (104): `name`, `id`, `uuid`, `comment`, `type`, `server-type`, `dns-mapping-ttl`, `ldb-method`, `src-filter`, `src-vip-filter`, `service`, `extip`, `extaddr`, `h2-support`, `h3-support`, `quic`, `nat44`, `nat46`, `add-nat46-route`, `mappedip`, `mapped-addr`, `extintf`, `arp-reply`, `http-redirect`, `persistence`, `nat-source-vip`, `portforward`, `status`, `protocol`, `extport`, `mappedport`, `gratuitous-arp-interval`, `srcintf-filter`, `portmapping-type`, `auth-portal`, `auth-virtual-host`, `empty-cert-action`, `user-agent-detect`, `client-cert`, `realservers` ...

### `/firewall/vip6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (87): `name`, `id`, `uuid`, `comment`, `type`, `src-filter`, `src-vip-filter`, `extip`, `mappedip`, `nat-source-vip`, `ndp-reply`, `portforward`, `protocol`, `extport`, `mappedport`, `color`, `ldb-method`, `server-type`, `http-redirect`, `persistence`, `h2-support`, `h3-support`, `quic`, `nat66`, `nat64`, `add-nat64-route`, `auth-virtual-host`, `empty-cert-action`, `user-agent-detect`, `client-cert`, `realservers`, `http-cookie-domain-from-host`, `http-cookie-domain`, `http-cookie-path`, `http-cookie-generation`, `http-cookie-age`, `http-cookie-share`, `https-cookie-secure`, `http-multiplex`, `http-ip-header` ...

### `/firewall/vipgrp`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (6): `name`, `uuid`, `interface`, `color`, `comments`, `member`

### `/firewall/vipgrp6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (5): `name`, `uuid`, `color`, `comments`, `member`


## Spec: `FortiOS 8.0 FortiOS 8.0.3 Configuration API vpn.json`

### `/vpn.certificate/ca`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (14): `name`, `ca`, `range`, `source`, `ssl-inspection-trusted`, `scep-url`, `est-url`, `auto-update-days`, `auto-update-days-warning`, `source-ip`, `ca-identifier`, `obsolete`, `fabric-ca`, `details`

### `/vpn.certificate/crl`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (13): `name`, `crl`, `range`, `source`, `update-vdom`, `ldap-server`, `ldap-username`, `ldap-password`, `http-url`, `scep-url`, `scep-cert`, `update-interval`, `source-ip`

### `/vpn.certificate/hsm-local`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (16): `name`, `comments`, `vendor`, `api-version`, `certificate`, `range`, `source`, `gch-url`, `gch-project`, `gch-location`, `gch-keyring`, `gch-cryptokey`, `gch-cryptokey-version`, `gch-cloud-service-name`, `gch-cryptokey-algorithm`, `details`

### `/vpn.certificate/local`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (41): `name`, `password`, `comments`, `private-key`, `certificate`, `csr`, `state`, `scep-url`, `range`, `source`, `auto-regenerate-days`, `auto-regenerate-days-warning`, `scep-password`, `ca-identifier`, `name-encoding`, `source-ip`, `ike-localid`, `ike-localid-type`, `enroll-protocol`, `private-key-retain`, `cmp-server`, `cmp-path`, `cmp-server-cert`, `cmp-regeneration-method`, `acme-ca-url`, `acme-domain`, `acme-email`, `acme-eab-key-id`, `acme-eab-key-hmac`, `acme-rsa-key-size`, `acme-renew-window`, `est-server`, `est-ca-id`, `est-http-username`, `est-http-password`, `est-client-cert`, `est-server-cert`, `est-srp-username`, `est-srp-password`, `est-regeneration-method` ...

### `/vpn.certificate/ocsp-server`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `url`, `cert`, `secondary-url`, `secondary-cert`, `unavail-action`, `source-ip`

### `/vpn.certificate/remote`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `name`, `remote`, `range`, `source`

### `/vpn.certificate/setting`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (37): `ocsp-status`, `ocsp-option`, `proxy`, `proxy-port`, `proxy-username`, `proxy-password`, `source-ip`, `ocsp-default-server`, `interface-select-method`, `interface`, `vrf-select`, `check-ca-cert`, `check-ca-chain`, `subject-match`, `subject-set`, `cn-match`, `cn-allow-multi`, `crl-verification`, `strict-ocsp-check`, `ssl-min-proto-version`, `cmp-save-extra-certs`, `cmp-key-usage-checking`, `cert-expire-warning`, `csr-include-device-sn`, `certname-rsa1024`, `certname-rsa2048`, `certname-rsa4096`, `certname-dsa1024`, `certname-dsa2048`, `certname-ecdsa256`, `certname-ecdsa384`, `certname-ecdsa521`, `certname-ed25519`, `certname-ed448`, `certname-mldsa44`, `certname-mldsa65`, `certname-mldsa87`

### `/vpn.ipsec/concentrator`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `id`, `name`, `src-check`, `member`

### `/vpn.ipsec/fec`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `name`, `mappings`

### `/vpn.ipsec/manualkey`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (11): `name`, `interface`, `remote-gw`, `local-gw`, `authentication`, `encryption`, `authkey`, `enckey`, `localspi`, `remotespi`, `npu-offload`

### `/vpn.ipsec/manualkey-interface`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (15): `name`, `interface`, `ip-version`, `addr-type`, `remote-gw`, `remote-gw6`, `local-gw`, `local-gw6`, `auth-alg`, `enc-alg`, `auth-key`, `enc-key`, `local-spi`, `remote-spi`, `npu-offload`

### `/vpn.ipsec/phase1`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (163): `name`, `type`, `interface`, `ike-version`, `remote-gw`, `local-gw`, `remotegw-ddns`, `keylife`, `certificate`, `authmethod`, `authmethod-remote`, `mode`, `peertype`, `peerid`, `usrgrp`, `peer`, `peergrp`, `mode-cfg`, `mode-cfg-allow-client-selector`, `assign-ip`, `assign-ip-from`, `ipv4-start-ip`, `ipv4-end-ip`, `ipv4-netmask`, `dhcp-ra-giaddr`, `dhcp6-ra-linkaddr`, `dns-mode`, `ipv4-dns-server1`, `ipv4-dns-server2`, `ipv4-dns-server3`, `internal-domain-list`, `dns-suffix-search`, `ipv4-wins-server1`, `ipv4-wins-server2`, `ipv4-exclude-range`, `ipv4-split-include`, `split-include-service`, `ipv4-name`, `ipv6-start-ip`, `ipv6-end-ip` ...

### `/vpn.ipsec/phase1-interface`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (200): `name`, `type`, `interface`, `ip-version`, `ike-version`, `local-gw`, `local-gw6`, `remote-gw`, `remote-gw6`, `remotegw-ddns`, `keylife`, `certificate`, `authmethod`, `authmethod-remote`, `mode`, `peertype`, `peerid`, `default-gw`, `default-gw-priority`, `usrgrp`, `peer`, `peergrp`, `monitor`, `monitor-min`, `monitor-hold-down-type`, `monitor-hold-down-delay`, `monitor-hold-down-weekday`, `monitor-hold-down-time`, `net-device`, `passive-mode`, `exchange-interface-ip`, `exchange-ip-addr4`, `exchange-ip-addr6`, `aggregate-member`, `aggregate-weight`, `packet-redistribution`, `peer-egress-shaping`, `peer-egress-shaping-value`, `multipath`, `mode-cfg` ...

### `/vpn.ipsec/phase2`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (52): `name`, `phase1name`, `dhcp-ipsec`, `use-natip`, `selector-match`, `proposal`, `pfs`, `dhgrp`, `addke1`, `addke2`, `addke3`, `addke4`, `addke5`, `addke6`, `addke7`, `replay`, `keepalive`, `auto-negotiate`, `add-route`, `inbound-dscp-copy`, `keylifeseconds`, `keylifekbs`, `keylife-type`, `single-source`, `route-overlap`, `encapsulation`, `l2tp`, `comments`, `initiator-ts-narrow`, `diffserv`, `diffservcode`, `protocol`, `src-name`, `src-name6`, `src-addr-type`, `src-start-ip`, `src-start-ip6`, `src-end-ip`, `src-end-ip6`, `src-subnet` ...

### `/vpn.ipsec/phase2-interface`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (52): `name`, `phase1name`, `dhcp-ipsec`, `proposal`, `pfs`, `dhgrp`, `addke1`, `addke2`, `addke3`, `addke4`, `addke5`, `addke6`, `addke7`, `replay`, `keepalive`, `auto-negotiate`, `add-route`, `inbound-dscp-copy`, `auto-discovery-sender`, `auto-discovery-forwarder`, `keylifeseconds`, `keylifekbs`, `keylife-type`, `single-source`, `route-overlap`, `encapsulation`, `l2tp`, `comments`, `initiator-ts-narrow`, `diffserv`, `diffservcode`, `protocol`, `src-name`, `src-name6`, `src-addr-type`, `src-start-ip`, `src-start-ip6`, `src-end-ip`, `src-end-ip6`, `src-subnet` ...

### `/vpn.ssl.web/portal`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (31): `name`, `dns-suffix`, `web-mode`, `landing-page-mode`, `display-bookmark`, `user-bookmark`, `allow-user-access`, `default-protocol`, `user-group-bookmark`, `bookmark-group`, `display-connection-tools`, `display-history`, `focus-bookmark`, `display-status`, `rewrite-ip-uri-ui`, `heading`, `redir-url`, `theme`, `custom-lang`, `smb-ntlmv1-auth`, `smbv1`, `smb-min-version`, `smb-max-version`, `use-sdwan`, `prefer-ipv6-dns`, `clipboard`, `default-window-width`, `default-window-height`, `limit-user-logins`, `hide-sso-credential`, `landing-page`

### `/vpn.ssl.web/realm`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (9): `url-path`, `max-concurrent-user`, `login-page`, `virtual-host`, `virtual-host-only`, `virtual-host-server-cert`, `radius-server`, `nas-ip`, `radius-port`

### `/vpn.ssl.web/user-bookmark`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (4): `name`, `custom-lang`, `bookmarks`, `list`

### `/vpn.ssl.web/user-group-bookmark`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `name`, `bookmarks`

### `/vpn.ssl/settings`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (54): `status`, `reqclientcert`, `user-peer`, `ssl-max-proto-ver`, `ssl-min-proto-ver`, `banned-cipher`, `ciphersuite`, `ssl-insert-empty-fragment`, `https-redirect`, `x-content-type-options`, `ssl-client-renegotiation`, `force-two-factor-auth`, `unsafe-legacy-renegotiation`, `servercert`, `algorithm`, `tls-groups`, `idle-timeout`, `auth-timeout`, `login-attempt-limit`, `login-block-time`, `login-timeout`, `dtls-hello-timeout`, `dtls-heartbeat-idle-timeout`, `dtls-heartbeat-interval`, `dtls-heartbeat-fail-count`, `dns-suffix`, `url-obscuration`, `http-compression`, `http-only-cookie`, `deflate-compression-level`, `deflate-min-data-size`, `port`, `port-precedence`, `header-x-forwarded-for`, `source-interface`, `source-address`, `source-address-negate`, `source-address6`, `source-address6-negate`, `default-portal` ...

### `/vpn/kmip-server`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (10): `name`, `server-list`, `username`, `password`, `ssl-min-proto-version`, `server-identity-check`, `interface-select-method`, `interface`, `vrf-select`, `source-ip`

### `/vpn/l2tp`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (9): `status`, `eip`, `sip`, `usrgrp`, `enforce-ipsec`, `lcp-echo-interval`, `lcp-max-echo-fails`, `hello-interval`, `compress`

### `/vpn/pptp`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (6): `status`, `ip-mode`, `eip`, `sip`, `local-ip`, `usrgrp`

### `/vpn/qkd`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (7): `name`, `server`, `port`, `id`, `peer`, `certificate`, `comment`


## Spec: `FortiOS 8.0 FortiOS 8.0.3 Configuration API certificate.json`

### `/certificate/ca`
Methods: GET

### `/certificate/crl`
Methods: GET

### `/certificate/hsm-local`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (16): `name`, `comments`, `vendor`, `api-version`, `certificate`, `range`, `source`, `gch-url`, `gch-project`, `gch-location`, `gch-keyring`, `gch-cryptokey`, `gch-cryptokey-version`, `gch-cloud-service-name`, `gch-cryptokey-algorithm`, `details`

### `/certificate/local`
Methods: GET

### `/certificate/remote`
Methods: GET


## Spec: `FortiOS 8.0 FortiOS 8.0.3 Configuration API router.json`

### `/router/access-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/router/access-list6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/router/aspath-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `name`, `rule`

### `/router/auth-path`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `device`, `gateway`

### `/router/bfd`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (2): `neighbor`, `multihop-template`

### `/router/bfd6`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (2): `neighbor`, `multihop-template`

### `/router/bgp`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (76): `as`, `display-options`, `router-id`, `keepalive-timer`, `holdtime-timer`, `always-compare-med`, `bestpath-as-path-ignore`, `bestpath-cmp-confed-aspath`, `bestpath-cmp-routerid`, `bestpath-med-confed`, `bestpath-med-missing-as-worst`, `client-to-client-reflection`, `dampening`, `dampening6`, `deterministic-med`, `ebgp-multipath`, `ibgp-multipath`, `enforce-first-as`, `fast-external-failover`, `log-neighbour-changes`, `network-import-check`, `ignore-optional-capability`, `additional-path`, `additional-path6`, `additional-path-vpnv4`, `additional-path-vpnv6`, `multipath-recursive-distance`, `recursive-next-hop`, `recursive-inherit-priority`, `tag-resolve-mode`, `cluster-id`, `confederation-identifier`, `confederation-peers`, `dampening-route-map`, `dampening-reachability-half-life`, `dampening-reuse`, `dampening-suppress`, `dampening-max-suppress-time`, `dampening-unreachability-half-life`, `dampening6-route-map` ...

### `/router/community-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `type`, `rule`

### `/router/extcommunity-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `type`, `rule`

### `/router/isis`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (41): `is-type`, `adv-passive-only`, `adv-passive-only6`, `auth-mode-l1`, `auth-mode-l2`, `auth-password-l1`, `auth-password-l2`, `auth-keychain-l1`, `auth-keychain-l2`, `auth-sendonly-l1`, `auth-sendonly-l2`, `ignore-lsp-errors`, `lsp-gen-interval-l1`, `lsp-gen-interval-l2`, `lsp-refresh-interval`, `max-lsp-lifetime`, `spf-interval-exp-l1`, `spf-interval-exp-l2`, `dynamic-hostname`, `adjacency-check`, `adjacency-check6`, `overload-bit`, `overload-bit-suppress`, `overload-bit-on-startup`, `default-originate`, `default-originate6`, `metric-style`, `redistribute-l1`, `redistribute-l1-list`, `redistribute-l2`, `redistribute-l2-list`, `redistribute6-l1`, `redistribute6-l1-list`, `redistribute6-l2`, `redistribute6-l2-list`, `isis-net`, `isis-interface`, `summary-address`, `summary-address6`, `redistribute` ...

### `/router/key-chain`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `name`, `key`

### `/router/largecommunity-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `type`, `rule`

### `/router/multicast`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (6): `route-threshold`, `route-limit`, `multicast-routing`, `pim-sm-global`, `pim-sm-global-vrf`, `interface`

### `/router/multicast-flow`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `flows`

### `/router/multicast6`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (5): `multicast-routing`, `multicast-pmtu`, `interface`, `pim-sm-global`, `pim-sm-global-vrf`

### `/router/multicast6-flow`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `flows`

### `/router/ospf`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (33): `abr-type`, `auto-cost-ref-bandwidth`, `distance-external`, `distance-inter-area`, `distance-intra-area`, `database-overflow`, `database-overflow-max-lsas`, `database-overflow-time-to-recover`, `default-information-originate`, `default-information-metric`, `default-information-metric-type`, `default-information-route-map`, `default-metric`, `distance`, `lsa-refresh-interval`, `rfc1583-compatible`, `router-id`, `spf-timers`, `bfd`, `log-neighbour-changes`, `distribute-list-in`, `distribute-route-map-in`, `restart-mode`, `restart-period`, `restart-on-topology-change`, `area`, `ospf-interface`, `network`, `neighbor`, `passive-interface`, `summary-address`, `distribute-list`, `redistribute`

### `/router/ospf6`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (19): `abr-type`, `auto-cost-ref-bandwidth`, `default-information-originate`, `log-neighbour-changes`, `default-information-metric`, `default-information-metric-type`, `default-information-route-map`, `default-metric`, `router-id`, `spf-timers`, `bfd`, `restart-mode`, `restart-period`, `restart-on-topology-change`, `area`, `ospf6-interface`, `redistribute`, `passive-interface`, `summary-address`

### `/router/policy`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (26): `seq-num`, `input-device`, `input-device-negate`, `src`, `srcaddr`, `src-negate`, `dst`, `dstaddr`, `dst-negate`, `action`, `protocol`, `start-port`, `end-port`, `start-source-port`, `end-source-port`, `gateway`, `output-device`, `tos`, `tos-mask`, `status`, `comments`, `internet-service-id`, `internet-service-custom`, `internet-service-fortiguard`, `users`, `groups`

### `/router/policy6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (26): `seq-num`, `input-device`, `input-device-negate`, `src`, `srcaddr`, `src-negate`, `dst`, `dstaddr`, `dst-negate`, `action`, `protocol`, `start-port`, `end-port`, `start-source-port`, `end-source-port`, `gateway`, `output-device`, `tos`, `tos-mask`, `status`, `comments`, `internet-service-id`, `internet-service-custom`, `internet-service-fortiguard`, `users`, `groups`

### `/router/prefix-list`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/router/prefix-list6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/router/rip`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (15): `default-information-originate`, `default-metric`, `max-out-metric`, `distance`, `distribute-list`, `neighbor`, `network`, `offset-list`, `passive-interface`, `redistribute`, `update-timer`, `timeout-timer`, `garbage-timer`, `version`, `interface`

### `/router/ripng`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (15): `default-information-originate`, `default-metric`, `max-out-metric`, `distance`, `distribute-list`, `neighbor`, `network`, `aggregate-address`, `offset-list`, `passive-interface`, `redistribute`, `update-timer`, `timeout-timer`, `garbage-timer`, `interface`

### `/router/route-map`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (3): `name`, `comments`, `rule`

### `/router/setting`
Methods: GET,PUT
Summary: Update this specific resource.
Body fields (3): `show-filter`, `hostname`, `kernel-route-distance`

### `/router/static`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (22): `seq-num`, `status`, `dst`, `src`, `gateway`, `preferred-source`, `distance`, `weight`, `priority`, `device`, `comment`, `blackhole`, `dynamic-gateway`, `sdwan-zone`, `dstaddr`, `internet-service`, `internet-service-custom`, `internet-service-fortiguard`, `link-monitor-exempt`, `tag`, `vrf`, `bfd`

### `/router/static6`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (18): `seq-num`, `status`, `dst`, `gateway`, `device`, `devindex`, `distance`, `weight`, `priority`, `comment`, `blackhole`, `dynamic-gateway`, `sdwan-zone`, `dstaddr`, `link-monitor-exempt`, `vrf`, `bfd`, `tag`

### `/router/vrf`
Methods: GET,POST
Summary: Create object(s) in this table.
Body fields (2): `id`, `name`

