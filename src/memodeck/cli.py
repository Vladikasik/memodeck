"""Command-line interface. Parses arguments and prints; all logic lives in the library."""
from __future__ import annotations

import argparse
import sqlite3
import string
import sys
from pathlib import Path

from .cards import BasicCard, ClozeCard, MultipleChoiceCard
from .deck import Deck
from .storage import DeckStore, export_json, import_json

DEFAULT_DB = Path.home() / ".memodeck.db"


def cmd_decks(store: DeckStore, args: argparse.Namespace) -> int:
    for name in store.deck_names():
        print(name)
    return 0


def cmd_add(store: DeckStore, args: argparse.Namespace) -> int:
    match input("card type [basic/cloze/choice]: ").strip():
        case "basic":
            card = BasicCard(input("front: "), input("back: "))
        case "cloze":
            card = ClozeCard(input("text with one {{blank}}: "))
        case "choice":
            prompt = input("prompt: ")
            choices = [c.strip() for c in input("choices (comma-separated): ").split(",")]
            letters = string.ascii_lowercase[:len(choices)]
            letter = input("correct letter: ").strip().lower()
            if len(letter) != 1 or letter not in letters:
                print(f"error: pick one letter, a-{letters[-1]}", file=sys.stderr)
                return 1
            card = MultipleChoiceCard(prompt, choices, letters.index(letter))
        case other:
            print(f"error: unknown card type {other!r}", file=sys.stderr)
            return 1

    try:
        deck = store.load(args.deck)
    except KeyError:
        deck = Deck(args.deck)
    deck.add(card)
    store.save(deck)
    print(f"Added to {deck.name!r} ({len(deck)} card{'s' if len(deck) != 1 else ''}).")
    return 0


def cmd_list(store: DeckStore, args: argparse.Namespace) -> int:
    for card in store.load(args.deck):
        print(f"[box {card.box}] {card.question}")
    return 0


def cmd_study(store: DeckStore, args: argparse.Namespace) -> int:
    deck = store.load(args.deck)
    due = deck.due()
    if not due:
        print("Nothing due — come back later.")
        return 0

    score = 0
    try:
        for card in due:
            print(f"\n{card.question}")
            correct = card.check(input("> "))
            if correct:
                score += 1
                print("Correct!")
            else:
                print(f"Wrong — the answer is: {card.answer}")
            card.record_review(correct)
            store.log_review(card, correct)
    finally:
        store.save(deck)  # keep whatever progress was made, even on Ctrl-C
    print(f"\nScore: {score}/{len(due)}")
    return 0


def cmd_stats(store: DeckStore, args: argparse.Namespace) -> int:
    stats = store.stats(args.deck)
    for card in store.load(args.deck):
        if s := stats.get(card.id):
            summary = f"{s.correct}/{s.attempts} correct ({s.accuracy:.0%})"
        else:
            summary = "never studied"
        print(f"{card.question.splitlines()[0]}  —  {summary}")
    return 0


def cmd_export(store: DeckStore, args: argparse.Namespace) -> int:
    export_json(store.load(args.deck), args.file)
    print(f"Exported {args.deck!r} to {args.file}")
    return 0


def cmd_import(store: DeckStore, args: argparse.Namespace) -> int:
    deck = import_json(args.file)
    store.save(deck)
    print(f"Imported {deck.name!r} ({len(deck)} cards).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="memodeck",
                                     description="Spaced-repetition flashcards.")
    parser.add_argument("--db", default=DEFAULT_DB, help="path to the SQLite database")
    sub = parser.add_subparsers(required=True, metavar="command")

    sub.add_parser("decks", help="list all decks").set_defaults(handler=cmd_decks)
    for name, handler, help_text in [
        ("add", cmd_add, "add a card interactively"),
        ("list", cmd_list, "show a deck's cards"),
        ("study", cmd_study, "review the cards that are due"),
        ("stats", cmd_stats, "per-card accuracy"),
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("deck")
        cmd.set_defaults(handler=handler)

    export = sub.add_parser("export", help="write a deck to a JSON file")
    export.add_argument("deck")
    export.add_argument("file")
    export.set_defaults(handler=cmd_export)

    imp = sub.add_parser("import", help="load a deck from a JSON file")
    imp.add_argument("file")
    imp.set_defaults(handler=cmd_import)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with DeckStore(args.db) as store:
            return args.handler(store, args)
    except (EOFError, KeyboardInterrupt):
        print("\naborted.", file=sys.stderr)
        return 1
    except (KeyError, ValueError, TypeError, OSError, sqlite3.Error) as err:
        message = err.args[0] if err.args else err
        print(f"error: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
