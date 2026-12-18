# shellcheck shell=bash
# What the installer installs, pinned (ADR #547): the versions the lab and CI were tested with
# (deploy/helm/lab/README.md). Raise them together, after the lab passes again.

K3S_VERSION="v1.37.4+k3s1"
HELM_VERSION="v4.3.3"
ENVOY_GATEWAY_VERSION="v1.9.0"
CERT_MANAGER_VERSION="v1.21.3"
CNPG_VERSION="1.31.0"
BARMAN_PLUGIN_VERSION="v0.16.0"
# Compose options' images (Docker Hub), pinned by tag and by the multi-arch index digest, so a
# re-pushed tag cannot change what runs (checked 2026-12-18 with `docker buildx imagetools inspect`).
CLOUDFLARED_IMAGE="cloudflare/cloudflared:2026.12.2@sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4"
AWS_CLI_IMAGE="amazon/aws-cli:2.44.3@sha256:d65adaae3d922167c7e726bc66049180e199db21b69fe73677d4a1c134064ee6"

# Where each comes from: the projects' own release assets, over HTTPS.
K3S_SCRIPT_URL="https://get.k3s.io"
HELM_URL="https://get.helm.sh/helm-${HELM_VERSION}-linux-ARCH.tar.gz"
ENVOY_GATEWAY_URL="https://github.com/envoyproxy/gateway/releases/download/${ENVOY_GATEWAY_VERSION}/install.yaml"
CERT_MANAGER_URL="https://github.com/cert-manager/cert-manager/releases/download/${CERT_MANAGER_VERSION}/cert-manager.yaml"
CNPG_URL="https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v${CNPG_VERSION}/cnpg-${CNPG_VERSION}.yaml"
BARMAN_PLUGIN_URL="https://github.com/cloudnative-pg/plugin-barman-cloud/releases/download/${BARMAN_PLUGIN_VERSION}/manifest.yaml"
