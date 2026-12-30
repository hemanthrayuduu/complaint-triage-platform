"""The service that answers complaints. One process serves one release."""

import logging
import time
from typing import Annotated

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, StringConstraints

from triage.model.decide import Model
from triage.serve.faults import plant

log = logging.getLogger(__name__)

# The canary checks how many answers take longer than 0.1 seconds, so that edge has to stay.
SECONDS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5)


class Complaint(BaseModel):
    id: int
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100_000)]


class Answer(BaseModel):
    id: int
    product: str
    issue: str
    confidence: float
    to_person: bool
    reasons: list[str]


def create_app(model: Model, release: str, threshold: float, fault: str | None = None) -> FastAPI:
    app = FastAPI(title="Complaint triage", version=release)
    registry = CollectorRegistry()
    requests = Counter("triage_requests", "Complaints received", ["release", "code"], registry=registry)
    seconds = Histogram("triage_seconds", "Time to answer", ["release"], buckets=SECONDS, registry=registry)
    decide = plant(fault, lambda text: model.decide([text], threshold)[0])

    @app.middleware("http")
    async def measure(request: Request, call_next) -> Response:
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # The complaint itself is never logged.
            log.exception("A request to %s failed", request.url.path)
            response = JSONResponse({"detail": "The service failed on this complaint."}, 500)
        response.headers["X-Release"] = release
        if request.url.path == "/decide":
            requests.labels(release, str(response.status_code)).inc()
            seconds.labels(release).observe(time.perf_counter() - start)
        return response

    @app.post("/decide")
    def answer(complaint: Complaint) -> Answer:
        decision = decide(complaint.text)
        return Answer(
            id=complaint.id,
            product=decision.product,
            issue=decision.issue,
            confidence=decision.confidence,
            to_person=decision.to_person,
            reasons=decision.reasons,
        )

    @app.get("/ready")
    def ready() -> dict:
        return {"release": release}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return app
