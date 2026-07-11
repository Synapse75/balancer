import random

from balancer.models.card import Card, Suit


class Deck:
    def __init__(self) -> None:
        self.cards = [Card(suit, num) for suit in Suit for num in range(1, 13)]

    def shuffle(self) -> None:
        random.shuffle(self.cards)

    def deal(self, num_players: int) -> list[list[Card]]:
        self.shuffle()
        cards_per_player = len(self.cards) // num_players
        hands = []
        for i in range(num_players):
            hand = self.cards[i * cards_per_player : (i + 1) * cards_per_player]
            hand.sort(key=lambda c: (c.number, 0 if c.suit == Suit.BLUE else 1))
            hands.append(hand)
        return hands
