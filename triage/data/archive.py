"""Reads one CFPB archive file without unpacking it."""

import csv
import io
import zipfile
from datetime import date
from pathlib import Path

import polars as pl

from triage.data.products import PRODUCTS, stable, stable_issue

SCHEMA = {
    "id": pl.Int64,
    "received": pl.Date,
    "product": pl.Enum(PRODUCTS),
    "issue": pl.String,
    "text": pl.String,
}
BATCH = 50_000
csv.field_size_limit(10_000_000)


def read(path: Path) -> tuple[pl.DataFrame, dict[str, int]]:
    """The complaints that have text, and how many rows there were with and without it."""
    rows, batch, tables = 0, [], []
    with zipfile.ZipFile(path) as archive:
        (name,) = archive.namelist()
        with io.TextIOWrapper(archive.open(name), encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                rows += 1
                product = stable(row["Product"], row["Sub-product"])
                text = row["Consumer complaint narrative"].strip()
                if not text:
                    continue
                received = date.fromisoformat(row["Date received"])
                batch.append((int(row["Complaint ID"]), received, product, stable_issue(row["Issue"]), text))
                if len(batch) == BATCH:
                    tables.append(_table(batch))
                    batch = []
    table = pl.concat([*tables, _table(batch)])
    return table, {"rows": rows, "with_text": len(table)}


def _table(rows: list[tuple]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=SCHEMA, orient="row")
