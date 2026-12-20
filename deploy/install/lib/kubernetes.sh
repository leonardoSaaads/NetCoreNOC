# shellcheck shell=bash
# A Kubernetes cluster (ADR #547): the operators the chart relies on, the platform objects (a
# GatewayClass, a certificate issuer), the namespace and its Secrets — made here, never by the
# chart — then deploy/helm/netcorenoc. On an existing cluster, or on the k3s that k3s.sh installed.

k8s::ask() {
  ui::ask namespace "The namespace" netcorenoc
  ui::ask image "The appliance's image (the cluster must be able to pull it)" "netcorenoc:$(k8s::_version)"
  ui::choose traps "How do traps reach the appliance?" "$([ "${CFG[mode]}" = k3s ] && echo proxy || echo loadbalancer)" \
    "loadbalancer|A LoadBalancer Service that keeps the devices' addresses (MetalLB, a cloud NLB)" \
    "proxy|Broker proxies at the sites (or on this host), over HTTPS: addresses kept, traps buffered"
}

k8s::_version() { sed -n 's/^appVersion: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "${CFG[source]}/deploy/helm/netcorenoc/Chart.yaml"; }

k8s::_operators() {
  ui::step "The operators: Envoy Gateway, cert-manager${CFG[db]/#bundled/, CloudNativePG}"
  local work
  work=$(mktemp -d)
  sys::fetch "$ENVOY_GATEWAY_URL" "$work/envoy-gateway.yaml"
  sys::fetch "$CERT_MANAGER_URL" "$work/cert-manager.yaml"
  # Envoy Gateway's manifest carries the Gateway API CRDs it was built for, under its own field
  # manager: server-side, taking them over (k3s's own copy is switched off by k3s.sh).
  sys::run kubectl apply --server-side --force-conflicts -f "$work/envoy-gateway.yaml"
  sys::run kubectl apply --server-side -f "$work/cert-manager.yaml"
  if [ "${CFG[db]}" = bundled ]; then
    sys::fetch "$CNPG_URL" "$work/cnpg.yaml"
    sys::run kubectl apply --server-side -f "$work/cnpg.yaml"
  fi
  local d
  for d in envoy-gateway-system/envoy-gateway cert-manager/cert-manager cert-manager/cert-manager-webhook \
    ${CFG[db]/#bundled/cnpg-system/cnpg-controller-manager}; do
    [ "$d" = managed ] && continue
    sys::run kubectl -n "${d%/*}" rollout status "deployment/${d#*/}" --timeout=10m
  done
  if [ "${CFG[backup]}" = s3 ]; then  # it needs cert-manager's webhook up
    sys::fetch "$BARMAN_PLUGIN_URL" "$work/barman.yaml"
    sys::run kubectl apply --server-side -f "$work/barman.yaml"
    sys::run kubectl -n cnpg-system rollout status deployment/barman-cloud --timeout=10m
  fi
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
}

k8s::_issuer() {
  printf 'apiVersion: gateway.networking.k8s.io/v1\nkind: GatewayClass\nmetadata: {name: envoy}\n'
  printf 'spec: {controllerName: gateway.envoyproxy.io/gatewayclass-controller}\n---\n'
  case ${CFG[exposure]} in
    internal)
      cat <<YAML
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: netcorenoc-selfsigned}
spec: {selfSigned: {}}
---
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: netcorenoc-ca, namespace: cert-manager}
spec:
  isCA: true
  commonName: NetCoreNOC internal CA
  secretName: netcorenoc-ca
  duration: 87600h
  privateKey: {algorithm: ECDSA, size: 256}
  issuerRef: {kind: ClusterIssuer, name: netcorenoc-selfsigned}
---
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: internal-ca}
spec: {ca: {secretName: netcorenoc-ca}}
YAML
      ;;
    letsencrypt)
      cat <<YAML
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: letsencrypt}
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: ${CFG[email]}
    privateKeySecretRef: {name: letsencrypt-account}
    solvers:
      - http01:
          gatewayHTTPRoute:
            parentRefs:
              - {name: netcorenoc-external, namespace: ${CFG[namespace]}, sectionName: http, kind: Gateway}
