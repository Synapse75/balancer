from textual.widgets import Static

from balancer.models.player import Player
from balancer.widgets.card import CardWidget


class PlayerHand(Static):
    def __init__(self, player: Player, label: str = "") -> None:
        self.player = player
        self._label = label or player.name
        super().__init__()

    def on_mount(self) -> None:
        cards = "  ".join(
            f"[#?]?" if c.is_face_down
            else f"[{'red' if c.suit.value == '红' else 'blue'}]{c.number}[/]"
            for c in self.player.hand
        )
        self.update(f"{self._label}: {cards}")
