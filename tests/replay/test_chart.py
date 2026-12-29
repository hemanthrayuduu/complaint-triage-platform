from xml.etree import ElementTree

import pytest

from triage.replay.chart import every_january, quality_chart


def model(name, until, scores):
    return {"name": name, "until": until, "held_out": [{"start": s, "macro_f1": f} for s, f in scores.items()]}


RESULTS = [
    model("never retrained", "2022-01-01", {"2022-01-01": 0.76, "2023-01-01": 0.74, "2024-01-01": 0.73, "2026-01-01": 0.5}),
    model("retrained January 2023", "2023-01-01", {"2023-01-01": 0.77, "2024-01-01": 0.75}),
    model("retrained January 2024", "2024-01-01", {"2024-01-01": 0.78}),
    model("retrained April 2025", "2025-04-01", {"2025-04-01": 0.79}),
]  # fmt: skip


def test_each_year_is_scored_by_the_model_retrained_that_january():
    assert every_january(RESULTS) == {"2022-01-01": 0.76, "2023-01-01": 0.77, "2024-01-01": 0.78}


def test_the_chart_is_valid_svg_with_both_lines_named_at_their_ends():
    svg = quality_chart(RESULTS)
    text = " ".join(ElementTree.fromstring(svg).itertext())

    assert svg.count("<polyline") == 2
    assert "Never retrained 0.73" in " ".join(text.split())
    assert "Retrained every January 0.78" in " ".join(text.split())


def test_2026_is_left_out_because_cfpb_changed_what_it_published():
    assert "2026" not in quality_chart(RESULTS)


def test_no_results_is_an_error_and_not_an_empty_picture():
    with pytest.raises(ValueError, match="offline"):
        quality_chart([])