YAML
      ;;
    cloudflare)
      cat <<YAML
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: letsencrypt}
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: ${CFG[email]}
    privateKeySecretRef: {name: letsencrypt-account}
    solvers:
      - dns01:
          cloudflare:
            apiTokenSecretRef: {name: cloudflare-api-token, key: api-token}
YAML
      ;;
  esac
}

k8s::_values() {
  local public=0
  case ${CFG[exposure]} in letsencrypt | cloudflare) public=1 ;; esac
  printf '# Written by deploy/install/netcorenoc-install. No secret here: they are in Secrets.\n'
  printf 'image:\n  repository: "%s"\n  tag: "%s"\n' "${CFG[image]%:*}" "${CFG[image]##*:}"
  printf 'keys: {existingSecret: netcorenoc-keys}\n'
  if [ "${CFG[db]}" = managed ]; then
    printf 'database:\n  mode: external\n  external:\n'
    printf '    url: "%s"\n    passwordSecret: {name: netcorenoc-db, key: password}\n' "${CFG[db_url]}"
    printf '    ownerUrl: "%s"\n    ownerPasswordSecret: {name: netcorenoc-db, key: password}\n' "${CFG[db_url]}"
  else
    printf 'database:\n  cnpg:\n'
    [ "${CFG[mode]}" = k3s ] && printf '    instances: 1   # one node: replicas would share its disk\n'
    sizing::cnpg_storage
    [ "${CFG[size]:-}" = small ] && printf '    resources: {cpu: 500m, memory: 1Gi}   # %s\n' "${CFG[node]}"
    printf '    appRole: {passwordSecret: netcorenoc-db-app-role}\n    backup:\n'
    if [ "${CFG[backup]}" = s3 ]; then
      printf '      enabled: true\n      destinationPath: "s3://%s/%s/"\n' "${CFG[s3_bucket]}" "${CFG[s3_prefix]}"
      [ -n "${CFG[s3_endpoint]}" ] && printf '      endpointURL: "%s"\n' "${CFG[s3_endpoint]}"
      printf '      s3:\n        credentialsSecret: netcorenoc-backup-s3\n'
      # Server-side encryption by header is AWS's; R2, B2 and MinIO encrypt at rest by themselves.
      [ -n "${CFG[s3_endpoint]}" ] && printf '        serverSideEncryption: ""\n'
    else
      printf '      enabled: false\n'
    fi
  fi
  if [ "${CFG[mode]}" = k3s ]; then
    printf 'replicas: 1   # one node; three nodes and the Kubernetes path for a standby\n'
    [ "${CFG[size]:-}" = small ] && printf 'resources: {cpu: 500m, memory: 768Mi}   # %s\n' "${CFG[node]}"
    # ADR #550: an Ollama on this node, listening beyond loopback: the Service `ollama` leads to it.
    [ -n "${OLLAMA_ADDRESS:-}" ] && printf 'ollama: {address: "%s"}\n' "$OLLAMA_ADDRESS"
  fi
  printf 'traps:\n  service:\n    type: %s\n' "$([ "${CFG[traps]}" = proxy ] && echo ClusterIP || echo LoadBalancer)"
  printf 'gateway:\n'
  if [ "$public" = 1 ]; then
    printf '  internal: {enabled: false}\n  external:\n    enabled: true\n    hostname: "%s"\n' "${CFG[hostname]}"
    printf '    certificate: {issuerRef: {kind: ClusterIssuer, name: letsencrypt}}\n'
    printf '    allowedCIDRs: [%s]\n' "$(printf '%s' "${CFG[allowed]}" | sed 's/[[:space:]]//g; s/,/, /g')"
    [ "${CFG[exposure]}" = letsencrypt ] && printf '    httpRedirect: true   # HTTP-01 answers here\n'
  else
    printf '  internal:\n    hostname: "%s"\n' "${CFG[hostname]}"
  fi
  # One node: one Envoy proxy (a second on the same node adds nothing), asking for what one
  # console needs rather than Envoy Gateway's 512 MiB.
  [ "${CFG[mode]}" = k3s ] && printf '  envoy:\n    proxyReplicas: 1\n    proxyResources: {requests: {cpu: 100m, memory: 128Mi}, limits: {memory: 512Mi}}\n'
  settings::values
}

