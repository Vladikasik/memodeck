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


def test_multiple_choice_rejects_out_of_range_answer_index():
    with pytest.raises(ValueError):
        MultipleChoiceCard("Q?", ["only one"], 1)
    with pytest.raises(ValueError):
        MultipleChoiceCard("Q?", ["a", "b"], 5)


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


def test_cards_with_different_ids_are_not_equal():
    assert BasicCard("f", "b") != BasicCard("f", "b")
