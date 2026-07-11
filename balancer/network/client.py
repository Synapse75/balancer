from __future__ import annotations

import asyncio
import logging

from balancer.network.protocol import Message

logger = logging.getLogger(__name__)


class LanClient:
    def __init__(self) -> None:
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.player_idx: int = -1
        self._buffer: asyncio.Queue[Message] = asyncio.Queue()

    async def connect(self, host: str, port: int = 12345, name: str = "Player") -> None:
        self.reader, self.writer = await asyncio.open_connection(host, port)
        await self.send(Message.join(name))
        reply = await self._read_one()
        self.player_idx = reply.data.get("player_idx", -1)

    async def send(self, msg: Message) -> None:
        if self.writer:
            self.writer.write((msg.to_json() + "\n").encode())
            await self.writer.drain()

    async def read(self) -> Message:
        raw = await self.reader.readline()
        if not raw:
            raise ConnectionError("Connection closed")
        return Message.from_json(raw.decode().strip())

    async def _read_one(self) -> Message:
        raw = await self.reader.readline()
        return Message.from_json(raw.decode().strip())

    async def close(self) -> None:
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
