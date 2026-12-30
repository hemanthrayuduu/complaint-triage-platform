import pytest

from triage.data.products import PRODUCTS, UnknownProduct, stable, stable_issue


@pytest.mark.parametrize(
    ("product", "sub_product", "expected"),
    [
        ("Credit reporting, credit repair services, or other personal consumer reports", "Credit reporting", "credit_reporting"),
        ("Credit reporting or other personal consumer reports", "Credit reporting", "credit_reporting"),
        ("Credit card or prepaid card", "Store credit card", "card"),
        ("Credit card", "Store credit card", "card"),
        ("Prepaid card", "Gift card", "card"),
        ("Payday loan, title loan, or personal loan", "Payday loan", "personal_loan"),
        ("Payday loan, title loan, personal loan, or advance loan", "Earned wage access", "personal_loan"),
        ("Mortgage", "FHA mortgage", "mortgage"),
    ],
)  # fmt: skip
def test_old_and_new_names_give_the_same_product(product, sub_product, expected):
    assert stable(product, sub_product) == expected


@pytest.mark.parametrize(
    ("sub_product", "expected"),
    [
        ("Credit repair services", "credit_reporting"),
        ("Debt settlement", "money_transfer"),
        ("Mortgage modification or foreclosure avoidance", "mortgage"),
        ("Student loan debt relief", "student_loan"),
    ],
)
def test_the_product_added_in_2023_goes_back_to_where_its_parts_were(sub_product, expected):
    assert stable("Debt or credit management", sub_product) == expected


@pytest.mark.parametrize("names", [("Pet insurance", ""), ("Debt or credit management", "Something new")])
def test_a_name_nobody_mapped_stops_the_build(names):
    with pytest.raises(UnknownProduct, match=names[1] or names[0]):
        stable(*names)


def test_there_are_nine_products():
    assert len(PRODUCTS) == len(set(PRODUCTS)) == 9


def test_an_issue_that_was_only_renamed_keeps_one_name():
    old = "Problem with a credit reporting company's investigation into an existing problem"
    new = "Problem with a company's investigation into an existing problem"

    assert stable_issue(old) == stable_issue(new) == new
    assert stable_issue("Repossession") == "Repossession"