# ADR #553: k3s is one node, often a small one (a VM of 2 CPUs and 4 GiB). The chart's sizes are a
# production cluster's — two CPUs for the appliance, 2 GiB for the database — and on such a node
# they are never scheduled ("Insufficient cpu"). What the node can allocate decides: below 4 CPUs
# or 7.5 GiB the appliance asks for 500m and 768 MiB, the database for 500m and 1 GiB. Later, the
# appliance's size is Settings → System → Availability → Pod size (in place); the database's,
# `database.cnpg.resources` in values.yaml.
k8s::_size() {
  local cpu mem
  CFG[size]=chart
  [ "${CFG[mode]}" = k3s ] || return 0
  read -r cpu mem < <(kubectl get nodes -o jsonpath='{.items[0].status.allocatable.cpu} {.items[0].status.allocatable.memory}' 2>/dev/null || true) || true
  if [ -z "${mem:-}" ]; then  # --dry-run, or no cluster yet: this host's own figures
    cpu=$(nproc 2>/dev/null || echo 1) mem="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)Ki"
  fi
  case $cpu in *m) cpu=${cpu%m} ;; *) cpu=$((${cpu%%.*} * 1000)) ;; esac
  case $mem in
    *Ki) mem=$((${mem%Ki} / 1024)) ;; *Mi) mem=${mem%Mi} ;; *Gi) mem=$((${mem%Gi} * 1024)) ;;
    *) mem=$((${mem:-0} / 1048576)) ;;
  esac
  CFG[node]="this node allocates $((cpu / 1000)).$((cpu % 1000 / 100)) CPUs and $((mem / 1024)).$((mem % 1024 * 10 / 1024)) GiB"
  if [ "$cpu" -lt 4000 ] || [ "$mem" -lt 7680 ]; then
    CFG[size]=small
    ui::say "  Sized for this node (${CFG[node]#this node allocates }): the appliance 500m CPU and 768 MiB,"
    ui::say "  the database 500m and 1 GiB, one Envoy proxy."
  fi
  return 0
}

# k8s::_keys_refused NS — the Secret netcorenoc-keys is what an installer before ADR #553 made: in
# each file one line of letters and digits only, no base64 the appliance takes (a key there ends in
# `=`), so it never started and sealed nothing with them. Read here, never printed.
k8s::_keys_refused() {
  local ns=$1 file content
  for file in secret.key secrets.key; do
    content=$(kubectl -n "$ns" get secret netcorenoc-keys -o jsonpath="{.data.${file//./\\.}}" 2>/dev/null |
      base64 -d 2>/dev/null) || return 1
    [[ $content =~ ^[A-Za-z0-9]{30,44}$ ]] || return 1
  done
}

