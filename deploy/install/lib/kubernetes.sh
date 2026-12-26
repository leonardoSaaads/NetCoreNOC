# shellcheck shell=bash
# A Kubernetes cluster (ADR #547): the operators the chart relies on, the platform objects (a
# GatewayClass, a certificate issuer), the namespace and its Secrets — made here, never by the
# chart — then deploy/helm/netcorenoc. On an existing cluster, or on the k3s that k3s.sh installed.

k8s::ask() {
  ui::ask namespace "The namespace" netcorenoc
  ui::ask image "The appliance's image (the cluster must be able to pull it)" "$(k8s::_default_image)"
  ui::choose traps "How do traps reach the appliance?" "$([ "${CFG[mode]}" = k3s ] && echo proxy || echo loadbalancer)" \
    "loadbalancer|A LoadBalancer Service that keeps the devices' addresses (MetalLB, a cloud NLB)" \
    "proxy|Broker proxies at the sites (or on this host), over HTTPS: addresses kept, traps buffered"
}

# k8s::_default_image — a release's published image, by digest (ADR #569). From the source: on k3s
# it is built here and named for the embedded mirror, which shares it with the other servers
# (ADR #557); elsewhere it is one you pushed to a registry the cluster reaches.
k8s::_default_image() {
  if release::published; then release::image NETCORENOC_IMAGE
  elif [ "${CFG[mode]}" = k3s ]; then printf '%s/netcorenoc:%s' "$K3S_REGISTRY" "$(k8s::_version)"
  else printf 'netcorenoc:%s' "$(k8s::_version)"; fi
}

