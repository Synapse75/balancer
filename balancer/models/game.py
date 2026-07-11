from balancer.engine.ai import ai_guess
from balancer.models.card import Suit
from balancer.models.deck import Deck
from balancer.models.player import Player


class Game:
    def __init__(self, player_names: list[str], human_idx: int = -1) -> None:
        if len(player_names) not in (3, 4):
            raise ValueError("Need 3 or 4 players")
        self.deck = Deck()
        hands = self.deck.deal(len(player_names))
        self.players = [
            Player(name=name, hand=hand)
            for name, hand in zip(player_names, hands)
        ]
        self.human_idx = human_idx
        self.current_turn = 0
        self.last_result: str | None = None

    @property
    def is_human_turn(self) -> bool:
        return self.current_turn == self.human_idx

    @property
    def active_players(self) -> list[Player]:
        return [p for p in self.players if p.is_alive]

    @property
    def current_player(self) -> Player:
        return self.players[self.current_turn]

    @property
    def is_over(self) -> bool:
        return len(self.active_players) <= 1

    @property
    def winner(self) -> Player | None:
        if not self.is_over:
            return None
        return self.active_players[0] if self.active_players else None

    def flip_card(self, player_idx: int, card_idx: int) -> bool:
        self.players[player_idx].hand[card_idx].flip()
        if not self.players[player_idx].face_down_cards:
            self.players[player_idx].is_alive = False
            return True
        return False

    def next_turn(self) -> None:
        while True:
            self.current_turn = (self.current_turn + 1) % len(self.players)
            if self.players[self.current_turn].is_alive:
                break

    def guess(self, target_idx: int, card_index: int, guessed_suit: Suit, guessed_number: int) -> bool:
        target = self.players[target_idx]
        target_card = target.hand[card_index]
        correct = target_card.suit == guessed_suit and target_card.number == guessed_number
        if correct:
            eliminated = self.flip_card(target_idx, card_index)
            self.last_result = f"Correct! {target.name}'s card #{card_index + 1} is {guessed_suit.value}{guessed_number}"
            if eliminated:
                self.last_result += f" | {target.name} is eliminated!"
        else:
            self.last_result = f"Wrong! {self.current_player.name} must flip one of their own cards"
        return correct

    def calc_ai_guess(self) -> tuple | None:
        return ai_guess(
            self.current_turn,
            [p.hand for p in self.players],
            [p.is_alive for p in self.players],
        )

    def exec_ai_guess(self, target_idx: int, card_index: int, guessed_suit: Suit, guessed_number: int) -> bool:
        correct = self.guess(target_idx, card_index, guessed_suit, guessed_number)
        if not correct:
            ai_player = self.players[self.current_turn]
            face_down = [i for i, c in enumerate(ai_player.hand) if c.is_face_down]
            if face_down:
                leftmost = min(face_down)
                rightmost = max(face_down)
                hand_size = len(ai_player.hand)
                idx = rightmost if leftmost + 1 > hand_size - rightmost else leftmost
                eliminated = self.flip_card(self.current_turn, idx)
                self.last_result = f"{ai_player.name} flipped a card"
                if eliminated:
                    self.last_result += f" | {ai_player.name} is eliminated!"
        return correct

    def ai_play_turn(self) -> bool:
        result = self.calc_ai_guess()
        if result is None:
            return False
        return self.exec_ai_guess(*result)
