import pytest

from triage.model.risk import reasons


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I am a victim of identity theft and these accounts are not mine", "fraud"),
        ("Someone opened an account in my name without my permission", "fraud"),
        ("I was scammed and they stole {$400.00} from me", "fraud"),
        ("There is a fraudulent charge on my statement", "fraud"),
        ("I reported the fraud to the bank the same day", "fraud"),
        ("These are unauthorized withdrawals", "fraud"),
        ("I did not authorize this payment", "fraud"),
        ("I didn't make these purchases", "fraud"),
        ("These accounts are not mine", "fraud"),
        ("This is not my account, please remove it", "fraud"),
        ("I have not opened an account with them", "fraud"),
        ("Someone is using my social security number", "fraud"),
        ("Somebody got hold of my card and used it", "fraud"),
        ("I have hired an attorney and will take them to court", "legal"),
        ("I was served with a summons last week", "legal"),
        ("I will be filing a lawsuit against this bank", "legal"),
        ("We are about to lose our home, the foreclosure sale is Monday", "hardship"),
        ("I can't afford food or my medication this month", "hardship"),
        ("My husband passed away and I lost my job", "hardship"),
        ("They repossessed my car while I was at work", "hardship"),
        ("I was in the hospital when the payment was due", "hardship"),
        ("These calls are about to cost me my job", "hardship"),
        ("I have no money to live on, I need it to survive", "hardship"),
        ("My elderly mother was pressured into this loan", "person at risk"),
        ("The collector calls every day and has threatened me", "person at risk"),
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
        "They changed my due date and did not make a note of it",
        "Someone at the branch gave me the wrong form",
        "This is not my first complaint about the late fee",
    ],
)
def test_quoting_a_law_or_an_everyday_problem_is_not_a_risk(text):
    assert reasons(text) == []


def test_all_reasons_are_given():
    assert reasons("My identity was stolen and I hired a lawyer") == ["fraud", "legal"]


def test_capitals_and_line_breaks_do_not_hide_it():
    assert reasons("I AM A VICTIM OF\nIDENTITY   THEFT") == ["fraud"]
