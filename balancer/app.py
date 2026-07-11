import asyncio
import random
from enum import Enum, auto

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from balancer.models.game import Game
from balancer.network.client import LanClient
from balancer.network.discovery import RoomBroadcaster, RoomScanner
from balancer.network.protocol import Message, MessageType
from balancer.network.server import LanServer
from balancer.widgets.card import CardWidget


class Phase(Enum):
    IDLE = auto()
    SELECT_CARD = auto()
    NUMBER_PICK = auto()
    FLIP_OWN = auto()


class GameScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(id="turn")
        yield Vertical(id="hands-area")
        yield Static(id="action-hint")
        yield Horizontal(id="action-buttons")
        yield Footer()

    def on_mount(self) -> None:
        pos = random.randint(0, 2)
        names = ["Alpha", "Beta"]
        names.insert(pos, "Player")
        self.game = Game(names, human_idx=pos)
        self.phase = Phase.IDLE
        self.target_owner = -1
        self.target_card = -1
        self._ai_highlight = None
        self._rebuild()

    def _rebuild(self) -> None:
        self._render_turn()
        self._render_hands()
        self._render_actions()
        if self._ai_highlight is None:
            self._schedule_ai_if_needed()

    def _schedule_ai_if_needed(self) -> None:
        if not self.game.is_over and not self.game.is_human_turn:
            self.set_timer(0.5, self._do_ai_phase1)

    def _do_ai_phase1(self) -> None:
        if self.game.is_over or self.game.is_human_turn:
            self._rebuild()
            return
        result = self.game.calc_ai_guess()
        if result is None:
            return
        self._ai_highlight = result
        self._rebuild()
        self.set_timer(1.2, self._do_ai_phase2)

    def _do_ai_phase2(self) -> None:
        target_idx, card_idx, suit, number = self._ai_highlight
        self._ai_highlight = None
        correct = self.game.exec_ai_guess(target_idx, card_idx, suit, number)
        self.game.next_turn()
        self._rebuild()

    def _render_turn(self) -> None:
        turn = self.query_one("#turn", Static)
        text = f"[bold]Turn: {self.game.current_player.name}[/]"
        if self.game.last_result:
            text += f"\n[dim]{self.game.last_result}[/]"
        if self.game.is_over:
            text = f"[bold yellow]Game Over! Winner: {self.game.winner.name}![/]"
        turn.update(text)

    def _render_hands(self) -> None:
        area = self.query_one("#hands-area", Vertical)
        area.remove_children()

        ai_target = None
        ai_guess_num = None
        if self._ai_highlight:
            ai_target = (self._ai_highlight[0], self._ai_highlight[1])
            ai_guess_num = self._ai_highlight[3]

        for i, player in enumerate(self.game.players):
            status = " [dim]ELIMINATED[/]" if not player.is_alive else ""
            extra = ""
            if self._ai_highlight and i == self.game.current_turn:
                extra = f" [bold yellow]→ #{ai_target[1] + 1} = {ai_guess_num}[/]"
            label = Static(f"{'>> ' if i == self.game.current_turn else '   '}{player.name}{status}{extra}")
            row = Horizontal(*[
                CardWidget(
                    card, j, i,
                    always_visible=(i == self.game.human_idx),
                    highlighted=(ai_target == (i, j)),
                )
                for j, card in enumerate(player.hand)
            ], id=f"hand-{i}")
            area.mount(Vertical(label, row))

    def _render_actions(self) -> None:
        hint = self.query_one("#action-hint", Static)
        btn_area = self.query_one("#action-buttons", Horizontal)
        btn_area.remove_children()

        if self.game.is_over:
            hint.update("[dim]Press [bold]Enter[/] to return to menu[/]")
            return

        if self.phase == Phase.IDLE:
            hint.update("[dim]Click an opponent's face-down card to guess[/]")
        elif self.phase == Phase.NUMBER_PICK:
            hint.update("[bold yellow]Choose number:[/]")
            for n in range(1, 13):
                btn_area.mount(Button(str(n), id=f"num-{n}"))
        elif self.phase == Phase.FLIP_OWN:
            hint.update("[bold yellow]Wrong! Click one of your own face-down cards to flip[/]")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self.game.is_over:
            return
        btn_id = event.button.id or ""
        if self.phase == Phase.NUMBER_PICK and btn_id.startswith("num-"):
            number = int(btn_id.split("-")[1])
            card = self.game.players[self.target_owner].hand[self.target_card]
            self.game.guess(self.target_owner, self.target_card, card.suit, number)
            if "Correct" in (self.game.last_result or ""):
                self.phase = Phase.IDLE
                self.game.next_turn()
            else:
                self.phase = Phase.FLIP_OWN
            self._rebuild()

    def on_key(self, event) -> None:
        if self.game.is_over and event.key == "enter":
            self.app.switch_screen("menu")

    def on_card_widget_clicked(self, event: CardWidget.Clicked) -> None:
        if self.game.is_over:
            return
        if self.phase == Phase.IDLE:
            if (event.owner_idx != self.game.current_turn
                    and self.game.players[event.owner_idx].is_alive):
                self.target_owner = event.owner_idx
                self.target_card = event.card_idx
                self.phase = Phase.NUMBER_PICK
                self._rebuild()

        elif self.phase == Phase.FLIP_OWN:
            if event.owner_idx == self.game.current_turn:
                target = self.game.players[event.owner_idx].hand[event.card_idx]
                if target.is_face_down:
                    self.game.flip_card(event.owner_idx, event.card_idx)
                    self.phase = Phase.IDLE
                    self.game.next_turn()
                    self._rebuild()


