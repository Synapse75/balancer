import asyncio
import random

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from balancer.models.game import Game
from balancer.network.client import LanClient
from balancer.network.discovery import RoomBroadcaster, RoomScanner
from balancer.network.protocol import Message, MessageType
from balancer.network.server import LanServer
from balancer.screens.game_base import GameScreenBase, Phase
from balancer.widgets.card import CardWidget


class GameScreen(GameScreenBase):
    def on_mount(self) -> None:
        pos = random.randint(0, 2)
        names = ["Alpha", "Beta"]
        names.insert(pos, "Player")
        self.game = Game(names, human_idx=pos)
        self._ai_highlight = None
        self._rebuild()

    def _get_state(self) -> dict:
        g = self.game
        return {
            "players": [
                {
                    "name": p.name,
                    "hand": [
                        {"suit": c.suit.value, "number": c.number, "state": c.state.value}
                        for c in p.hand
                    ],
                    "is_alive": p.is_alive,
                }
                for p in g.players
            ],
            "current_turn": g.current_turn,
            "last_result": g.last_result,
            "is_over": g.is_over,
            "winner": g.winner.name if g.winner else None,
        }

    def _get_your_idx(self) -> int:
        return self.game.human_idx

    def _get_ai_highlight(self) -> tuple | None:
        return self._ai_highlight

    def _submit_guess(self, target_idx: int, card_idx: int, suit: str, number: int) -> None:
        card = self.game.players[target_idx].hand[card_idx]
        correct = self.game.guess(target_idx, card_idx, card.suit, number)
        if correct:
            self._phase = Phase.IDLE
            self.game.next_turn()
        else:
            self._phase = Phase.FLIP_OWN
        self._rebuild()

    def _submit_flip(self, card_idx: int) -> None:
        self.game.flip_card(self.game.current_turn, card_idx)
        self._phase = Phase.IDLE
        self.game.next_turn()
        self._rebuild()

    def _start_ai_if_needed(self) -> None:
        if self._ai_highlight is None and not self.game.is_over and not self.game.is_human_turn:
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
        self.game.exec_ai_guess(target_idx, card_idx, suit, number)
        self.game.next_turn()
        self._rebuild()

    def _on_game_over_exit(self) -> None:
        self.app.switch_screen("menu")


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
        try:
            self._server = LanServer()
            await self._server.start()
            self._broadcaster = RoomBroadcaster(self._name, 12345)
            asyncio.create_task(self._broadcaster.start())
            self._client = LanClient()
            await self._client.connect("127.0.0.1", name="Player")
        except Exception as e:
            self.query_one("#status", Static).update(f"[red]Error: {e}[/]")
            return
        self.app.push_screen(LobbyScreen(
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
        self.app.push_screen(LobbyScreen(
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
            self.app.push_screen(LanGameScreen(
                client=self._client, server=self._server, state=msg.data
            ))

    def on_key(self, event) -> None:
        if event.key == "enter" and self._is_host:
            asyncio.create_task(self._client.send(Message.start_game()))
        elif event.key == "escape":
            self._running = False
            asyncio.create_task(self._client.send(Message.leave()))
            asyncio.create_task(self._client.close())
            self.app.pop_screen()


class LanGameScreen(GameScreenBase):
    def __init__(self, client: LanClient, server: LanServer | None, state: dict) -> None:
        self._client = client
        self._server = server
        self._state = state
        self._your_idx = client.player_idx
        self._waiting = False
        super().__init__()

    def on_mount(self) -> None:
        self._running = True
        self.set_interval(0.1, self._poll)
        self._rebuild()

    def _get_state(self) -> dict:
        return self._state

    def _get_your_idx(self) -> int:
        return self._your_idx

    def _should_show_waiting(self) -> bool:
        return self._waiting

    def _submit_guess(self, target_idx: int, card_idx: int, suit: str, number: int) -> None:
        asyncio.create_task(self._client.send(Message.guess(target_idx, card_idx, suit, number)))
        self._waiting = True
        self._rebuild()

    def _submit_flip(self, card_idx: int) -> None:
        asyncio.create_task(self._client.send(Message.flip_own(card_idx)))
        self._waiting = True
        self._rebuild()

    def _on_game_over_exit(self) -> None:
        self._running = False
        asyncio.create_task(self._client.close())
        self.app.switch_screen("menu")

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
        if msg.type == MessageType.GUESS_RESULT:
            if not msg.data.get("correct", False):
                self._phase = Phase.FLIP_OWN
            else:
                self._phase = Phase.IDLE
            self._waiting = False
            self._rebuild()
        elif msg.type == MessageType.GAME_STATE:
            self._state = msg.data
            self._waiting = False
            self._rebuild()
        elif msg.type == MessageType.GAME_OVER:
            self._state["is_over"] = True
            self._state["winner"] = msg.data.get("winner")
            self._running = False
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