# k8s::_image_values IMAGE — `registry/name:tag@sha256:…` as the chart's three values.
k8s::_image_values() {
  local name=${1%%@*} tag='' digest=''
  case $1 in *@*) digest=${1#*@} ;; esac
  case ${name##*/} in *:*) tag=${name##*:} name=${name%:*} ;; esac
  printf 'image:\n  repository: "%s"\n  tag: "%s"\n  digest: "%s"\n' "$name" "$tag" "$digest"
}

k8s::_version() { sed -n 's/^appVersion: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "${CFG[source]}/deploy/helm/netcorenoc/Chart.yaml"; }

k8s::_operators() {
  ui::step "The operators: Envoy Gateway, cert-manager${CFG[db]/#bundled/, CloudNativePG}"
  local work two=0
  sys::scratch work
  mkdir -p "$work/envoy-gateway" "$work/cnpg"
  [ "$(k8s::_schedulable)" -ge 2 ] && two=1
  sys::fetch "$ENVOY_GATEWAY_URL" "$work/envoy-gateway/manifest.yaml"
  sys::fetch "$CERT_MANAGER_URL" "$work/cert-manager.yaml"
  # Envoy Gateway's manifest carries the Gateway API CRDs it was built for, under its own field
  # manager: server-side, taking them over (k3s's own copy is switched off by k3s.sh).
  k8s::_apply "$two" "$work/envoy-gateway" envoy-gateway \
    '{app.kubernetes.io/name: gateway-helm, control-plane: envoy-gateway}' --force-conflicts
  sys::run kubectl apply --server-side -f "$work/cert-manager.yaml"
  if [ "${CFG[db]}" = bundled ]; then
    sys::fetch "$CNPG_URL" "$work/cnpg/manifest.yaml"
    k8s::_apply "$two" "$work/cnpg" cnpg-controller-manager '{app.kubernetes.io/name: cloudnative-pg}'
  fi
  local d
  for d in envoy-gateway-system/envoy-gateway cert-manager/cert-manager cert-manager/cert-manager-webhook \
    ${CFG[db]/#bundled/cnpg-system/cnpg-controller-manager}; do
    [ "$d" = managed ] && continue
    k8s::_ready "$d"
  done
  if [ "${CFG[backup]}" = s3 ]; then  # it needs cert-manager's webhook up
    sys::fetch "$BARMAN_PLUGIN_URL" "$work/barman.yaml"
    sys::run kubectl apply --server-side -f "$work/barman.yaml"
    k8s::_ready cnpg-system/barman-cloud
  fi
  rm -rf "$work"
}

# ADR #555, the two-node drill: the operators' one pod each was lost with its node, and the
# database's failover waited six minutes for it — Kubernetes evicts a pod from a node gone silent
# only after 300 s, and only CloudNativePG's operator promotes a replica. Envoy Gateway's controller
# is what tells the proxies where the console's leader went. With two nodes or more, both run two
# replicas, on two nodes where they can: each elects its leader through a Lease (--leader-elect;
# Envoy Gateway's own), and the other takes over in seconds (CloudNativePG documents more replicas
# as its operator's high availability). Done by kubectl's built-in kustomize over the project's own
# manifest, so a rerun applies the same and changes nothing.
#   k8s::_apply TWO DIR DEPLOYMENT MATCH-LABELS [kubectl apply flags] — DIR/manifest.yaml
k8s::_apply() {
  local two=$1 dir=$2 deployment=$3 labels=$4
  shift 4
  if [ "$two" != 1 ]; then
    sys::run kubectl apply --server-side "$@" -f "$dir/manifest.yaml"
    return 0
  fi
  cat <<YAML | sys::write "$dir/kustomization.yaml" 0644
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [manifest.yaml]
patches:
  - target: {kind: Deployment, name: $deployment}
    patch: |
      - {op: add, path: /spec/replicas, value: 2}
      - op: add
        path: /spec/template/spec/affinity
        value:
          podAntiAffinity:
            preferredDuringSchedulingIgnoredDuringExecution:
              - weight: 100
                podAffinityTerm:
                  topologyKey: kubernetes.io/hostname
                  labelSelector: {matchLabels: $labels}
YAML
  sys::run kubectl apply --server-side "$@" -k "$dir"
}

# k8s::_schedulable — how many nodes take workloads (k8s::_free's count; 0 without a cluster).
k8s::_schedulable() {
  local count
  read -r count _ < <(printf '%s\n--\n' "$(k8s::_nodes)" | k8s::_free "") || count=0
  echo "${count:-0}"
}

# The nodes, a line each: name|allocatable CPU|allocatable memory|unschedulable|taint effects|Ready.
k8s::_nodes() {
  kubectl get nodes -o jsonpath='{range .items[*]}{.metadata.name}{"|"}{.status.allocatable.cpu}{"|"}{.status.allocatable.memory}{"|"}{.spec.unschedulable}{"|"}{.spec.taints[*].effect}{"|"}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' 2>/dev/null || true
}

# k8s::_ready NAMESPACE/DEPLOYMENT — waits until it is Available. Not `rollout status`: that gives
# up at once on a Deployment past its progress deadline, one an earlier attempt waited out, even
# once its pod has started (ADR #555). Not Available in 10 minutes: its pods and their warnings.
k8s::_ready() {
  local ns=${1%/*} name=${1#*/}
  sys::run kubectl -n "$ns" wait --for=condition=Available "deployment/$name" --timeout=10m && return 0
  k8s::_why "$ns"
  ui::die "$name (namespace $ns) was not ready in 10 minutes: its pods and their latest warnings are above."
}

# k8s::_why NAMESPACE — the pods that are not ready, and the namespace's latest warnings: a node's
# network add-on missing its plugins, an image not pulled, a volume not mounted. Read-only.
k8s::_why() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  kubectl -n "$1" get pods -o wide 2>&1 | sed 's/^/  /' || true
  kubectl -n "$1" get events --field-selector type=Warning --sort-by=.lastTimestamp \
    -o custom-columns=OBJECT:.involvedObject.name,REASON:.reason,MESSAGE:.message --no-headers 2>/dev/null |
    tail -n 6 | cut -c1-300 | sed 's/^/  /' || true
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

# The managed database's CA: given now, or kept in its Secret by an earlier run.
k8s::_database_ca() {
  [ -n "${CFG[db_ca_file]:-}" ] || { [ "${DRY_RUN:-0}" != 1 ] &&
    kubectl -n "${CFG[namespace]}" get secret netcorenoc-db-ca >/dev/null 2>&1; }
}

k8s::_values() {
  local public=0
  case ${CFG[exposure]} in letsencrypt | cloudflare) public=1 ;; esac
  printf '# Written by deploy/install/netcorenoc-install. No secret here: they are in Secrets.\n'
  k8s::_image_values "${CFG[image]}"
  printf 'keys: {existingSecret: netcorenoc-keys}\n'
  if [ "${CFG[db]}" = managed ]; then
    # Two roles (ADR #576): the owner given here migrates, and makes the one the appliance runs as.
    local ca="" user
    user=$(db::runtime_user)
    k8s::_database_ca && ca=/run/netcorenoc-db/ca.crt
    printf 'database:\n  mode: external\n  external:\n'
    printf '    url: "%s"\n    passwordSecret: {name: netcorenoc-db-runtime, key: password}\n' "$(db::url "$user" "$ca")"
    printf '    ownerUrl: "%s"\n    ownerPasswordSecret: {name: netcorenoc-db, key: password}\n' "$(db::url "" "$ca")"
    [ -z "$ca" ] || printf '    caSecret: {name: netcorenoc-db-ca, key: ca.crt}\n'
  else
    printf 'database:\n  cnpg:\n'
    case ${CFG[nodes]:-} in
      1) printf '    instances: 1   # one node: replicas would share its disk\n' ;;
      2)
        # ADR #555: two nodes hold two instances (each its own). `required` would stop every write
        # while the replica's node is down, and after a failover until the old primary returns.
        printf '    instances: 2   # two nodes: a primary and its replica, one on each\n'
        printf '    synchronous: {number: 1, dataDurability: preferred}   # the replica confirms commits while it is up\n'
        ;;
    esac
    sizing::cnpg_storage
    [ "${CFG[size]:-}" = small ] && printf '    resources: {cpu: 500m, memory: 1Gi}   # %s\n' "${CFG[node]}"
    # The server is this release's own: its runtime role may read the replicas' lag (pg_monitor),
    # which Settings → Availability shows (ADR #557).
    printf '    appRole: {passwordSecret: netcorenoc-db-app-role, monitor: true}\n    backup:\n'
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
  [ "${CFG[nodes]:-}" = 1 ] && printf 'replicas: 1   # one node: no standby (two nodes or more for one)\n'
  [ "${CFG[size]:-}" = small ] && printf 'resources: {cpu: 500m, memory: 768Mi}   # %s\n' "${CFG[node]}"
  # ADR #550: an Ollama on this node, listening beyond loopback: the Service `ollama` leads to it.
  [ "${CFG[mode]}" = k3s ] && [ -n "${OLLAMA_ADDRESS:-}" ] && printf 'ollama: {address: "%s"}\n' "$OLLAMA_ADDRESS"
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
  # One node: one Envoy proxy (a second on the same node adds nothing). A small node: each asks for
  # what one console needs rather than Envoy Gateway's 512 MiB.
  if [ "${CFG[nodes]:-}" = 1 ] || [ "${CFG[size]:-}" = small ]; then
    printf '  envoy:\n'
    [ "${CFG[nodes]:-}" = 1 ] && printf '    proxyReplicas: 1\n'
    [ "${CFG[size]:-}" = small ] && printf '    proxyResources: {requests: {cpu: 100m, memory: 128Mi}, limits: {memory: 512Mi}}\n'
  fi
  settings::values
}