k8s::_secrets() {
  local ns=${CFG[namespace]} work restart=0
  work=$(mktemp -d)
  chmod 700 "$work"
  # Written, then applied: a pipe into a printed command (--dry-run) could end its writer early.
  printf 'apiVersion: v1\nkind: Namespace\nmetadata:\n  name: %s\n' "$ns" |
    sys::write "${CFG[state]}/namespace.yaml" 0644
  sys::run kubectl apply -f "${CFG[state]}/namespace.yaml"
  sys::run kubectl label namespace "$ns" pod-security.kubernetes.io/enforce=restricted --overwrite
  if [ "${DRY_RUN:-0}" != 1 ] && k8s::_keys_refused "$ns"; then
    # Anything else in a Secret of that name is kept as it is: it may be what reads the data.
    ui::warn "the Secret netcorenoc-keys holds keys the appliance refuses (an earlier installer's): made again"
    sys::run kubectl -n "$ns" delete secret netcorenoc-keys
    restart=1
  fi
  if [ "${DRY_RUN:-0}" = 1 ] || ! kubectl -n "$ns" get secret netcorenoc-keys >/dev/null 2>&1; then
    # The two key files: what makes a restored database readable. Kept apart from it (runbook).
    (umask 077 && sys::key >"$work/secret.key" && sys::key >"$work/secrets.key")
    sys::run kubectl -n "$ns" create secret generic netcorenoc-keys \
      --from-file=secret.key="$work/secret.key" --from-file=secrets.key="$work/secrets.key"
  fi
  # A pod that stopped on the refused keys starts again on these: its template is unchanged, so the
  # upgrade would not roll it, and Helm would see only a pod that failed.
  if [ "$restart" = 1 ] && kubectl -n "$ns" get statefulset netcorenoc >/dev/null 2>&1; then
    sys::run kubectl -n "$ns" rollout restart statefulset/netcorenoc
  fi
  if [ "${CFG[db]}" = managed ]; then
    db::password "$work/db"
    sys::run kubectl -n "$ns" create secret generic netcorenoc-db --from-file=password="$work/db"
  elif [ "${DRY_RUN:-0}" = 1 ] || ! kubectl -n "$ns" get secret netcorenoc-db-app-role >/dev/null 2>&1; then
    (umask 077 && sys::random 24 32 >"$work/app")
    sys::run kubectl -n "$ns" create secret generic netcorenoc-db-app-role --type=kubernetes.io/basic-auth \
      --from-literal=username=netcorenoc_app --from-file=password="$work/app"
    sys::run kubectl -n "$ns" label secret netcorenoc-db-app-role cnpg.io/reload=true
  fi
  if [ "${CFG[backup]}" = s3 ]; then
    backup::keys "$work"
    sys::run kubectl -n "$ns" create secret generic netcorenoc-backup-s3 \
      --from-file=ACCESS_KEY_ID="$work/s3_access_key_id" --from-file=ACCESS_SECRET_KEY="$work/s3_secret_access_key"
  fi
  if [ "${CFG[exposure]}" = cloudflare ]; then
    ui::hint "Cloudflare: My Profile → API Tokens → Create → \"Edit zone DNS\" for the console's zone."
    ui::secret cf_api_token_file "The Cloudflare API token" "$work/cf"
    sys::run kubectl -n cert-manager create secret generic cloudflare-api-token --from-file=api-token="$work/cf"
  fi
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
}

k8s::apply() {
  sys::need kubectl helm
  [ "${DRY_RUN:-0}" = 1 ] || kubectl version >/dev/null 2>&1 || ui::die "kubectl cannot reach a cluster (KUBECONFIG?)"
  k8s::_operators
  ui::step "The platform: a GatewayClass and the certificate issuer"
  k8s::_issuer | sys::write "${CFG[state]}/platform.yaml" 0644
  sys::run kubectl apply -f "${CFG[state]}/platform.yaml"
  ui::step "The namespace ${CFG[namespace]} and its Secrets (made here, never by the chart)"
  k8s::_secrets
  ui::step "The chart"
  k8s::_size
  k8s::_values | sys::write "${CFG[state]}/values.yaml" 0644
  settings::save
  k8s::_settle
  local since
  since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  if ! sys::run helm upgrade --install netcorenoc "${CFG[source]}/deploy/helm/netcorenoc" \
    -n "${CFG[namespace]}" -f "${CFG[state]}/values.yaml" --wait --timeout 20m; then
    k8s::_diagnose "$since"
    ui::die "the chart did not come up (above: what is not ready, and why). The release is kept:
       fix the cause, then run the installer again."
  fi
  finish::record
  finish::done
}

