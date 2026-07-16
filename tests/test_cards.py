"""Tests for the card class hierarchy: polymorphism, scheduling, serialization."""
from datetime import datetime, timedelta

import pytest

from memodeck.cards import BasicCard, Card, ClozeCard, MultipleChoiceCard

NOW = datetime(2026, 7, 16, 12, 0)


# --- polymorphic behaviour: each card type asks and checks differently ---

def test_basic_card_question_is_the_front():
    card = BasicCard("Capital of France?", "Paris")
    assert card.question == "Capital of France?"
    assert card.answer == "Paris"


def test_basic_card_check_ignores_case_and_surrounding_whitespace():
    card = BasicCard("Capital of France?", "Paris")
    assert card.check("  paris ")
    assert not card.check("London")


def test_cloze_card_masks_the_blank_in_its_question():
    card = ClozeCard("The mitochondria is the {{powerhouse}} of the cell.")
    assert card.question == "The mitochondria is the ____ of the cell."
    assert card.answer == "powerhouse"
    assert card.check("Powerhouse")
    assert not card.check("brain")


@pytest.mark.parametrize("text", [
    "no blank at all",
    "two {{first}} blanks {{second}}",
])
def test_cloze_card_requires_exactly_one_blank(text):
    with pytest.raises(ValueError):
        ClozeCard(text)


def test_multiple_choice_question_lists_lettered_choices():
    card = MultipleChoiceCard("Largest planet?", ["Mars", "Jupiter", "Venus"], 1)
    assert "Largest planet?" in card.question
    assert "a) Mars" in card.question
    assert "b) Jupiter" in card.question
    assert card.answer == "Jupiter"


def test_multiple_choice_check_accepts_letter_or_full_text():
    card = MultipleChoiceCard("Largest planet?", ["Mars", "Jupiter", "Venus"], 1)
    assert card.check("b")
    assert card.check("B")
    assert card.check("jupiter")
    assert not card.check("a")
    assert not card.check("Mars")


def test_multiple_choice_needs_two_to_twenty_six_choices():
    with pytest.raises(ValueError):
        MultipleChoiceCard("Q?", ["only one"], 0)
    with pytest.raises(ValueError):
        MultipleChoiceCard("Q?", [str(i) for i in range(27)], 0)


@pytest.mark.parametrize("index", [5, -1])
def test_multiple_choice_rejects_out_of_range_answer_index(index):
    with pytest.raises(ValueError):
        MultipleChoiceCard("Q?", ["a", "b"], index)


@pytest.mark.parametrize("make_card", [
    lambda: BasicCard("", "back"),
    lambda: BasicCard("front", "  "),
    lambda: ClozeCard("a {{ }} b"),
    lambda: MultipleChoiceCard("  ", ["a", "b"], 0),
    lambda: MultipleChoiceCard("q", ["a", " "], 0),
])
def test_cards_reject_empty_text(make_card):
    with pytest.raises(ValueError):
        make_card()


def test_cards_share_one_interface():
    cards: list[Card] = [
        BasicCard("f", "b"),
        ClozeCard("a {{b}} c"),
        MultipleChoiceCard("q", ["x", "y"], 0),
    ]
    for card in cards:  # the study loop only ever needs these three members
        assert isinstance(card.question, str)
        assert isinstance(card.answer, str)
        assert isinstance(card.check("anything"), bool)


# --- Leitner scheduling (shared behaviour on the base class) ---

def test_new_card_starts_in_box_one_and_is_due():
    card = BasicCard("f", "b")
    assert card.box == 1
    assert card.is_due()


def test_correct_review_promotes_the_card_and_defers_it():
    card = BasicCard("f", "b")
    card.record_review(correct=True, now=NOW)
    assert card.box == 2
    assert not card.is_due(now=NOW)
    assert card.is_due(now=NOW + timedelta(days=1))


def test_wrong_review_sends_the_card_back_to_box_one_due_now():
    card = BasicCard("f", "b")
    card.record_review(correct=True, now=NOW)
    card.record_review(correct=False, now=NOW)
    assert card.box == 1
    assert card.is_due(now=NOW)


def test_box_is_capped_at_three():
    card = BasicCard("f", "b")
    for _ in range(5):
        card.record_review(correct=True, now=NOW)
    assert card.box == 3
    assert card.is_due(now=NOW + timedelta(days=3))


# --- serialization: dict round-trips and polymorphic reconstruction ---

@pytest.mark.parametrize("card", [
    BasicCard("front", "back"),
    ClozeCard("x {{y}} z"),
    MultipleChoiceCard("q", ["a", "b", "c"], 2),
])
def test_to_dict_from_dict_round_trip_preserves_everything(card):
    card.record_review(correct=True, now=NOW)
    clone = Card.from_dict(card.to_dict())
    assert type(clone) is type(card)
    assert clone == card
    assert clone.box == card.box


def test_from_dict_rejects_unknown_card_type():
    with pytest.raises(ValueError):
        Card.from_dict({"type": "hologram", "id": "x"})


def test_from_dict_rejects_unexpected_fields():
    data = BasicCard("f", "b").to_dict() | {"note": "hand-edited"}
    with pytest.raises(ValueError):
        Card.from_dict(data)


def test_from_dict_rejects_a_non_numeric_box():
    data = BasicCard("f", "b").to_dict() | {"box": "not-a-number"}
    with pytest.raises(ValueError):
        Card.from_dict(data)


def test_from_dict_normalizes_timezone_aware_due_at():
    # other tools emit "+00:00" ISO stamps; they must not poison comparisons
    data = BasicCard("f", "b").to_dict() | {"due_at": "2026-07-16T12:00:00+00:00"}
    clone = Card.from_dict(data)
    assert clone.is_due(now=datetime(2100, 1, 1))


def test_to_dict_gives_a_snapshot_not_a_window():
    card = MultipleChoiceCard("q", ["a", "b"], 0)
    card.to_dict()["choices"].append("EVIL")
    assert "EVIL" not in card.question


def test_cards_with_different_ids_are_not_equal():
    assert BasicCard("f", "b") != BasicCard("f", "b")
