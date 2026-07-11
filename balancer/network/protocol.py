from __future__ import annotations

import json
from enum import Enum


class MessageType(str, Enum):
    # Client → Server
    JOIN = "join"
    CREATE_ROOM = "create_room"
    START_GAME = "start_game"
    GUESS = "guess"
    FLIP_OWN = "flip_own"
    LEAVE = "leave"

    # Server → Client
    ROOM_CREATED = "room_created"
    JOINED = "joined"
    PLAYER_LIST = "player_list"
    GAME_STATE = "game_state"
    GUESS_RESULT = "guess_result"
    GAME_OVER = "game_over"
    ERROR = "error"


class Message:
    def __init__(self, type: MessageType, data: dict | None = None) -> None:
        self.type = type
        self.data = data or {}

    def to_json(self) -> str:
        return json.dumps({"type": self.type.value, "data": self.data})

    @staticmethod
    def from_json(raw: str) -> Message:
        obj = json.loads(raw)
        return Message(MessageType(obj["type"]), obj.get("data", {}))

    @staticmethod
    def join(player_name: str) -> Message:
        return Message(MessageType.JOIN, {"name": player_name})

    @staticmethod
    def create_room(room_name: str) -> Message:
        return Message(MessageType.CREATE_ROOM, {"room_name": room_name})

    @staticmethod
    def start_game() -> Message:
        return Message(MessageType.START_GAME)

    @staticmethod
    def guess(target_idx: int, card_idx: int, suit: str, number: int) -> Message:
        return Message(MessageType.GUESS, {
            "target_idx": target_idx,
            "card_idx": card_idx,
            "suit": suit,
            "number": number,
        })

    @staticmethod
    def flip_own(card_idx: int) -> Message:
        return Message(MessageType.FLIP_OWN, {"card_idx": card_idx})

    @staticmethod
    def leave() -> Message:
        return Message(MessageType.LEAVE)

    @staticmethod
    def game_state(state: dict) -> Message:
        return Message(MessageType.GAME_STATE, state)

    @staticmethod
    def guess_result(correct: bool, message: str) -> Message:
        return Message(MessageType.GUESS_RESULT, {"correct": correct, "message": message})

    @staticmethod
    def game_over(winner: str) -> Message:
        return Message(MessageType.GAME_OVER, {"winner": winner})

    @staticmethod
    def joined(player_idx: int) -> Message:
        return Message(MessageType.JOINED, {"player_idx": player_idx})

    @staticmethod
    def room_created(room_name: str) -> Message:
        return Message(MessageType.ROOM_CREATED, {"room_name": room_name})

    @staticmethod
    def player_list(players: list[dict]) -> Message:
        return Message(MessageType.PLAYER_LIST, {"players": players})

    @staticmethod
    def error(msg: str) -> Message:
        return Message(MessageType.ERROR, {"message": msg})
