from datetime import date

import pytest
from archives import archive

from triage.data.archive import read
from triage.data.products import UnknownProduct


def row(text="They charged me twice.\nTwice!", product="Mortgage", id="7"):
    return ["2021-03-04", product, "FHA mortgage", "Trouble during payment process", "", text, "A Bank", id]


def test_a_complaint_is_read_with_its_stable_product(tmp_path):
    table, count = read(archive(tmp_path / "a.zip", row()))

    assert table.to_dicts() == [
        {
            "id": 7,
            "received": date(2021, 3, 4),
            "product": "mortgage",
            "issue": "Trouble during payment process",
            "text": "They charged me twice.\nTwice!",
        }
    ]
    assert count == {"rows": 1, "with_text": 1}


def test_complaints_without_text_are_counted_and_left_out(tmp_path):
    table, count = read(archive(tmp_path / "a.zip", row(text=""), row(text="  \n"), row(id="8")))

    assert table["id"].to_list() == [8]
    assert count == {"rows": 3, "with_text": 1}


def test_an_unknown_product_stops_the_build_even_without_text(tmp_path):
    with pytest.raises(UnknownProduct):
        read(archive(tmp_path / "a.zip", row(text="", product="Pet insurance")))


def test_a_renamed_issue_is_read_under_its_new_name(tmp_path):
    old = row()
    old[3] = "Problem with a credit reporting company's investigation into an existing problem"

    table, _ = read(archive(tmp_path / "a.zip", old))

    assert table["issue"].to_list() == ["Problem with a company's investigation into an existing problem"]
