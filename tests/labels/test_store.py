import pytest

from triage.labels.store import Label, Labels, agreement


def label(id, product="card", risky=False, blind=False):
    return Label(id=id, product=product, risky=risky, blind=blind)


def test_a_label_is_on_disk_as_soon_as_it_is_given(tmp_path):
    Labels(tmp_path / "labels.csv").put(label(7, "mortgage", True))

    assert Labels(tmp_path / "labels.csv").all() == {7: label(7, "mortgage", True)}


def test_the_last_answer_counts(tmp_path):
    labels = Labels(tmp_path / "labels.csv")
    labels.put(label(7, "card"))
    labels.put(label(7, "mortgage"))

    assert Labels(tmp_path / "labels.csv").all() == {7: label(7, "mortgage")}


def test_a_label_can_be_taken_back(tmp_path):
    labels = Labels(tmp_path / "labels.csv")
    labels.put(label(7))
    labels.remove(7)

    assert Labels(tmp_path / "labels.csv").all() == {}


def test_a_complaint_with_no_clear_product_is_kept_as_such(tmp_path):
    Labels(tmp_path / "labels.csv").put(label(7, product=None))

    assert Labels(tmp_path / "labels.csv").all()[7].product is None


def test_an_unknown_product_is_refused(tmp_path):
    with pytest.raises(ValueError, match="pets"):
        Labels(tmp_path / "labels.csv").put(label(7, "pets"))


def test_the_file_is_in_id_order_so_changes_are_easy_to_read(tmp_path):
    labels = Labels(tmp_path / "labels.csv")
    for id in (30, 4, 100):
        labels.put(label(id))

    assert [line.split(",")[0] for line in (tmp_path / "labels.csv").read_text().split()] == ["id", "4", "30", "100"]


def test_agreement_only_counts_answers_given_without_a_suggestion():
    suggested = {n: label(n, "card") for n in range(1, 6)}
    given = {
        1: label(1, "card", blind=True),
        2: label(2, "mortgage", blind=True),
        3: label(3, "card", risky=True, blind=True),
        4: label(4, None, blind=True),
        5: label(5, "mortgage"),  # saw the suggestion
    }

    found = agreement(given, suggested)

    assert found == {"compared": 4, "same_product": 2, "same_risky": 3, "missed_risky": 1}
