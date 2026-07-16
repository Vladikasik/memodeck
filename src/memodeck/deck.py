"""A named, ordered collection of cards."""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Iterator

from .cards import Card


class Deck:
    """Holds cards by id and knows which of them are due for review."""

    def __init__(self, name: str, cards: Iterable[Card] = ()):
        self._name = name
        self._cards: dict[str, Card] = {}
        for card in cards:
            self.add(card)

    @property
    def name(self) -> str:
        """Read-only: the name is the storage key, renaming would orphan rows."""
        return self._name

    def add(self, card: Card) -> None:
        if card.id in self._cards:
            raise ValueError(f"card {card.id} is already in deck {self.name!r}")
        self._cards[card.id] = card

    def remove(self, card_id: str) -> None:
        del self._cards[card_id]

    def due(self, now: datetime | None = None) -> list[Card]:
        """Cards whose review time has come, in insertion order."""
        return [card for card in self if card.is_due(now)]

    def __len__(self) -> int:
        return len(self._cards)

    def __iter__(self) -> Iterator[Card]:
        return iter(self._cards.values())

    def __contains__(self, card: Card) -> bool:
        return isinstance(card, Card) and card.id in self._cards

    def __repr__(self) -> str:
        return f"Deck(name={self.name!r}, cards={len(self)})"

    def to_dict(self) -> dict:
        return {"name": self.name, "cards": [card.to_dict() for card in self]}

    @classmethod
    def from_dict(cls, data: dict) -> Deck:
        return cls(data["name"], (Card.from_dict(c) for c in data["cards"]))
