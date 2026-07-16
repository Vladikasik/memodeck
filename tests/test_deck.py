"""Tests for the Deck container."""
from datetime import datetime, timedelta

import pytest

from memodeck.cards import BasicCard, ClozeCard
from memodeck.deck import Deck

NOW = datetime(2026, 7, 16, 12, 0)


def make_deck():
    return Deck("geo", [BasicCard("f1", "b1"), ClozeCard("a {{b}} c")])


def test_deck_behaves_like_a_collection():
    deck = make_deck()
    cards = list(deck)
    assert len(deck) == 2
    assert cards[0] in deck
    assert BasicCard("other", "card") not in deck


def test_adding_the_same_card_twice_raises():
    deck = make_deck()
    card = next(iter(deck))
    with pytest.raises(ValueError):
        deck.add(card)


def test_remove_by_id():
    deck = make_deck()
    card = next(iter(deck))
    deck.remove(card.id)
    assert len(deck) == 1
    assert card not in deck


def test_remove_unknown_id_raises():
    with pytest.raises(KeyError):
        make_deck().remove("no-such-id")


def test_due_returns_only_cards_whose_time_has_come():
    first = BasicCard("f1", "b1", due_at=NOW)
    second = ClozeCard("a {{b}} c", due_at=NOW)
    deck = Deck("geo", [first, second])
    first.record_review(correct=True, now=NOW)   # deferred by a day
    assert deck.due(now=NOW) == [second]
    assert deck.due(now=NOW + timedelta(days=2)) == [first, second]


def test_deck_name_is_read_only():
    deck = make_deck()
    with pytest.raises(AttributeError):
        deck.name = "renamed"  # the name is the storage key; renaming would orphan rows


def test_deck_round_trips_through_dict():
    deck = make_deck()
    clone = Deck.from_dict(deck.to_dict())
    assert clone.name == deck.name
    assert list(clone) == list(deck)
