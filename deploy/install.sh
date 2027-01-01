#!/usr/bin/env bash
# Installs what the canary needs on the current cluster. Every version is fixed. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

rollouts=v1.11.0
rollouts_sha256=8ba1b15e22b4d1a38b12893af295fa803a925ac456aac8dda97f7149fdddcffc
traefik_chart=43.4.0

file=$(mktemp)
curl -fsSL --retry 3 -o "$file" "https://github.com/argoproj/argo-rollouts/releases/download/$rollouts/install.yaml"
echo "$rollouts_sha256  $file" | sha256sum --check --quiet

for namespace in argo-rollouts triage; do
  kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
done
kubectl apply --server-side -n argo-rollouts -f "$file"
helm upgrade --install traefik oci://ghcr.io/traefik/helm/traefik --version "$traefik_chart" \
  --namespace traefik --create-namespace \
  --set service.spec.type=ClusterIP --set global.checkNewVersion=false --wait --timeout 3m
kubectl -n triage create configmap dashboard --from-file=cluster/dashboard.json --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f cluster/route.yaml -f cluster/checks.yaml -f cluster/prometheus.yaml -f cluster/grafana.yaml
kubectl -n argo-rollouts rollout status deployment/argo-rollouts --timeout=180s
kubectl -n triage rollout status deployment/prometheus --timeout=180s
kubectl -n triage rollout status deployment/grafana --timeout=180s
