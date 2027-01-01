#!/usr/bin/env bash
# Tells GitHub which identity to use, after `terraform apply` in this folder. Needs gh, az and ARM_SUBSCRIPTION_ID.
# The ids are not passwords, they are stored as secrets only to keep them out of the public logs.
set -euo pipefail
cd "$(dirname "$0")"

repository=hemanthrayuduu/complaint-triage-platform
owner=$(gh api "repos/$repository" --jq .owner.id)

# Runs that cost money wait for the owner. Cleaning up never waits.
gh api --silent -X PUT "repos/$repository/environments/azure" --input - <<< "{\"reviewers\": [{\"type\": \"User\", \"id\": $owner}]}"
gh api --silent -X PUT "repos/$repository/environments/azure-cleanup"

gh secret set AZURE_CLIENT_ID --repo "$repository" --body "$(terraform output -raw client_id)"
gh secret set AZURE_TENANT_ID --repo "$repository" --body "$(az account show --subscription "$ARM_SUBSCRIPTION_ID" --query tenantId -o tsv)"
gh secret set AZURE_SUBSCRIPTION_ID --repo "$repository" --body "$ARM_SUBSCRIPTION_ID"
