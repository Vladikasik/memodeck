"""Tests for SQLite persistence and JSON import/export."""
import sqlite3
from datetime import datetime

import pytest

from memodeck.cards import BasicCard, MultipleChoiceCard
from memodeck.deck import Deck
from memodeck.storage import DeckStore, export_json, import_json

NOW = datetime(2026, 7, 16, 12, 0)


@pytest.fixture
def store(tmp_path):
    with DeckStore(tmp_path / "test.db") as store:
        yield store


def make_deck():
    return Deck("geo", [
        BasicCard("Capital of France?", "Paris"),
        MultipleChoiceCard("Largest planet?", ["Mars", "Jupiter"], 1),
    ])


def test_save_and_load_round_trips_a_deck(store):
    deck = make_deck()
    store.save(deck)
    loaded = store.load("geo")
    assert loaded.name == "geo"
    assert list(loaded) == list(deck)


def test_load_unknown_deck_raises_key_error(store):
    with pytest.raises(KeyError):
        store.load("nope")


def test_deck_names_are_listed_sorted(store):
    store.save(Deck("zoology"))
    store.save(Deck("algebra"))
    assert store.deck_names() == ["algebra", "zoology"]


def test_saving_again_replaces_the_deck_contents(store):
    deck = make_deck()
    store.save(deck)
    removed = next(iter(deck))
    deck.remove(removed.id)
    store.save(deck)
    assert removed not in store.load("geo")


def test_review_log_feeds_per_card_stats(store):
    deck = make_deck()
    card = next(iter(deck))
    store.save(deck)
    store.log_review(card, correct=True, now=NOW)
    store.log_review(card, correct=False, now=NOW)
    stats = store.stats("geo")
    assert stats[card.id].attempts == 2
    assert stats[card.id].correct == 1
    assert stats[card.id].accuracy == 0.5


def test_stats_only_cover_the_requested_deck(store):
    deck = make_deck()
    store.save(deck)
    store.save(Deck("other"))
    store.log_review(next(iter(deck)), correct=True, now=NOW)
    assert store.stats("other") == {}


def test_store_is_closed_after_the_with_block(tmp_path):
    with DeckStore(tmp_path / "t.db") as store:
        store.save(Deck("geo"))
    with pytest.raises(sqlite3.ProgrammingError):
        store.deck_names()


def test_json_export_import_round_trip(tmp_path):
    deck = make_deck()
    path = tmp_path / "geo.json"
    export_json(deck, path)
    clone = import_json(path)
    assert clone.name == deck.name
    assert list(clone) == list(deck)
