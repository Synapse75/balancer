from dataclasses import dataclass, field

from balancer.models.card import Card, CardState


@dataclass
class Player:
    name: str
    hand: list[Card] = field(default_factory=list)
    is_alive: bool = True

    @property
    def face_down_cards(self) -> list[Card]:
        return [c for c in self.hand if c.state == CardState.FACE_DOWN]

    @property
    def face_up_cards(self) -> list[Card]:
        return [c for c in self.hand if c.state == CardState.FACE_UP]

    def flip_one_face_down(self) -> Card | None:
        face_down = self.face_down_cards
        if not face_down:
            self.is_alive = False
            return None
        card = face_down[0]
        card.flip()
        if not self.face_down_cards:
            self.is_alive = False
        return card
