#!/usr/bin/env bash
# Builds the images and hands them to the kind cluster "triage": images.sh TRAFFIC_FOLDER MODEL...
set -euo pipefail
cd "$(dirname "$0")/.."

traffic=$1
shift
docker build -q -t triage:test -f deploy/Dockerfile .
docker build -q -t triage-traffic:test -f deploy/files.Dockerfile "$traffic"
images=(triage:test triage-traffic:test)
for model in "$@"; do
  docker build -q -t "triage-model:$model" -f deploy/files.Dockerfile "models/$model"
  images+=("triage-model:$model")
done
kind load docker-image --name triage "${images[@]}"
