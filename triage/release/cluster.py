"""What the release tools need from Kubernetes, asked through kubectl."""

import json
import subprocess
from urllib.parse import quote

NAMESPACE = "triage"


class Cluster:
    def live(self) -> str | None:
        """The release that the live service answers with, or None before the first one."""
        if not self._kubectl("get", "rollout", "triage", "--ignore-not-found", "-o", "name"):
            return None
        return json.loads(self._service("triage-live:80", "ready"))["release"]

    def apply(self, manifest: dict) -> None:
        self._kubectl("apply", "-f", "-", given=json.dumps(manifest))

    def rollout(self) -> dict:
        return json.loads(self._kubectl("get", "rollout", "triage", "-o", "json"))

    def analysis_runs(self, pod_hash: str) -> list[dict]:
        label = f"rollouts-pod-template-hash={pod_hash}"
        return json.loads(self._kubectl("get", "analysisruns", "-l", label, "-o", "json"))["items"]

    def answered(self, release: str) -> float:
        """How many complaints a release has answered, by the sender's count."""
        query = quote(f'sum(triage_sent_total{{release="{release}"}})')
        found = json.loads(self._service("prometheus:9090", f"api/v1/query?query={query}"))["data"]["result"]
        return float(found[0]["value"][1]) if found else 0.0

    def _service(self, service: str, path: str) -> str:
        return self._kubectl("get", "--raw", f"/api/v1/namespaces/{NAMESPACE}/services/{service}/proxy/{path}")

    def _kubectl(self, *arguments: str, given: str | None = None) -> str:
        command = ["kubectl", "-n", NAMESPACE, *arguments] if "--raw" not in arguments else ["kubectl", *arguments]
        done = subprocess.run(command, input=given, capture_output=True, text=True, timeout=60)
        if done.returncode:
            raise RuntimeError(f"{' '.join(command[:6])} failed: {done.stderr.strip()}")
        return done.stdout
