import pytest

from triage.model.risk import reasons


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I am a victim of identity theft and these accounts are not mine", "fraud"),
        ("Someone opened an account in my name without my permission", "fraud"),
        ("I was scammed and they stole {$400.00} from me", "fraud"),
        ("I have hired an attorney and will take them to court", "legal"),
        ("I was served with a summons last week", "legal"),
        ("I will be filing a lawsuit against this bank", "legal"),
        ("We are about to lose our home, the foreclosure sale is Monday", "hardship"),
        ("I can't afford food or my medication this month", "hardship"),
        ("My husband passed away and I lost my job", "hardship"),
        ("They repossessed my car while I was at work", "hardship"),
        ("My elderly mother was pressured into this loan", "person at risk"),
        ("He threatened to hurt me if I did not pay", "person at risk"),
        ("I am thinking about suicide because of these calls", "person at risk"),
    ],
)
def test_each_kind_of_risk_is_found(text, expected):
    assert expected in reasons(text)


@pytest.mark.parametrize(
    "text",
    [
        "Under 15 U.S.C. 1681 you must investigate this within 30 days",
        "This account violates the Fair Credit Reporting Act, a federal law",
        "The late fee was charged twice and nobody answers the phone",
        "I live on Court Street and the branch is closed",
        "My attorney general's office suggested this website",
    ],
)
def test_quoting_a_law_or_an_everyday_problem_is_not_a_risk(text):
    assert reasons(text) == []


def test_all_reasons_are_given():
    assert reasons("My identity was stolen and I hired a lawyer") == ["fraud", "legal"]


def test_capitals_and_line_breaks_do_not_hide_it():
    assert reasons("I AM A VICTIM OF\nIDENTITY   THEFT") == ["fraud"]
