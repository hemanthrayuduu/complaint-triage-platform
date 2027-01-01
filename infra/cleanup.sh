#!/usr/bin/env bash
# Removes everything that a run created in Azure, and fails if anything is left. Deleting the cluster also deletes its
# virtual machine, disk and network. By hand: az login, then az account set --subscription ..., then this script.
set -uo pipefail

for attempt in {1..10}; do
  if left=$(az resource list --resource-group triage-demo --query '[].id' --output tsv); then
    if [ -z "$left" ]; then
      echo "Nothing is left in triage-demo."
      exit 0
    fi
    echo "Attempt $attempt removes:"
    echo "$left"
    # shellcheck disable=SC2086 # One word per resource.
    az resource delete --ids $left && continue
  fi
  sleep "${WAIT:-60}" # Azure refuses while the cluster is still being created.
done
echo "::error::Something may still be in triage-demo and cost money. Look at it in the Azure portal." >&2
exit 1
