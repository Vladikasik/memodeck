"""End-to-end tests driving the CLI exactly like a user would."""
import pytest

from memodeck.cards import BasicCard
from memodeck.cli import main
from memodeck.deck import Deck
from memodeck.storage import DeckStore, export_json, import_json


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


def test_add_choice_card_maps_the_letter_to_the_right_choice(db, monkeypatch):
    feed_input(monkeypatch, ["choice", "Largest planet?", "Mars, Jupiter", "b"])
    assert main(["--db", db, "add", "space"]) == 0

    with DeckStore(db) as store:
        card = next(iter(store.load("space")))
    assert card.answer == "Jupiter"


def test_add_cloze_card(db, monkeypatch):
    feed_input(monkeypatch, ["cloze", "Water is {{wet}}."])
    assert main(["--db", db, "add", "misc"]) == 0

    with DeckStore(db) as store:
        assert next(iter(store.load("misc"))).check("wet")


def test_add_rejects_an_unknown_card_type(db, monkeypatch, capsys):
    feed_input(monkeypatch, ["hologram"])
    assert main(["--db", db, "add", "misc"]) != 0
    assert "hologram" in capsys.readouterr().err


def test_add_rejects_a_bad_choice_letter(db, monkeypatch, capsys):
    feed_input(monkeypatch, ["choice", "q?", "a, b", ""])
    assert main(["--db", db, "add", "misc"]) != 0
    assert "letter" in capsys.readouterr().err


def test_decks_lists_the_saved_decks(db, capsys):
    with DeckStore(db) as store:
        store.save(Deck("geo", [BasicCard("q", "a")]))
    assert main(["--db", db, "decks"]) == 0
    assert "geo" in capsys.readouterr().out


def test_stats_shows_accuracy_and_never_studied(db, monkeypatch, capsys):
    studied = BasicCard("Capital of France?", "Paris")
    untouched = BasicCard("Capital of Peru?", "Lima")
    with DeckStore(db) as store:
        store.save(Deck("geo", [studied, untouched]))

    feed_input(monkeypatch, ["Paris", "wrong"])
    assert main(["--db", db, "study", "geo"]) == 0
    assert main(["--db", db, "stats", "geo"]) == 0
    out = capsys.readouterr().out
    assert "1/1 correct (100%)" in out
    assert "0/1 correct (0%)" in out


def test_stats_marks_unstudied_cards(db, capsys):
    with DeckStore(db) as store:
        store.save(Deck("geo", [BasicCard("q", "a")]))
    assert main(["--db", db, "stats", "geo"]) == 0
    assert "never studied" in capsys.readouterr().out


def test_export_via_the_cli(db, tmp_path, capsys):
    with DeckStore(db) as store:
        store.save(Deck("geo", [BasicCard("q", "a")]))
    out_file = tmp_path / "out.json"
    assert main(["--db", db, "export", "geo", str(out_file)]) == 0
    assert len(import_json(out_file)) == 1


def test_study_with_nothing_due_says_so(db, monkeypatch, capsys):
    with DeckStore(db) as store:
        store.save(Deck("geo", [BasicCard("q", "a")]))
    feed_input(monkeypatch, ["a"])
    main(["--db", db, "study", "geo"])
    assert main(["--db", db, "study", "geo"]) == 0  # everything just got deferred
    assert "Nothing due" in capsys.readouterr().out


def test_unopenable_database_fails_politely(tmp_path, capsys):
    bad = tmp_path / "no-such-dir" / "x.db"
    assert main(["--db", str(bad), "decks"]) != 0
    assert "error:" in capsys.readouterr().err


def test_malformed_json_import_fails_politely(db, tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2, 3]")
    assert main(["--db", db, "import", str(bad)]) != 0
    assert "error:" in capsys.readouterr().err


def test_eof_at_a_prompt_aborts_politely(db, monkeypatch, capsys):
    def no_input(_=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", no_input)
    assert main(["--db", db, "add", "misc"]) != 0
    assert "aborted" in capsys.readouterr().err


def test_interrupted_study_keeps_the_progress_already_made(db, monkeypatch, capsys):
    first = BasicCard("Capital of France?", "Paris")
    second = BasicCard("Capital of Peru?", "Lima")
    with DeckStore(db) as store:
        store.save(Deck("geo", [first, second]))

    answers = iter(["Paris"])
    def one_answer_then_ctrl_c(_=""):
        try:
            return next(answers)
        except StopIteration:
            raise KeyboardInterrupt from None
    monkeypatch.setattr("builtins.input", one_answer_then_ctrl_c)

    assert main(["--db", db, "study", "geo"]) != 0
    with DeckStore(db) as store:
        boxes = {card.id: card.box for card in store.load("geo")}
    assert boxes[first.id] == 2   # the answered card's promotion was saved
    assert boxes[second.id] == 1
