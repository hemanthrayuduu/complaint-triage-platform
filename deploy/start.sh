#!/usr/bin/env bash
# Turns an empty cluster into the running service: start.sh TRAFFIC_FOLDER RELEASES_FOLDER
# Puts the first release live and sends it complaints. REGISTRY works as in images.sh.
set -euo pipefail
cd "$(dirname "$0")/.."

traffic=$1
releases=("$2"/[0-9]*.yaml)
prefix=${REGISTRY:+$REGISTRY/}

# shellcheck disable=SC2046 # One word per model.
deploy/images.sh "$traffic" $(sed -n 's/^model: //p' "${releases[@]}" | sort -u)
deploy/install.sh
uv run --no-sync triage release try "${releases[0]}" --code "${prefix}triage:test" --models "${prefix}triage-model" --out first.json
sed -E "s#(image|reference): triage#\1: ${prefix}triage#" deploy/cluster/sender.yaml | kubectl apply -f -
kubectl -n triage rollout status deployment/sender --timeout=120s