# ADR #553, #555: what the cluster can give decides the values, not the chart's defaults (a
# production cluster's). The nodes that take workloads are counted (Ready, not cordoned, no
# NoSchedule or NoExecute taint: a tainted control plane is not one), and the smallest of them is
# measured by what it can still allocate: its allocatable, less what its pods already ask for
# (this release's own pods aside, so a rerun measures what the first run did).
#  - The size: on one node the chart asks for about 3.2 CPUs and 4 GiB (the appliance 2 CPUs and
#    1 GiB, a database instance 1 and 2 GiB, an Envoy proxy). Below that, the appliance asks for
#    500m and 768 MiB, the database for 500m and 1 GiB, each Envoy proxy for 100m and 128 MiB.
#    Later, the appliance's size is Settings → System → Availability → Pod size (in place); the
#    database's, `database.cnpg.resources` in values.yaml.
#  - The shape (k8s::_values): one node, one of each; two, two of each; three or more, the chart's.
k8s::_shape() {
  local nodes pods line count cpu mem
  CFG[size]=chart CFG[nodes]=
  nodes=$(k8s::_nodes)
  pods=$(kubectl get pods -A -o jsonpath='{range .items[?(@.spec.nodeName)]}{.spec.nodeName}{"|"}{.metadata.namespace}{"|"}{.status.phase}{"|"}{range .spec.containers[*]}{.resources.requests.cpu}{","}{.resources.requests.memory}{";"}{end}{"\n"}{end}' 2>/dev/null) || pods=
  line=$(printf '%s\n--\n%s\n' "$nodes" "$pods" | k8s::_free "${CFG[namespace]}")
  read -r count cpu mem <<<"$line"
  if [ "${count:-0}" = 0 ]; then
    [ "${CFG[mode]}" = k3s ] || return 0  # --dry-run, or no cluster to read: the chart's own
    # k3s before it runs (--dry-run): this host is its one node.
    count=1 cpu=$(($(nproc 2>/dev/null || echo 1) * 1000)) mem=$(($(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0) / 1024))
  fi
  CFG[nodes]=$count
  CFG[node]="$((cpu / 1000)).$((cpu % 1000 / 100)) CPUs and $((mem / 1024)).$((mem % 1024 * 10 / 1024)) GiB free"
  [ "$count" -gt 1 ] && CFG[node]+=" (the smallest of $count nodes)"
  if [ "$cpu" -lt 3200 ] || [ "$mem" -lt 4096 ]; then
    CFG[size]=small
    ui::say "  Sized for ${CFG[node]}: the appliance 500m CPU and 768 MiB, the database"
    ui::say "  500m and 1 GiB, each Envoy proxy 100m and 128 MiB."
  fi
  [ "${CFG[mode]}" = kubernetes ] && [ "${CFG[traps]}" = loadbalancer ] && k8s::_excluded
  [ "${CFG[mode]}" = kubernetes ] && [ "$count" -gt 1 ] && k8s::_dns
  if [ "$count" = 2 ] && [ "${CFG[mode]}" = kubernetes ]; then
    ui::warn "two nodes: the NOC rides out the loss of the node without the control plane (one appliance pod and
         one database instance on each; measured: about 80 s without traps, then the other leads). Not
         the loss of the control plane's node: with no API server nothing fails over, and the database
         stops itself rather than risk two primaries. Three control-plane nodes for that; broker proxies
         at the sites keep the traps meanwhile (docs/install.md#two-nodes)."
  fi
  return 0
}