class MenuScreen(Screen):
    BINDINGS = [
        Binding("1", "single_player", "Single Player"),
        Binding("2", "lan_mode", "LAN Mode"),
        Binding("q", "quit", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Balancer - Card Game", id="title")
        yield Static("", id="menu-items")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#menu-items", Static).update(
            "[bold]1.[/] Single Player\n"
            "[bold]2.[/] LAN Mode [dim](coming soon)[/]"
        )

    def action_single_player(self) -> None:
        self.app.push_screen(GameScreen())

    def action_lan_mode(self) -> None:
        self.app.push_screen("lan_menu")


class LanMenuScreen(Screen):
    BINDINGS = [
        Binding("1", "create_room", "Create Room"),
        Binding("2", "join_room", "Join Room"),
        Binding("escape", "back", "Back"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("LAN Mode", id="title")
        yield Static("[bold]1.[/] Create Room\n[bold]2.[/] Join Room\n\n[dim]Esc to go back[/]",
                     id="lan-menu-items")
        yield Footer()

    def action_create_room(self) -> None:
        self.app.push_screen("create_room")

    def action_join_room(self) -> None:
        self.app.push_screen("join_room")

    def action_back(self) -> None:
        self.app.pop_screen()


class CreateRoomScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Create Room", id="title")
        yield Static("Room name:", id="hint")
        yield Static("", id="room-input")
        yield Static("", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self._name = ""
        self._server: LanServer | None = None
        self._client: LanClient | None = None
        self._update_display()

    def _update_display(self) -> None:
        self.query_one("#room-input", Static).update(
            f"Name: [bold]{self._name or '(empty)'}_[/]   [dim]Enter to confirm[/]"
        )

    def on_key(self, event) -> None:
        if event.key == "escape":
            self._cleanup()
            self.app.pop_screen()
        elif event.key == "enter" and self._name:
            asyncio.create_task(self._do_create())
        elif event.key == "backspace":
            self._name = self._name[:-1]
            self._update_display()
        elif len(event.key) == 1 and event.key.isprintable():
            self._name += event.key
            self._update_display()

    async def _do_create(self) -> None:
        self._server = LanServer()
        await self._server.start()
        self._broadcaster = RoomBroadcaster(self._name, 12345)
        asyncio.create_task(self._broadcaster.start())
        self._client = LanClient()
        await self._client.connect("127.0.0.1", name="Player")
        self.app.push_screen("lobby", LobbyScreen(
            server=self._server, client=self._client, is_host=True, room_name=self._name,
            broadcaster=self._broadcaster,
        ))

    def _cleanup(self) -> None:
        if hasattr(self, '_broadcaster'):
            self._broadcaster.stop()
        if self._client:
            asyncio.create_task(self._client.close())
        if self._server:
            asyncio.create_task(self._server.stop())


class JoinRoomScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Join Room - Scanning...", id="title")
        yield Static("", id="room-list")
        yield Footer()

    def on_mount(self) -> None:
        self._rooms: list[dict] = []
        self._client: LanClient | None = None
        self._scanner = RoomScanner()
        asyncio.create_task(self._scanner.start())
        self.set_interval(0.5, self._refresh_list)

    def _refresh_list(self) -> None:
        self._rooms = self._scanner.rooms
        if not self._rooms:
            self.query_one("#room-list", Static).update(
                "[dim]No rooms found on LAN...[/]"
            )
            return
        lines = []
        for i, r in enumerate(self._rooms):
            lines.append(f"[bold]{i + 1}.[/] {r.get('room', '?')}  [dim]@{r.get('ip', '?')}[/]")
        lines.append("")
        lines.append("[dim]Press number to join[/]")
        self.query_one("#room-list", Static).update("\n".join(lines))

    def on_key(self, event) -> None:
        if event.key == "escape":
            self._scanner.stop()
            self.app.pop_screen()
        elif event.key.isdigit():
            idx = int(event.key) - 1
            if 0 <= idx < len(self._rooms):
                ip = self._rooms[idx].get("ip", "")
                asyncio.create_task(self._do_join(ip))

    async def _do_join(self, ip: str) -> None:
        self._scanner.stop()
        self._client = LanClient()
        try:
            await self._client.connect(ip, name="Player")
        except Exception:
            self.query_one("#room-list", Static).update("[red]Connection failed![/]")
            return
        self.app.push_screen("lobby", LobbyScreen(
            server=None, client=self._client, is_host=False, room_name=""
        ))


class LobbyScreen(Screen):
    def __init__(self, server: LanServer | None, client: LanClient,
                 is_host: bool, room_name: str,
                 broadcaster: RoomBroadcaster | None = None) -> None:
        self._server = server
        self._client = client
        self._is_host = is_host
        self._room_name = room_name
        self._broadcaster = broadcaster
        super().__init__()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(f"Room: {self._room_name or 'Connected'}", id="title")
        yield Static("", id="player-list")
        yield Static("", id="status-line")
        yield Footer()

    def on_mount(self) -> None:
        self._running = True
        self.set_interval(0.5, self._poll)

    async def _poll(self) -> None:
        if not self._running:
            return
        try:
            msg = await self._client.read()
        except (ConnectionError, EOFError):
            self.query_one("#status-line", Static).update("[red]Disconnected[/]")
            self._running = False
            return
        if msg.type == MessageType.PLAYER_LIST:
            players = msg.data.get("players", [])
            lines = [f"  {p['name']}" + (" [bold](Host)[/]" if p.get("ready") else "")
                     for p in players]
            self.query_one("#player-list", Static).update("\n".join(lines))
            count = len(players)
            if self._is_host:
                if count < 3:
                    status = f"[bold yellow]Waiting for players... ({count}/3)  Press Enter to start[/]"
                else:
                    status = "[bold yellow]All players ready! Press Enter to start[/]"
            else:
                status = f"[dim]Waiting for host to start... ({count}/3)[/]"
            self.query_one("#status-line", Static).update(status)
        elif msg.type == MessageType.GAME_STATE:
            self._running = False
            if self._broadcaster:
                self._broadcaster.stop()
            self.app.push_screen("lan_game", LanGameScreen(
                client=self._client, server=self._server, state=msg.data
            ))

    def on_key(self, event) -> None:
        if event.key == "enter" and self._is_host:
            self._client.send(Message.start_game())
        elif event.key == "escape":
            self._running = False
            self._client.send(Message.leave())
            asyncio.create_task(self._client.close())
            self.app.pop_screen()


class LanGameScreen(Screen):
    def __init__(self, client: LanClient, server: LanServer | None, state: dict) -> None:
        self._client = client
        self._server = server
        self._state = state
        self._your_idx = client.player_idx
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

    def on_mount(self) -> None:
        self._running = True
        self.set_interval(0.1, self._poll)
        self._rebuild()

    async def _poll(self) -> None:
        if not self._running:
            return
        try:
            msg = await asyncio.wait_for(self._client.read(), timeout=0.2)
        except asyncio.TimeoutError:
            return
        except (ConnectionError, EOFError):
            self._running = False
            return
        if msg.type == MessageType.GAME_STATE:
            self._state = msg.data
            self._rebuild()
        elif msg.type == MessageType.GAME_OVER:
            self._state["is_over"] = True
            self._state["winner"] = msg.data.get("winner")
            self._running = False
            self._rebuild()

    def _rebuild(self) -> None:
        s = self._state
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
            label = Static(label_text)
            cards = "  ".join(
                f"[bold {'red' if c['suit'] == 'R' else 'blue'} on grey35] "
                + ("??" if c["state"] != 2 and not (i == self._your_idx and c["state"] == 1) else f"{c['number']:>2}")
                + " [/]"
                for c in p["hand"]
            )
            area.mount(Vertical(label, Static(cards)))

        hint = self.query_one("#action-hint", Static)
        btn_area = self.query_one("#action-buttons", Horizontal)
        btn_area.remove_children()

        if s.get("is_over"):
            hint.update("[dim]Press [bold]Enter[/] to return to menu[/]")
            return

        if s["current_turn"] != self._your_idx:
            hint.update("[dim]Waiting for your turn...[/]")
            return

        if self._phase == Phase.IDLE:
            opponents = [i for i, p in enumerate(s["players"])
                         if i != self._your_idx and p["is_alive"]]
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

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self._state.get("is_over"):
            return
        btn_id = event.button.id or ""
        if self._phase == Phase.NUMBER_PICK and btn_id.startswith("num-"):
            number = int(btn_id.split("-")[1])
            card = self._state["players"][self._target_owner]["hand"][self._target_card]
            self._client.send(Message.guess(self._target_owner, self._target_card, card["suit"], number))
            self._phase = Phase.IDLE
            self._rebuild()

    def on_key(self, event) -> None:
        s = self._state
        if s.get("is_over"):
            if event.key == "enter":
                self._running = False
                asyncio.create_task(self._client.close())
                self.app.switch_screen("menu")
            return

        if s["current_turn"] != self._your_idx:
            return

        if self._phase == Phase.IDLE and event.key.isdigit():
            idx = int(event.key) - 1
            if idx != self._your_idx and s["players"][idx]["is_alive"]:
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
            own_hand = s["players"][self._your_idx]["hand"]
            if 0 <= idx < len(own_hand) and own_hand[idx]["state"] == 1:
                self._client.send(Message.flip_own(idx))
                self._phase = Phase.IDLE
                self._rebuild()

class Balancer(App):
    TITLE = "Balancer"
    CSS = """
    Screen {
        align: center middle;
    }
    #title {
        text-style: bold;
        color: $primary;
        content-align: center middle;
        height: 3;
    }
    #hint {
        content-align: center middle;
    }
    #turn {
        content-align: center top;
        height: 3;
    }
    #hands-area {
        margin: 1 2;
    }
    #action-hint {
        content-align: center middle;
        height: 3;
    }
    #action-buttons {
        align: center middle;
        height: 5;
        padding: 1;
    }
    Button {
        margin: 0 1;
        min-width: 8;
    }
    CardWidget {
        width: 9;
        margin: 0 1;
    }
    Horizontal {
        overflow-x: auto;
    }
    #menu-items {
        content-align: center middle;
    }
    #lan-menu-items {
        content-align: center middle;
    }
    #room-input {
        content-align: center middle;
        height: 3;
    }
    #status {
        content-align: center middle;
        height: 3;
    }
    #player-list {
        margin: 1 4;
    }
    #status-line {
        content-align: center middle;
        height: 3;
    }
    #room-list {
        content-align: center middle;
        margin: 1 4;
    }
    """

    SCREENS = {
        "menu": MenuScreen,
        "lan_menu": LanMenuScreen,
        "create_room": CreateRoomScreen,
        "join_room": JoinRoomScreen,
        "lobby": LobbyScreen,
        "lan_game": LanGameScreen,
    }

    BINDINGS = [
        Binding("q", "quit", "Quit"),
    ]

    def on_mount(self) -> None:
        self.push_screen("menu")


def main():
    app = Balancer()
    app.run()


if __name__ == "__main__":
    main()