# ADR #553: a release an earlier attempt left behind. One that never ran and has no database yet
# (its first install was refused) is removed, so this run is a first install again: an upgrade
# would run the migrations (a pre-upgrade hook) before any database exists, and fail. One stuck
# mid-operation goes back to the last revision that ran. Anything else is upgraded as it is.
k8s::_settle() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  local ns=${CFG[namespace]} status good
  status=$(helm status netcorenoc -n "$ns" 2>/dev/null | sed -n 's/^STATUS: //p' || true)
  case $status in "" | deployed) return 0 ;; esac
  good=$(helm history netcorenoc -n "$ns" -o yaml 2>/dev/null |
    awk '/^- / {r = ""} /revision:/ {r = $NF} /status: (deployed|superseded)$/ {g = r} END {print g}' || true)
  if [ -n "$good" ]; then
    case $status in
      pending-*)
        ui::warn "the release was left mid-operation ($status): back to revision $good, the last that ran"
        sys::run helm rollback netcorenoc "$good" -n "$ns" --wait --timeout 10m
        ;;
    esac
    return 0
  fi
  if [ "${CFG[db]}" = bundled ] && kubectl -n "$ns" get clusters.postgresql.cnpg.io netcorenoc-db >/dev/null 2>&1; then
    case $status in pending-*) ui::die "the release \"netcorenoc\" was left mid-install ($status) with its database.
       Keep the database and clear the release: kubectl -n $ns delete secret -l owner=helm,name=netcorenoc,status=$status
       then run the installer again." ;; esac
    return 0  # its database exists: the migrations' hook finds it
  fi
  ui::warn "an earlier attempt left the release \"netcorenoc\" ($status), which never ran: removing it to install afresh (the namespace and its Secrets stay)"
  sys::run helm uninstall netcorenoc -n "$ns" --wait --timeout 10m
  # A hook's Job is not the release's: helm uninstall leaves the failed migrations behind.
  sys::run kubectl -n "$ns" delete jobs -l app.kubernetes.io/instance=netcorenoc,app.kubernetes.io/component=migrate --ignore-not-found
}

# What is not ready, and why: the pods, the database, the latest warnings, the migrations' last
# lines (ADR #553). Read-only.
k8s::_diagnose() {
  local ns=${CFG[namespace]} since=$1 job
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  ui::step "What did not come up"
  kubectl -n "$ns" get pods -o wide 2>&1 | sed 's/^/  /' || true
  [ "${CFG[db]}" = bundled ] && { kubectl -n "$ns" get clusters.postgresql.cnpg.io 2>&1 | sed 's/^/  /' || true; }
  # This attempt's warnings only: an earlier one's (a pod Pending, a hook gone) would mislead.
  ui::say "  Warnings since $since:"
  # An event's last time is any of three fields, by the API that wrote it: the latest is taken.
  kubectl -n "$ns" get events --field-selector type=Warning -o jsonpath='{range .items[*]}{.lastTimestamp}{"|"}{.series.lastObservedTime}{"|"}{.eventTime}{"|"}{.involvedObject.kind}/{.involvedObject.name}{"|"}{.reason}{"|"}{.message}{"\n"}{end}' 2>/dev/null |
    awk -F'|' -v s="$since" '{t = ""; for (i = 1; i <= 3; i++) if ($i ~ /^[0-9]/ && $i > t) t = $i}
      t >= s {print substr(t, 1, 19) "  " $4 "  " $5 ": " $6}' |
    sort | tail -n 8 | cut -c1-260 | sed 's/^/  /' || true
  job=$(kubectl -n "$ns" get jobs -l app.kubernetes.io/component=migrate --sort-by=.metadata.creationTimestamp \
    -o jsonpath='{range .items[*]}{.metadata.creationTimestamp} {.metadata.name}{"\n"}{end}' 2>/dev/null |
    awk -v s="$since" '$1 >= s {j = $2} END {print j}' || true)
  if [ -n "$job" ]; then
    ui::say "  The migrations (job/$job), last lines:"
    kubectl -n "$ns" logs "job/$job" --all-containers --tail=12 --pod-running-timeout=10s 2>&1 |
      cut -c1-260 | sed 's/^/  /' || true
  fi
  # ADR #554: a pod that is not ready says why in its own log (the start before, if it restarted).
  # The first administrator's password is in it once: it is masked here, as `netcorenoc logs` does.
  local pod ready restarts
  while read -r pod ready restarts; do
    [ -n "$pod" ] || continue
    case $ready in *false*) ;; *) continue ;; esac
    ui::say "  $pod, last lines of its log:"
    kubectl -n "$ns" logs "$pod" --all-containers --tail=12 $([ "${restarts:-0}" -gt 0 ] && echo --previous) 2>&1 |
      sys::mask | cut -c1-260 | sed 's/^/  /' || true
  done < <(kubectl -n "$ns" get pods -l app.kubernetes.io/instance=netcorenoc -o \
    jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[*].ready} {.status.containerStatuses[0].restartCount}{"\n"}{end}' 2>/dev/null || true)
}