# ADR #555, the two-node drill: kubeadm labels its control plane
# node.kubernetes.io/exclude-from-external-load-balancers, and MetalLB and the clouds' load
# balancers honour it. A node that takes workloads and keeps the label gets no load balancer's
# traffic: with the leader there, no trap arrived (the trap Service keeps the devices' addresses,
# so only the leader's own node may announce it). Removing it is the step kubeadm and Talos document
# with untainting a control plane; it is the cluster's, so asked, never assumed.
k8s::_excluded() {
  local -a nodes=()
  mapfile -t nodes < <(kubectl get nodes -l node.kubernetes.io/exclude-from-external-load-balancers \
    -o jsonpath='{range .items[*]}{.metadata.name}{"|"}{.spec.taints[*].effect}{"\n"}{end}' 2>/dev/null |
    awk -F'|' '$1 != "" && $2 !~ /NoSchedule|NoExecute/ {print $1}' || true)
  [ "${#nodes[@]}" -gt 0 ] || return 0
  ui::warn "${nodes[*]}: takes workloads but is excluded from load balancers (the label
         node.kubernetes.io/exclude-from-external-load-balancers, which kubeadm gives a control plane):
         while the leader runs there, no trap reaches it. Remove the label (docs/install.md#two-nodes):
         kubectl label node ${nodes[*]} node.kubernetes.io/exclude-from-external-load-balancers-"
  if ui::confirm_no "Remove that label now?"; then
    sys::run kubectl label node "${nodes[@]}" node.kubernetes.io/exclude-from-external-load-balancers-
  fi
}

