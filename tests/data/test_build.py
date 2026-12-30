import csv
import hashlib
import json

import polars as pl
import pytest
from archives import archive

from triage.data import build

WORDS = "bank loan card fee account payment letter phone agent refund charge report dispute branch money".split()


def complaint(n, day):
    """A complaint whose words depend on its number, so no two are copies."""
    seed = hashlib.sha256(str(n).encode()).digest() * 2
    text = " ".join(WORDS[b % len(WORDS)] for b in seed)
    product = ["Mortgage", "Student loan", "Debt collection"][n % 3]
    return [day, product, "", "An issue", "", text, "A Bank", str(n)]


@pytest.fixture
def folders(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    early = [complaint(n, f"20{19 + n % 3}-0{1 + n % 9}-11") for n in range(1, 700)]
    late = [complaint(n, f"202{2 + n % 4}-0{1 + n % 9}-11") for n in range(700, 1_400)]
    archive(raw / "CCDB_Export_2_early.zip", *early, ["2020-02-02", "Mortgage", "", "", "", "", "A Bank", "5000"])
    archive(raw / "CCDB_Export_10_late.zip", *late)
    return raw, tmp_path


def run(raw, out):
    build.tables(raw, out / "complaints", workers=1)
    build.sets(out / "complaints", out / "sets", out / "gold.csv", out / "data.json")
    return out


def test_the_sets_hold_text_and_never_mix_training_with_testing(folders):
    raw, tmp = folders
    out = run(raw, tmp / "one")

    sets = {name: pl.read_parquet(out / "sets" / f"{name}.parquet") for name in ("pool", "held_out", "gold", "replay")}
    assert all(len(s) for s in sets.values())
    assert all(s["text"].str.len_chars().min() > 0 for s in sets.values())
    tested = set(sets["held_out"]["group"]) | set(sets["gold"]["group"])
    assert not tested & set(sets["pool"]["group"])


def test_the_report_adds_up(folders):
    raw, tmp = folders
    report = json.loads((run(raw, tmp / "one") / "data.json").read_text())

    assert report["rows"] == 1_400
    assert report["with_text"] == 1_399
    assert [f["name"] for f in report["files"]] == ["CCDB_Export_2_early.zip", "CCDB_Export_10_late.zip"]
    assert sum(sum(y.values()) for y in report["products_by_year"].values()) == 1_399


def test_the_gold_file_has_ids_and_no_text(folders):
    raw, tmp = folders
    with (run(raw, tmp / "one") / "gold.csv").open() as file:
        rows = list(csv.DictReader(file))

    assert rows and set(rows[0]) == {"id", "received"}


def test_two_builds_are_the_same_to_the_byte(folders):
    raw, tmp = folders
    one, two = run(raw, tmp / "one"), run(raw, tmp / "two")

    files = sorted(p.relative_to(one) for p in one.rglob("*") if p.is_file())
    assert files
    for file in files:
        assert (one / file).read_bytes() == (two / file).read_bytes(), file


def test_a_complaint_listed_in_two_files_stops_the_build(folders):
    raw, tmp = folders
    archive(raw / "CCDB_Export_11_again.zip", complaint(5, "2021-01-01"))

    with pytest.raises(ValueError, match="more than one file"):
        run(raw, tmp / "one")


def test_every_month_has_its_real_count_of_each_product(folders):
    raw, tmp = folders
    monthly = pl.read_parquet(run(raw, tmp / "one") / "sets" / "monthly.parquet")

    assert monthly["count"].sum() == 1_399
    assert monthly["month"].dt.day().unique().to_list() == [1]
    assert not monthly.select("month", "product").is_duplicated().any()


def test_a_file_does_not_depend_on_how_many_cores_built_the_table(tmp_path):
    table = pl.DataFrame({"id": range(156_000), "text": [f"letter {n % 700}" for n in range(156_000)]})
    # Polars leaves a table in as many pieces as it had threads.
    pieces = pl.concat([table[:140_000], table[140_000:]], rechunk=False)
    assert pieces.n_chunks() == 2

    build.save(table, tmp_path / "one.parquet")
    build.save(pieces, tmp_path / "two.parquet")

    assert (tmp_path / "one.parquet").read_bytes() == (tmp_path / "two.parquet").read_bytes()
    assert pl.read_parquet(tmp_path / "two.parquet").equals(table)
