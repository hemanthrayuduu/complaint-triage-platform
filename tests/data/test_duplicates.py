from triage.data.duplicates import fingerprint, group, words

LETTER = (
    "I am writing to dispute inaccurate information on my credit report. The accounts listed below do not belong to me "
    "and I never gave permission for them to be opened. Under the Fair Credit Reporting Act you must investigate this "
    "within thirty days and remove anything that you cannot verify. Please send me the results in writing"
)
MORTGAGE = (
    "My mortgage servicer lost three payments that I sent by check and then charged late fees on each of them. I have "
    "the cleared checks from my bank and nobody at the servicer will look at them or call me back about the escrow"
)


def groups(*texts):
    return list(group(range(len(texts)), [fingerprint(t) for t in texts]))


def test_masks_numbers_and_punctuation_do_not_count_as_words():
    assert words("On XX/XX/2021, XXXX charged me $1,200.00!") == ["on", "charged", "me"]


def test_the_same_letter_with_other_details_is_one_group():
    first = f"{LETTER}. Account XXXX, $120.00"
    second = f"{LETTER}. Account 5521 for {{$98.00}}"

    assert groups(first, second) == [0, 0]


def test_a_letter_with_a_new_opening_is_still_the_same_group():
    changed = f"Hello, my name is Pat and I live in Ohio. {LETTER}"

    assert groups(LETTER, changed) == [0, 0]


def test_the_same_opening_is_enough():
    opening = " ".join(LETTER.split()[:25])

    assert groups(f"{opening} {MORTGAGE}", f"{opening} and that is all I have to say") == [0, 0]


def test_different_complaints_stay_apart():
    assert groups(LETTER, MORTGAGE) == [0, 1]


def test_short_texts_match_only_when_they_are_the_same():
    assert groups("They stole my money", "They stole my car", "they stole my MONEY!!") == [0, 1, 0]


def test_a_group_is_named_after_its_lowest_id_whatever_the_order():
    prints = [fingerprint(LETTER), fingerprint(MORTGAGE), fingerprint(LETTER)]

    assert list(group([90, 20, 10], prints)) == [10, 20, 10]


def test_texts_with_no_words_left_are_not_lumped_together():
    assert groups("XXXX XXXX", "$100.00") == [0, 1]
