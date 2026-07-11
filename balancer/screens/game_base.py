from enum import Enum, auto

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from balancer.models.card import Card, Suit, CardState
from balancer.widgets.card import CardWidget


class Phase(Enum):
    IDLE = auto()
    SELECT_CARD = auto()
    NUMBER_PICK = auto()
    FLIP_OWN = auto()


class GameScreenBase(Screen):
    def __init__(self) -> None:
        self._phase = Phase.IDLE
        self._target_owner = -1
        self._target_card = -1
        super().__init__()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(id="turn")
        yield Vertical(id="hands-area")
        yield Static(id="action-hint")
        yield Horizontal(id="action-buttons")
        yield Footer()

    def _rebuild(self) -> None:
        s = self._get_state()
        your_idx = self._get_your_idx()
        ai_hl = self._get_ai_highlight()

        turn = self.query_one("#turn", Static)
        if s.get("is_over"):
            turn.update(f"[bold yellow]Game Over! Winner: {s.get('winner', '?')}![/]")
        else:
            cp = s["players"][s["current_turn"]]
            text = f"[bold]Turn: {cp['name']}[/]"
            if s.get("last_result"):
                text += f"\n[dim]{s['last_result']}[/]"
            turn.update(text)

        area = self.query_one("#hands-area", Vertical)
        area.remove_children()
        for i, p in enumerate(s["players"]):
            status = " [dim]ELIMINATED[/]" if not p["is_alive"] else ""
            label_text = f"{'>> ' if i == s['current_turn'] else '   '}{p['name']}{status}"
            if ai_hl and i == s["current_turn"]:
                label_text += f" [bold yellow]→ #{ai_hl[1] + 1} = {ai_hl[3]}[/]"
            label = Static(label_text)
            hand = [
                Card(suit=Suit(c["suit"]), number=c["number"], state=CardState(c["state"]))
                for c in p["hand"]
            ]
            row = Horizontal(*[
                CardWidget(
                    card, j, i,
                    always_visible=(i == your_idx),
                    highlighted=(ai_hl and ai_hl[0] == i and ai_hl[1] == j),
                )
                for j, card in enumerate(hand)
            ])
            area.mount(Vertical(label, row))

        hint = self.query_one("#action-hint", Static)
        btn_area = self.query_one("#action-buttons", Horizontal)
        btn_area.remove_children()

        if s.get("is_over"):
            hint.update("[dim]Press [bold]Enter[/] to return to menu[/]")
            return

        if s["current_turn"] != your_idx:
            hint.update("[dim]Waiting for your turn...[/]")
            self._start_ai_if_needed()
            return

        if self._should_show_waiting():
            hint.update("[dim]Waiting for result...[/]")
            return

        if self._phase == Phase.IDLE:
            opponents = [i for i, p in enumerate(s["players"])
                         if i != your_idx and p["is_alive"]]
            opts = " | ".join(f"[bold]{o + 1}[/] {s['players'][o]['name']}" for o in opponents)
            hint.update(f"[dim]Choose target: {opts}[/]")
        elif self._phase == Phase.SELECT_CARD:
            hint.update(f"[dim]Choose card position [bold]1-{len(s['players'][self._target_owner]['hand'])}[/][/]")
        elif self._phase == Phase.NUMBER_PICK:
            hint.update("[bold yellow]Choose number:[/]")
            for n in range(1, 13):
                btn_area.mount(Button(str(n), id=f"num-{n}"))
        elif self._phase == Phase.FLIP_OWN:
            hint.update("[bold yellow]Wrong! Press a number [bold]1-8[/] to flip your card[/]")

    def on_card_widget_clicked(self, event: CardWidget.Clicked) -> None:
        s = self._get_state()
        if s.get("is_over"):
            return
        your_idx = self._get_your_idx()
        if s["current_turn"] != your_idx or self._should_show_waiting():
            return
        if self._phase == Phase.IDLE:
            if (event.owner_idx != your_idx
                    and s["players"][event.owner_idx]["is_alive"]):
                self._target_owner = event.owner_idx
                self._target_card = event.card_idx
                self._phase = Phase.NUMBER_PICK
                self._rebuild()
        elif self._phase == Phase.FLIP_OWN:
            if event.owner_idx == your_idx:
                target = s["players"][event.owner_idx]["hand"][event.card_idx]
                if target["state"] == 1:
                    self._submit_flip(event.card_idx)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        s = self._get_state()
        if s.get("is_over") or self._should_show_waiting():
            return
        btn_id = event.button.id or ""
        if self._phase == Phase.NUMBER_PICK and btn_id.startswith("num-"):
            number = int(btn_id.split("-")[1])
            card = s["players"][self._target_owner]["hand"][self._target_card]
            self._submit_guess(self._target_owner, self._target_card, card["suit"], number)

    def on_key(self, event) -> None:
        s = self._get_state()
        if s.get("is_over"):
            if event.key == "enter":
                self._on_game_over_exit()
            return
        your_idx = self._get_your_idx()
        if s["current_turn"] != your_idx or self._should_show_waiting():
            return

        if self._phase == Phase.IDLE and event.key.isdigit():
            idx = int(event.key) - 1
            if idx != your_idx and s["players"][idx]["is_alive"]:
                self._target_owner = idx
                self._phase = Phase.SELECT_CARD
                self._rebuild()
        elif self._phase == Phase.SELECT_CARD and event.key.isdigit():
            idx = int(event.key) - 1
            hand = s["players"][self._target_owner]["hand"]
            if 0 <= idx < len(hand) and hand[idx]["state"] == 1:
                self._target_card = idx
                self._phase = Phase.NUMBER_PICK
                self._rebuild()
        elif self._phase == Phase.FLIP_OWN and event.key.isdigit():
            idx = int(event.key) - 1
            own_hand = s["players"][your_idx]["hand"]
            if 0 <= idx < len(own_hand) and own_hand[idx]["state"] == 1:
                self._submit_flip(idx)

    def _get_state(self) -> dict:
        raise NotImplementedError

    def _get_your_idx(self) -> int:
        raise NotImplementedError

    def _get_ai_highlight(self) -> tuple | None:
        return None

    def _submit_guess(self, target_idx: int, card_idx: int, suit: str, number: int) -> None:
        raise NotImplementedError

    def _submit_flip(self, card_idx: int) -> None:
        raise NotImplementedError

    def _should_show_waiting(self) -> bool:
        return False

    def _start_ai_if_needed(self) -> None:
        pass

    def _on_game_over_exit(self) -> None:
        pass
