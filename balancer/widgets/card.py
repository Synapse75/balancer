from rich import box
from rich.panel import Panel
from rich.text import Text
from textual.message import Message
from textual.widgets import Static

from balancer.models.card import Card, CardState, Suit


class CardWidget(Static):
    class Clicked(Message):
        def __init__(self, owner_idx: int, card_idx: int) -> None:
            self.owner_idx = owner_idx
            self.card_idx = card_idx
            super().__init__()

    def __init__(self, card: Card, card_idx: int, owner_idx: int, always_visible: bool = False, highlighted: bool = False) -> None:
        self.card = card
        self.card_idx = card_idx
        self.owner_idx = owner_idx
        self.always_visible = always_visible
        self._initial_highlight = highlighted
        super().__init__()

    def on_mount(self) -> None:
        self._draw(highlighted=self._initial_highlight)

    def _draw(self, highlighted: bool = False) -> None:
        face_color = "red" if self.card.suit == Suit.RED else "blue"
        border = "yellow" if highlighted else face_color
        show_number = self.always_visible or self.card.state == CardState.FACE_UP
        card_box = box.DOUBLE if self.card.state == CardState.FACE_UP else box.ROUNDED
        label = Text(
            f"{self.card.number:>2}" if show_number else "",
            style=f"bold {face_color}",
        )
        self.update(Panel(
            label,
            title=f"#{self.card_idx + 1}",
            width=7, height=3,
            border_style=border,
            box=card_box,
        ))

    def on_enter(self) -> None:
        if self.card.is_face_down:
            self._draw(highlighted=True)

    def on_leave(self) -> None:
        if self.card.is_face_down:
            self._draw(highlighted=False)

    def on_click(self) -> None:
        if self.card.is_face_down:
            self._draw(highlighted=True)
            self.post_message(self.Clicked(self.owner_idx, self.card_idx))
