"""The server behind the labeling page. It runs on your own computer and is never deployed."""

from pathlib import Path

import polars as pl
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from triage.data.split import order
from triage.labels.store import Label, Labels

BLIND = 50
WANTED = 200  # The order is random, so the first ones are a fair part of all 500.


class Given(BaseModel):
    id: int
    product: str | None
    risky: bool


def create_app(gold: Path, labels: Path, suggestions: Path, web: Path | None = None, wanted: int = WANTED) -> FastAPI:
    """The first 50 come without a suggestion, so that they can show how often the person and the AI agree."""
    table = pl.read_parquet(gold, columns=["id", "received", "text"])
    queue = table.sort(order(table["id"], "labels")).head(wanted).to_dicts()
    blind = {c["id"] for c in queue[:BLIND]}
    known = {c["id"] for c in queue}
    store, suggested, given = Labels(labels), Labels(suggestions).all(), []
    app = FastAPI(title="Label complaints")

    def state() -> dict:
        done = store.all()
        left = [c for c in queue if c["id"] not in done]
        ready = [c for c in left if c["id"] in blind or c["id"] in suggested]
        complaint = None
        if ready:
            complaint = {**ready[0], "blind": ready[0]["id"] in blind, "suggestion": None}
            if not complaint["blind"]:
                ai = suggested[complaint["id"]]
                complaint["suggestion"] = {"product": ai.product, "risky": ai.risky}
        return {
            "done": len(queue) - len(left),
            "total": len(queue),
            "blind": BLIND,
            "waiting_for_suggestions": bool(left) and not ready,
            "complaint": complaint,
        }

    @app.get("/api/labels/next")
    def next_one() -> dict:
        return state()

    @app.post("/api/labels")
    def put(answer: Given) -> dict:
        if answer.id not in known:
            raise HTTPException(422, "That complaint is not in the set.")
        try:
            store.put(Label(answer.id, answer.product, answer.risky, blind=answer.id in blind))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        given.append(answer.id)
        return state()

    @app.post("/api/labels/undo")
    def undo() -> dict:
        if given:
            store.remove(given.pop())
        return state()

    if web:
        app.mount("/", StaticFiles(directory=web, html=True))
    return app
