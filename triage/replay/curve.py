"""How quality moves over time."""

from collections.abc import Sequence

import polars as pl

from triage.model.scores import f1_by_label


def by_period(table: pl.DataFrame, answers: Sequence[str], every: str) -> list[dict]:
    """F1 against the labels in `table` for each period, such as "1q" for a quarter."""
    scored = table.select("received", pl.col("product").cast(pl.String)).with_columns(
        answer=pl.Series(answers, dtype=pl.String), start=pl.col("received").dt.truncate(every)
    )
    found = []
    for (start,), rows in scored.sort("start").group_by("start", maintain_order=True):
        f1 = f1_by_label(rows["product"].to_list(), rows["answer"].to_list())
        found.append({"start": start.isoformat(), "count": len(rows), "macro_f1": sum(f1.values()) / len(f1), "f1": f1})
    return found
