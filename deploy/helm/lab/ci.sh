#!/usr/bin/env bash
# The chart in a real cluster (ADR #543), for CI and for anyone with kind, kubectl, helm and docker:
# kind with three zones, Calico enforcing NetworkPolicy, CloudNativePG, the appliance built from
# this tree, installed with values-ci.yaml; then the checks a rendering cannot make — the leader
# serves, a policy refuses what it must and lets through what it must, and the standby leads once
# the leader's pod is deleted. The whole lab, with the Gateway, backups and every drill, is
# README.md. Generated secrets stay in a directory only this user reads and are never printed.
#
# usage: deploy/helm/lab/ci.sh   KIND_CLUSTER (noc-ci) names the cluster, deleted at the end unless
#        KEEP=1; IMAGE=<an image already built> skips the build; PYTHON_IMAGE is the base of the
#        plugin servers' stand-in; KIND_IMAGE picks the node image;
#        KIND_CONFIG replaces kind.yaml (a cgroup v1 host needs `failCgroupV1: false`, KEP-5573);
#        REUSE=1 installs into the cluster KIND_CLUSTER names, Calico and CloudNativePG already in
#        it, and keeps it.
set -euo pipefail

CALICO=v3.33.1   # the lab's versions (README.md)
CNPG=1.31.0
NAME=${KIND_CLUSTER:-noc-ci}
NS=noc
LAB=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$LAB/../../.." && pwd)
D=$(mktemp -d)
chmod 700 "$D"

