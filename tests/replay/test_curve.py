from datetime import date

import polars as pl
import pytest

from triage.replay.curve import by_period


def test_each_period_is_scored_by_itself():
    table = pl.DataFrame(
        {
            "received": [date(2022, 1, 5), date(2022, 3, 31), date(2022, 4, 1), date(2022, 6, 1)],
            "product": ["card", "mortgage", "card", "mortgage"],
        }
    )

    found = by_period(table, ["card", "mortgage", "card", "card"], "1q")

    assert [(p["start"], p["count"]) for p in found] == [("2022-01-01", 2), ("2022-04-01", 2)]
    assert found[0]["macro_f1"] == 1
    assert found[1]["macro_f1"] == pytest.approx((2 / 3 + 0) / 2)
    assert found[1]["f1"] == {"card": pytest.approx(2 / 3), "mortgage": 0}
