from enum import Enum, auto
from dataclasses import dataclass


class Suit(Enum):
    RED = "R"
    BLUE = "B"


class CardState(Enum):
    FACE_DOWN = auto()
    FACE_UP = auto()


@dataclass
class Card:
    suit: Suit
    number: int
    state: CardState = CardState.FACE_DOWN

    @property
    def is_face_down(self) -> bool:
        return self.state == CardState.FACE_DOWN

    def flip(self) -> None:
        self.state = CardState.FACE_UP
