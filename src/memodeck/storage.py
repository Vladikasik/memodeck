"""Persistence: a SQLite store for decks and reviews, plus JSON files.

Cards are stored as their JSON dict (one row per card), so the schema never
changes when a new card type is added. Reviews are an append-only log that
survives card deletion — it is history, not state.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .cards import Card
from .deck import Deck

_SCHEMA = """
CREATE TABLE IF NOT EXISTS decks (
    name TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS cards (
    id   TEXT PRIMARY KEY,
    deck TEXT NOT NULL REFERENCES decks(name) ON DELETE CASCADE,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY,
    card_id     TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    correct     INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class CardStats:
    """Aggregated review history for one card."""

    attempts: int
    correct: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.attempts


class DeckStore:
    """SQLite-backed storage for decks. Usable as a context manager."""

    def __init__(self, path: str | Path):
        self._conn = sqlite3.connect(path)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)

    def __enter__(self) -> DeckStore:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def save(self, deck: Deck) -> None:
        """Write the deck as-is, replacing whatever was stored before.

        Card ids are globally unique: a card can belong to only one deck.
        """
        with self._conn:  # one transaction
            self._conn.execute(
                "INSERT OR IGNORE INTO decks (name) VALUES (?)", (deck.name,))
            self._conn.execute("DELETE FROM cards WHERE deck = ?", (deck.name,))
            self._conn.executemany(
                "INSERT INTO cards (id, deck, data) VALUES (?, ?, ?)",
                [(card.id, deck.name, json.dumps(card.to_dict())) for card in deck],
            )

    def load(self, name: str) -> Deck:
        row = self._conn.execute(
            "SELECT name FROM decks WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise KeyError(f"no deck named {name!r}")
        rows = self._conn.execute(
            "SELECT data FROM cards WHERE deck = ? ORDER BY rowid", (name,))
        return Deck(name, (Card.from_dict(json.loads(data)) for (data,) in rows))

    def deck_names(self) -> list[str]:
        rows = self._conn.execute("SELECT name FROM decks ORDER BY name")
        return [name for (name,) in rows]

    def log_review(self, card: Card, correct: bool,
                   now: datetime | None = None) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO reviews (card_id, reviewed_at, correct) VALUES (?, ?, ?)",
                (card.id, (now or datetime.now()).isoformat(), correct),
            )

    def stats(self, deck_name: str) -> dict[str, CardStats]:
        """Per-card attempt/correct counts for one deck."""
        rows = self._conn.execute(
            """
            SELECT r.card_id, COUNT(*), SUM(r.correct)
            FROM reviews r JOIN cards c ON c.id = r.card_id
            WHERE c.deck = ?
            GROUP BY r.card_id
            """,
            (deck_name,),
        )
        return {card_id: CardStats(attempts, correct)
                for card_id, attempts, correct in rows}


def export_json(deck: Deck, path: str | Path) -> None:
    Path(path).write_text(json.dumps(deck.to_dict(), indent=2))


def import_json(path: str | Path) -> Deck:
    return Deck.from_dict(json.loads(Path(path).read_text()))
