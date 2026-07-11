from __future__ import annotations

import asyncio
import logging

from balancer.models.card import Suit
from balancer.models.game import Game
from balancer.network.protocol import Message, MessageType

logger = logging.getLogger(__name__)


class LanServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 12345) -> None:
        self.host = host
        self.port = port
        self.clients: list[_Client] = []
        self.game: Game | None = None
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._handle, self.host, self.port
        )

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        for c in self.clients:
            c.writer.close()
        self.clients.clear()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        c = _Client(reader, writer)
        while True:
            raw = await reader.readline()
            if not raw:
                break
            msg = Message.from_json(raw.decode().strip())
            await self._on_msg(c, msg)
        self.clients = [x for x in self.clients if x is not c]
        await self._broadcast(Message.player_list(self._player_list()))

    async def _on_msg(self, c: _Client, msg: Message) -> None:
        if msg.type == MessageType.JOIN:
            c.name = msg.data.get("name", "?")
            c.idx = len(self.clients)
            self.clients.append(c)
            await self._send(c, Message.joined(c.idx))
            await self._broadcast(Message.player_list(self._player_list()))

        elif msg.type == MessageType.START_GAME and c.idx == 0:
            names = [x.name for x in self.clients]
            self.game = Game(names, human_idx=-1)
            await self._broadcast_state()

        elif msg.type == MessageType.GUESS and self.game:
            d = msg.data
            correct = self.game.guess(d["target_idx"], d["card_idx"],
                                      Suit(d["suit"]), d["number"])
            if correct:
                self.game.next_turn()
            await self._broadcast(Message.guess_result(correct, self.game.last_result or ""))
            await self._broadcast_state()

        elif msg.type == MessageType.FLIP_OWN and self.game:
            self.game.flip_card(c.idx, msg.data["card_idx"])
            self.game.next_turn()
            await self._broadcast_state()

        if self.game and self.game.is_over:
            await self._broadcast(Message.game_over(self.game.winner.name))

    async def _send(self, c: _Client, msg: Message) -> None:
        try:
            c.writer.write((msg.to_json() + "\n").encode())
            await c.writer.drain()
        except ConnectionError:
            pass

    async def _broadcast(self, msg: Message) -> None:
        for c in self.clients:
            await self._send(c, msg)

    def _player_list(self) -> list[dict]:
        return [{"name": c.name, "idx": c.idx, "ready": c.idx == 0} for c in self.clients]

    async def _broadcast_state(self) -> None:
        if not self.game:
            return
        await self._broadcast(Message.game_state(self._build_state()))

    def _build_state(self) -> dict:
        if not self.game:
            return {}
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
                for p in self.game.players
            ],
            "current_turn": self.game.current_turn,
            "last_result": self.game.last_result,
            "is_over": self.game.is_over,
            "winner": self.game.winner.name if self.game.winner else None,
        }


class _Client:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer
        self.name = ""
        self.idx = -1
