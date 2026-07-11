from __future__ import annotations

import asyncio
import json
import socket

DISCOVERY_PORT = 12346


class RoomBroadcaster:
    def __init__(self, room_name: str, game_port: int) -> None:
        self._room_name = room_name
        self._game_port = game_port
        self._running = False

    async def start(self) -> None:
        self._running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(1)
        while self._running:
            msg = json.dumps({
                "room": self._room_name,
                "port": self._game_port,
            })
            try:
                sock.sendto(msg.encode(), ("255.255.255.255", DISCOVERY_PORT))
            except OSError:
                pass
            await asyncio.sleep(2)
        sock.close()

    def stop(self) -> None:
        self._running = False


class RoomScanner:
    def __init__(self) -> None:
        self.rooms: list[dict] = []
        self._running = False

    async def start(self) -> None:
        self._running = True
        self.rooms.clear()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(0.5)
        try:
            sock.bind(("", DISCOVERY_PORT))
        except OSError:
            pass
        while self._running:
            try:
                data, addr = sock.recvfrom(1024)
                info = json.loads(data.decode())
                ip = addr[0]
                existing = [r for r in self.rooms if r["ip"] == ip]
                info["ip"] = ip
                if existing:
                    existing[0].update(info)
                else:
                    self.rooms.append(info)
            except socket.timeout:
                pass
            await asyncio.sleep(0.3)
        sock.close()

    def stop(self) -> None:
        self._running = False
