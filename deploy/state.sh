#!/usr/bin/env bash
# Prints what is needed to find out why a run failed.
kubectl get pods -A -o wide
kubectl -n triage get rollout,analysisruns,traefikservice -o yaml | head -c 60000
kubectl -n triage get events --sort-by=.lastTimestamp | tail -40
kubectl -n triage logs -l app=triage --tail=30 --prefix
kubectl -n triage logs -l app=sender --tail=30
kubectl -n triage logs deployment/grafana --tail=30
kubectl -n argo-rollouts logs deployment/argo-rollouts --tail=60
exit 0
