"""End-to-end tests driving the CLI exactly like a user would."""
import pytest

from memodeck.cards import BasicCard
from memodeck.cli import main
from memodeck.deck import Deck
from memodeck.storage import DeckStore, export_json


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "cli.db")


def feed_input(monkeypatch, answers):
    answers = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))


def test_import_then_list_shows_the_cards(db, tmp_path, capsys):
    deck_file = tmp_path / "geo.json"
    export_json(Deck("geo", [BasicCard("Capital of France?", "Paris")]), deck_file)

    assert main(["--db", db, "import", str(deck_file)]) == 0
    assert main(["--db", db, "list", "geo"]) == 0
    assert "Capital of France?" in capsys.readouterr().out


def test_add_creates_a_card_interactively(db, monkeypatch, capsys):
    feed_input(monkeypatch, ["basic", "2 + 2?", "4"])
    assert main(["--db", db, "add", "math"]) == 0

    with DeckStore(db) as store:
        deck = store.load("math")
    assert len(deck) == 1
    assert next(iter(deck)).check("4")


def test_study_scores_answers_and_logs_reviews(db, monkeypatch, capsys):
    card = BasicCard("Capital of France?", "Paris")
    with DeckStore(db) as store:
        store.save(Deck("geo", [card]))

    feed_input(monkeypatch, ["Paris"])
    assert main(["--db", db, "study", "geo"]) == 0
    assert "1/1" in capsys.readouterr().out

    with DeckStore(db) as store:
        assert store.stats("geo")[card.id].correct == 1
        assert store.load("geo").due() == []  # correct answer deferred the card


def test_unknown_deck_fails_politely(db, capsys):
    assert main(["--db", db, "study", "nope"]) != 0
    assert "nope" in capsys.readouterr().err