group() { echo "::group::$*"; }
endgroup() { echo "::endgroup::"; }
fail() {
  echo "::error::$*"
  kubectl -n "$NS" get pods -o wide -L netcorenoc-role || true
  kubectl -n "$NS" logs -l app.kubernetes.io/component=appliance --tail=40 --prefix || true
  exit 1
}
cleanup() {
  rm -rf "$D"
  if [ "${KEEP:-0}" != 1 ] && [ "${REUSE:-0}" != 1 ]; then
    kind delete cluster --name "$NAME" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if [ "${REUSE:-0}" != 1 ]; then
group "cluster, Calico, CloudNativePG"
kind create cluster --config "${KIND_CONFIG:-$LAB/kind.yaml}" --name "$NAME" ${KIND_IMAGE:+--image "$KIND_IMAGE"} --wait 5m
kubectl apply --server-side \
  -f "https://raw.githubusercontent.com/projectcalico/calico/$CALICO/manifests/calico-policy-only.yaml"
kubectl patch clusterrole calico-cni-plugin --type=json -p '[{"op":"add","path":"/rules/-","value":{"apiGroups":["projectcalico.org","crd.projectcalico.org"],"resources":["clusterinformations"],"verbs":["get","list"]}}]'
kubectl -n kube-system rollout status daemonset/calico-node --timeout=5m
kubectl apply --server-side \
  -f "https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v$CNPG/cnpg-$CNPG.yaml"
kubectl -n cnpg-system rollout status deployment/cnpg-controller-manager --timeout=5m
endgroup
fi

group "the image, from this tree"
if [ -n "${IMAGE:-}" ]; then docker tag "$IMAGE" netcorenoc:ci; else docker build -q -t netcorenoc:ci "$ROOT"; fi
# A customer's server, for the policies alone: it listens, and serves an empty folder.
printf 'FROM %s\nWORKDIR /srv\nCMD ["python","-m","http.server","8080"]\n' \
  "${PYTHON_IMAGE:-python:3.14.11-slim-trixie}" | docker build -q -t plugin-server:ci -
kind load docker-image netcorenoc:ci plugin-server:ci --name "$NAME"
endgroup

group "namespace and secrets"
kubectl create namespace "$NS"
kubectl label namespace "$NS" pod-security.kubernetes.io/enforce=restricted
(umask 077
 head -c 32 /dev/urandom | base64 > "$D/secret.key"
 head -c 32 /dev/urandom | base64 > "$D/secrets.key"
 head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$D/app.pw")
kubectl -n "$NS" create secret generic netcorenoc-keys \
  --from-file=secret.key="$D/secret.key" --from-file=secrets.key="$D/secrets.key" >/dev/null
kubectl -n "$NS" create secret generic netcorenoc-db-app-role --type=kubernetes.io/basic-auth \
  --from-literal=username=netcorenoc_app --from-file=password="$D/app.pw" >/dev/null
kubectl -n "$NS" label secret netcorenoc-db-app-role cnpg.io/reload=true >/dev/null
for customer in acme vivo; do
  (umask 077; head -c 32 /dev/urandom | base64 | tr -d '\n' > "$D/$customer.token")
  kubectl -n "$NS" create secret generic "$customer-mqtt" \
    --from-file=PLUGIN_TOKEN="$D/$customer.token" >/dev/null
done
endgroup

group "the chart"
helm install netcorenoc "$ROOT/deploy/helm/netcorenoc" -n "$NS" \
  -f "$LAB/values-ci.yaml" --wait --timeout 15m
kubectl -n "$NS" get pods -o wide -L netcorenoc-role
endgroup

pod_of() { kubectl -n "$NS" get pods -l "netcorenoc-role=$1" -o name | head -1; }
# Exit 0 when a TCP connection from pod $1 to $2:$3 opens within 3 s.
reaches() {
  kubectl -n "$NS" exec "$1" -- python -c \
    "import socket,sys; s=socket.socket(); s.settimeout(3); sys.exit(s.connect_ex(('$2',$3)))" \
    2>/dev/null
}

group "checks"
# Both pods are Ready as standbys before either leads: on a fresh cluster the lock is taken once
# the database's instances are up, and the labels follow it by a few seconds.
for _ in $(seq 1 36); do
  leader=$(pod_of leader)
  standby=$(pod_of standby)
  if [ -n "$leader" ] && [ -n "$standby" ]; then break; fi
  sleep 5
done
[ -n "$leader" ] && [ -n "$standby" ] ||
  fail "no leader and standby within 3 minutes: ${leader:-none} ${standby:-none}"
# Ready (`/healthz`) is not ready to serve: `/readyz` also wants the schema migrated and the
# database writable, which a leader elected seconds ago may still be checking.
ready=0
for _ in $(seq 1 36); do
  if kubectl -n "$NS" exec "$leader" -- python -c "import urllib.request
urllib.request.urlopen('http://127.0.0.1:8080/readyz', timeout=5)" 2>/dev/null; then ready=1; break; fi
  sleep 5
done
[ "$ready" = 1 ] || fail "the leader's /readyz did not answer 200 within 3 minutes"
leader_ip=$(kubectl -n "$NS" get "$leader" -o jsonpath='{.status.podIP}')
# Tested by what it must refuse, and by what it must let through (README: a policy nobody
# enforces looks like one that works).
reaches "$standby" netcorenoc-db-rw 5432 || fail "the standby cannot reach the database"
if reaches "$standby" "$leader_ip" 8080; then fail "the standby reached the leader's console port"; fi
echo "policies: the database open, the other pod's console refused"
# Two customers' plugin servers (ADR #583): the appliance opens each, and neither opens the other,
# the appliance, the database or the cluster's API.
acme=deployment/netcorenoc-plugin-acme-mqtt
for server in acme-mqtt vivo-mqtt; do
  reaches "$standby" "netcorenoc-plugin-$server" 8080 || fail "the appliance cannot reach $server"
done
reaches "$acme" 127.0.0.1 8080 || fail "acme's server does not answer itself"
while read -r what host port; do
  if reaches "$acme" "$host" "$port"; then fail "acme's plugin server reached $what"; fi
done <<EOT
vivo's netcorenoc-plugin-vivo-mqtt 8080
the-appliance $leader_ip 8080
the-database netcorenoc-db-rw 5432
the-cluster-API kubernetes.default.svc 443
EOT
echo "plugins: open to the appliance; a customer's server reaches nothing but what it names"
endgroup

group "drill: the leader's pod deleted"
start=$(date +%s)
kubectl -n "$NS" delete "$leader" --wait=false
for _ in $(seq 1 60); do
  now=$(pod_of leader)
  if [ -n "$now" ] && [ "$now" != "$leader" ]; then break; fi
  sleep 1
done
took=$(( $(date +%s) - start ))
[ "$(pod_of leader)" = "$standby" ] || fail "the standby did not lead within 60 s"
echo "the standby leads after ${took} s"
[ "$took" -le 30 ] || fail "the hand-over took ${took} s (the lab: about 1.5 s)"
kubectl -n "$NS" rollout status statefulset/netcorenoc --timeout=5m
kubectl -n "$NS" get pods -o wide -L netcorenoc-role
endgroup
echo "ok"
