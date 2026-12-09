#!/usr/bin/env bash
# One-pass redeploy pipeline: wait for the running `terraform apply`, then run
# provision_fgt.py (IPsec+BGP+VIP push, new peer IPs) and re-create the App VMs
# (they lose the first-boot race for their web-server install).
set -uo pipefail
cd /home/ubuntu/projects/fgt-aa-ipsec-hub
PY=/home/ubuntu/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
APPLY_LOG=$(ls -t apply-redeploy-*.log 2>/dev/null | head -1)
ts=$(date -u +%Y%m%d-%H%M)

echo "[pipeline] waiting for apply ($APPLY_LOG) ..."
while pgrep -f "terraform apply -no-color tfplan-redeploy" >/dev/null 2>&1; do sleep 15; done

if ! grep -q "Apply complete!" "$APPLY_LOG"; then
  echo "[pipeline] APPLY FAILED/INCOMPLETE. Last 25 lines:"; tail -25 "$APPLY_LOG"; exit 1
fi
echo "[pipeline] APPLY OK: $(grep 'Apply complete!' "$APPLY_LOG" | tail -1)"

PLOG="provision-redeploy-${ts}.log"
echo "[pipeline] running provision_fgt.py -> $PLOG"
"$PY" provision_fgt.py > "$PLOG" 2>&1
echo "[pipeline] provision exit=$? ; tail:"; tail -8 "$PLOG"

ALOG="apply-appvm-redeploy-${ts}.log"
echo "[pipeline] replacing App VMs -> $ALOG"
terraform apply -auto-approve -no-color \
  -replace=aws_instance.app1ubuntu -replace=aws_instance.app2ubuntu > "$ALOG" 2>&1
echo "[pipeline] app-vm replace exit=$? ; tail:"; tail -8 "$ALOG"

echo "[pipeline] REDEPLOY PIPELINE DONE ($ts)"
