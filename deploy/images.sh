#!/usr/bin/env bash
# Builds the images: images.sh TRAFFIC_FOLDER MODEL...
# With REGISTRY set, they are pushed to that registry. Without it, they go straight into the kind cluster "triage".
set -euo pipefail
cd "$(dirname "$0")/.."

traffic=$1
shift
prefix=${REGISTRY:+$REGISTRY/}
images=()
build() {
  docker build -q -t "$prefix$1" -f "deploy/$2" "$3"
  images+=("$prefix$1")
}

build triage:test Dockerfile .
build triage-traffic:test files.Dockerfile "$traffic"
for model in "$@"; do
  build "triage-model:$model" files.Dockerfile "models/$model"
done

if [ -n "$prefix" ]; then
  for image in "${images[@]}"; do docker push -q "$image"; done
else
  kind load docker-image --name triage "${images[@]}"
fi
