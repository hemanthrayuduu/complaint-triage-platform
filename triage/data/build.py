"""Builds every data set from the archive files. The same files always give the same bytes."""

import json
import re
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from triage.data import split
from triage.data.archive import read
from triage.data.duplicates import KEYS, fingerprint, group

_KEYS = [f"key_{n}" for n in range(KEYS)]
_LARGE = 20  # copies of one letter that make it a mass letter


def tables(raw: Path, out: Path, workers: int = 3) -> None:
    """One table for each archive file: the complaints with text, and the keys that find their copies."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        old.unlink()
    files = sorted(raw.glob("CCDB_Export_*.zip"), key=_number)
    if workers == 1:
        counts = [_table(file, out) for file in files]
    else:
        with ProcessPoolExecutor(workers) as pool:
            counts = list(pool.map(partial(_table, out=out), files))
    _write_json(out / "counts.json", counts)


def sets(complaints: Path, out: Path, gold_file: Path, report_file: Path) -> None:
    """The training pool, the two test sets and the replay."""
    index = pl.concat(
        pl.read_parquet(file, columns=["id", "received", "product", *_KEYS])
        for file in sorted(complaints.glob("*.parquet"))
    )
    if index["id"].n_unique() != len(index):
        raise ValueError("A complaint is in more than one file.")
    index = split.with_side(
        index.with_columns(group=group(index["id"], index.select(_KEYS).to_numpy()), letter=pl.col(_KEYS[0])).drop(
            _KEYS
        )
    )

    gold = split.gold(index)
    chosen = {
        "pool": split.pool(index),
        "gold": gold,
        "held_out": split.held_out(index, gold),
        "replay": split.replay(index),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, ids in chosen.items():
        save(_with_text(complaints, index.filter(pl.col("id").is_in(ids.implode()))), out / f"{name}.parquet")

    month = pl.col("received").dt.truncate("1mo").alias("month")
    monthly = index.group_by(month, "product").agg(pl.len().alias("count")).sort("month", "product")
    save(monthly, out / "monthly.parquet")
    gold_file.parent.mkdir(parents=True, exist_ok=True)
    index.filter(pl.col("id").is_in(gold.implode())).sort("id").select("id", "received").write_csv(gold_file)
    counts = json.loads((complaints / "counts.json").read_text())
    _write_json(report_file, _report(index, chosen, counts))


def _table(file: Path, out: Path) -> dict:
    table, count = read(file)
    prints = np.array([fingerprint(text) for text in table["text"]], dtype=np.uint64).reshape(-1, KEYS)
    table = table.hstack([pl.Series(name, prints[:, n]) for n, name in enumerate(_KEYS)])
    save(table.sort("id"), out / f"{_number(file):02}.parquet")
    return {"name": file.name, **count}


def save(table: pl.DataFrame, path: Path) -> None:
    """Writes the same bytes on every computer. By default the layout depends on the number of cores."""
    table.rechunk().write_parquet(path, row_group_size=50_000)


def _with_text(complaints: Path, chosen: pl.DataFrame) -> pl.DataFrame:
    """The chosen complaints with their text and issue, in id order. Reads one file at a time to save memory."""
    parts = []
    for file in sorted(complaints.glob("*.parquet")):
        found = pl.scan_parquet(file).select("id", "issue", "text").filter(pl.col("id").is_in(chosen["id"].implode()))
        parts.append(found.collect())
    return chosen.drop("letter").join(pl.concat(parts), on="id", how="inner", validate="1:1").sort("id")


def _report(index: pl.DataFrame, chosen: dict[str, pl.Series], counts: list[dict]) -> dict:
    sizes = index.group_by("group").len()
    copies = index.join(sizes, on="group").with_columns(year=pl.col("received").dt.year())
    mass = copies.group_by("year").agg((pl.col("len") >= _LARGE).mean().round(4).alias("share")).sort("year")
    by_year = index.group_by(pl.col("received").dt.year().alias("year"), "product").len().sort("year", "product")
    products: dict[str, dict[str, int]] = {}
    for year, product, count in by_year.iter_rows():
        products.setdefault(str(year), {})[product] = count
    return {
        "rows": sum(c["rows"] for c in counts),
        "with_text": len(index),
        "groups": len(sizes),
        "largest_group": sizes["len"].max(),
        "share_in_groups_of_20_or_more": {str(year): share for year, share in mass.iter_rows()},
        "sets": {name: len(ids) for name, ids in chosen.items()},
        "products_by_year": products,
        "files": counts,
    }


def _number(file: Path) -> int:
    return int(re.match(r"CCDB_Export_(\d+)_", file.name)[1])


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n")
