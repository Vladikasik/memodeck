"""Card types for memodeck.

Every card answers three questions: what do I show (``question``), was the
response right (``check``), and what was the expected response (``answer``).
The study loop and the storage layer only ever talk to this interface, so new
card types can be added without touching either.
"""
from __future__ import annotations

import re
import string
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

# Leitner boxes: how long a card waits after landing in each box.
BOX_INTERVALS = {
    1: timedelta(0),        # due again immediately, i.e. on the next study run
    2: timedelta(days=1),
    3: timedelta(days=3),
}
MAX_BOX = max(BOX_INTERVALS)


def _normalize(text: str) -> str:
    return text.strip().casefold()


def _require_text(value: str, what: str) -> str:
    if not value.strip():
        raise ValueError(f"{what} must not be empty")
    return value


class Card(ABC):
    """Abstract flashcard with Leitner scheduling and dict serialization."""

    type_name: str  # set by each subclass, used as the serialization tag
    _registry: dict[str, type[Card]] = {}

    def __init__(self, *, id: str | None = None, box: int = 1,
                 due_at: datetime | None = None):
        self._id = id or uuid.uuid4().hex
        self._box = box
        self._due_at = due_at or datetime.now()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        Card._registry[cls.type_name] = cls

    # --- the polymorphic surface ---

    @property
    @abstractmethod
    def question(self) -> str:
        """What the learner is shown."""

    @property
    @abstractmethod
    def answer(self) -> str:
        """The expected response, for revealing after a miss."""

    @abstractmethod
    def check(self, response: str) -> bool:
        """Whether a response counts as correct."""

    # --- scheduling, shared by every card type ---

    @property
    def id(self) -> str:
        return self._id

    @property
    def box(self) -> int:
        return self._box

    def is_due(self, now: datetime | None = None) -> bool:
        return (now or datetime.now()) >= self._due_at

    def record_review(self, correct: bool, now: datetime | None = None) -> None:
        """Move the card between Leitner boxes and reschedule it."""
        self._box = min(self._box + 1, MAX_BOX) if correct else 1
        self._due_at = (now or datetime.now()) + BOX_INTERVALS[self._box]

    # --- serialization ---

    def to_dict(self) -> dict:
        return {
            "type": self.type_name,
            "id": self._id,
            "box": self._box,
            "due_at": self._due_at.isoformat(),
            **self._payload(),
        }

    @abstractmethod
    def _payload(self) -> dict:
        """The subclass-specific fields, as constructor keyword arguments."""

    @classmethod
    def from_dict(cls, data: dict) -> Card:
        """Rebuild a card of the right subclass from ``to_dict`` output."""
        data = dict(data)
        type_name = data.pop("type", None)
        subclass = cls._registry.get(type_name)
        if subclass is None:
            raise ValueError(f"unknown card type: {type_name!r}")
        due_at = datetime.fromisoformat(data.pop("due_at"))
        if due_at.tzinfo is not None:  # we work in naive local time throughout
            due_at = due_at.astimezone().replace(tzinfo=None)
        try:
            return subclass(id=data.pop("id"), box=int(data.pop("box")),
                            due_at=due_at, **data)
        except TypeError as err:  # unexpected or missing payload fields
            raise ValueError(f"bad card data: {err}") from err

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Card) and self.to_dict() == other.to_dict()

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._id!r}, question={self.question!r})"


class BasicCard(Card):
    """Classic front/back card."""

    type_name = "basic"

    def __init__(self, front: str, back: str, **kwargs):
        super().__init__(**kwargs)
        self._front = _require_text(front, "front")
        self._back = _require_text(back, "back")

    @property
    def question(self) -> str:
        return self._front

    @property
    def answer(self) -> str:
        return self._back

    def check(self, response: str) -> bool:
        return _normalize(response) == _normalize(self._back)

    def _payload(self) -> dict:
        return {"front": self._front, "back": self._back}


class ClozeCard(Card):
    """Fill-in-the-blank card, written as "Water boils at {{100}} degrees"."""

    type_name = "cloze"
    _BLANK = re.compile(r"\{\{(.+?)\}\}")

    def __init__(self, text: str, **kwargs):
        super().__init__(**kwargs)
        blanks = self._BLANK.findall(text)
        if len(blanks) != 1:
            raise ValueError("cloze text needs exactly one {{blank}}")
        self._text = text
        self._hidden = _require_text(blanks[0], "the {{blank}}").strip()

    @property
    def question(self) -> str:
        return self._BLANK.sub("____", self._text)

    @property
    def answer(self) -> str:
        return self._hidden

    def check(self, response: str) -> bool:
        return _normalize(response) == _normalize(self._hidden)

    def _payload(self) -> dict:
        return {"text": self._text}


class MultipleChoiceCard(Card):
    """Prompt with lettered options; accepts the letter or the option text."""

    type_name = "choice"

    def __init__(self, prompt: str, choices: list[str], answer_index: int, **kwargs):
        super().__init__(**kwargs)
        if not 2 <= len(choices) <= len(string.ascii_lowercase):
            raise ValueError("need between 2 and 26 choices")
        if not 0 <= answer_index < len(choices):
            raise ValueError("answer_index is out of range")
        self._prompt = _require_text(prompt, "prompt")
        self._choices = [_require_text(c, "every choice") for c in choices]
        self._answer_index = answer_index

    @property
    def question(self) -> str:
        options = (f"{letter}) {choice}"
                   for letter, choice in zip(string.ascii_lowercase, self._choices))
        return "\n".join([self._prompt, *options])

    @property
    def answer(self) -> str:
        return self._choices[self._answer_index]

    def check(self, response: str) -> bool:
        response = _normalize(response)
        if response == string.ascii_lowercase[self._answer_index]:
            return True
        return response == _normalize(self.answer)

    def _payload(self) -> dict:
        return {
            "prompt": self._prompt,
            "choices": list(self._choices),  # a snapshot, not the live list
            "answer_index": self._answer_index,
        }