# k8s::_free NAMESPACE — reads the nodes, a line `--`, then the pods (k8s::_shape's two queries,
# fields split by |); prints how many nodes take workloads, and the CPU (millicores) and memory
# (MiB) the one with the least left can still allocate. The pods of NAMESPACE do not count.
k8s::_free() {
  awk -F'|' -v ns="$1" '
    function cpu(v) { if (v == "") return 0; if (v ~ /m$/) return substr(v, 1, length(v) - 1) + 0; return v * 1000 }
    function mem(v,  n) {
      if (v == "") return 0
      n = v + 0
      if (v ~ /Ki$/) return n / 1024
      if (v ~ /Mi$/) return n
      if (v ~ /Gi$/) return n * 1024
      if (v ~ /Ti$/) return n * 1048576
      if (v ~ /k$/) return n * 1000 / 1048576
      if (v ~ /M$/) return n * 1000000 / 1048576
      if (v ~ /G$/) return n * 1000000000 / 1048576
      return n / 1048576
    }
    $0 == "--" { pods = 1; next }
    !pods && NF >= 6 && $4 != "true" && $5 !~ /NoSchedule|NoExecute/ && $6 == "True" {
      free_cpu[$1] = cpu($2); free_mem[$1] = mem($3)
    }
    pods && ($1 in free_cpu) && $2 != ns && $3 != "Succeeded" && $3 != "Failed" {
      k = split($4, c, ";")
      for (i = 1; i <= k; i++) if (split(c[i], r, ",") == 2) { free_cpu[$1] -= cpu(r[1]); free_mem[$1] -= mem(r[2]) }
    }
    END {
      n = 0
      for (node in free_cpu) {
        n++
        if (n == 1 || free_cpu[node] < low_cpu) low_cpu = free_cpu[node]
        if (n == 1 || free_mem[node] < low_mem) low_mem = free_mem[node]
      }
      if (low_cpu < 0) low_cpu = 0
      if (low_mem < 0) low_mem = 0
      printf "%d %d %d\n", n, low_cpu, low_mem
    }'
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

# k8s::_fresh SECRET FLAG [NAMESPACE] — true when the Secret must be made: it is not there, or a
# --*-file flag gives its value anew. A replaced one is deleted first (`create` refuses to overwrite).
k8s::_fresh() {
  local ns=${3:-${CFG[namespace]}}
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  kubectl -n "$ns" get secret "$1" >/dev/null 2>&1 || return 0
  [ -n "${CFG[$2]:-}" ] || return 1
  sys::run kubectl -n "$ns" delete secret "$1"
}

k8s::_secrets() {
  local ns=${CFG[namespace]} work restart=0
  sys::scratch work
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
  # A rerun (`netcorenoc reconfigure`, `nodes add`) keeps the Secrets it finds and asks for none of
  # them again: a secret is given again only to change it (ADR #557).
  if [ "${CFG[db]}" = managed ]; then
    if k8s::_fresh netcorenoc-db db_password_file; then
      db::password "$work/db"
      sys::run kubectl -n "$ns" create secret generic netcorenoc-db --from-file=password="$work/db"
    fi
    if [ "${DRY_RUN:-0}" = 1 ] || ! kubectl -n "$ns" get secret netcorenoc-db-runtime >/dev/null 2>&1; then
      (umask 077 && sys::random 24 32 >"$work/runtime")
      sys::run kubectl -n "$ns" create secret generic netcorenoc-db-runtime --from-file=password="$work/runtime"
    fi
    if [ -n "${CFG[db_ca_file]:-}" ] && k8s::_fresh netcorenoc-db-ca db_ca_file; then
      sys::run kubectl -n "$ns" create secret generic netcorenoc-db-ca --from-file=ca.crt="${CFG[db_ca_file]}"
    fi
    k8s::_database_ca || ui::warn "the database's identity is not checked: give its CA certificate with --db-ca-file"
  elif [ "${DRY_RUN:-0}" = 1 ] || ! kubectl -n "$ns" get secret netcorenoc-db-app-role >/dev/null 2>&1; then
    (umask 077 && sys::random 24 32 >"$work/app")
    sys::run kubectl -n "$ns" create secret generic netcorenoc-db-app-role --type=kubernetes.io/basic-auth \
      --from-literal=username=netcorenoc_app --from-file=password="$work/app"
    sys::run kubectl -n "$ns" label secret netcorenoc-db-app-role cnpg.io/reload=true
  fi
  if [ "${CFG[backup]}" = s3 ] && k8s::_fresh netcorenoc-backup-s3 s3_secret_file; then
    backup::keys "$work"
    sys::run kubectl -n "$ns" create secret generic netcorenoc-backup-s3 \
      --from-file=ACCESS_KEY_ID="$work/s3_access_key_id" --from-file=ACCESS_SECRET_KEY="$work/s3_secret_access_key"
  fi
  if [ "${CFG[exposure]}" = cloudflare ] && k8s::_fresh cloudflare-api-token cf_api_token_file cert-manager; then
    ui::hint "Cloudflare: My Profile → API Tokens → Create → \"Edit zone DNS\" for the console's zone."
    ui::secret cf_api_token_file "The Cloudflare API token" "$work/cf"
    sys::run kubectl -n cert-manager create secret generic cloudflare-api-token --from-file=api-token="$work/cf"
  fi
  rm -rf "$work"
}

# ADR #577: a cluster with one CoreDNS (k3s, k3d and minikube start with one; kubeadm and the clouds
# with two or more) loses every name with the node that runs it. The appliance keeps the address of
# the database it already knew; a pod that starts then knows none. This cluster is not the
# installer's own (k3s::_dns scales that one), so it is asked, as with the label above.
k8s::_dns() {
  local have
  have=$(kubectl -n kube-system get deployment coredns -o jsonpath='{.spec.replicas}' 2>/dev/null || true)
  [ "$have" = 1 ] || return 0
  ui::warn "one CoreDNS serves this whole cluster: with the node it runs on goes every name, and a pod
         that starts then does not find the database. Two, on two nodes (docs/install.md#two-nodes):
         kubectl -n kube-system scale deployment/coredns --replicas=2"
  if ui::confirm_no "Run two now?"; then
    sys::run kubectl -n kube-system scale deployment/coredns --replicas=2
  fi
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
  k8s::_shape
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
  # Said under the chart's own step, which ui::die then marks failed (a step of its own here showed
  # the chart's as done; ADR #555).
  ui::say "  What did not come up:"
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
