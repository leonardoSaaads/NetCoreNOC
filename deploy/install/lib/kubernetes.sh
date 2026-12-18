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
  return 0
}

k8s::_secrets() {
  local ns=${CFG[namespace]} work
  work=$(mktemp -d)
  chmod 700 "$work"
  # Written, then applied: a pipe into a printed command (--dry-run) could end its writer early.
  printf 'apiVersion: v1\nkind: Namespace\nmetadata:\n  name: %s\n' "$ns" |
    sys::write "${CFG[state]}/namespace.yaml" 0644
  sys::run kubectl apply -f "${CFG[state]}/namespace.yaml"
  sys::run kubectl label namespace "$ns" pod-security.kubernetes.io/enforce=restricted --overwrite
  if [ "${DRY_RUN:-0}" = 1 ] || ! kubectl -n "$ns" get secret netcorenoc-keys >/dev/null 2>&1; then
    # The two key files: what makes a restored database readable. Kept apart from it (runbook).
    (umask 077 && sys::random 32 44 >"$work/secret.key" && sys::random 32 44 >"$work/secrets.key")
    sys::run kubectl -n "$ns" create secret generic netcorenoc-keys \
      --from-file=secret.key="$work/secret.key" --from-file=secrets.key="$work/secrets.key"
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
  k8s::_values | sys::write "${CFG[state]}/values.yaml" 0644
  sys::run helm upgrade --install netcorenoc "${CFG[source]}/deploy/helm/netcorenoc" \
    -n "${CFG[namespace]}" -f "${CFG[state]}/values.yaml" --wait --timeout 20m
  k8s::_done
}

k8s::_done() {
  local ns=${CFG[namespace]}
  ui::step "Done"
  ui::say "  Console:  https://${CFG[hostname]}/"
  ui::say "  Sign in:  kubectl -n $ns logs -l netcorenoc-role=leader | grep -A3 'bootstrap admin'"
  ui::say "  Keys:     keep a copy apart from the cluster:"
  ui::say "            kubectl -n $ns get secret netcorenoc-keys -o yaml > netcorenoc-keys.yaml"
  if [ "${CFG[traps]}" = proxy ]; then
    ui::say "  Traps:    create a broker with intake \"proxy\" in the console, then on the host that"
    ui::say "            receives the traps:  sudo sh install.sh --mode proxy --server https://${CFG[hostname]}"
  else
    ui::say "  Traps:    kubectl -n $ns get svc netcorenoc-traps   (EXTERNAL-IP, UDP 162)"
  fi
  ui::say "  Values:   ${CFG[state]}/values.yaml (run the installer again to change them)"
}
