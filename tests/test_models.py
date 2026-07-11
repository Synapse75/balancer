from balancer.models import Card, CardState, Suit, Deck, Player
from balancer.models.game import Game


def test_deck_size():
    deck = Deck()
    assert len(deck.cards) == 24
    reds = [c for c in deck.cards if c.suit == Suit.RED]
    blues = [c for c in deck.cards if c.suit == Suit.BLUE]
    assert len(reds) == 12
    assert len(blues) == 12


def test_deal_3_players():
    deck = Deck()
    hands = deck.deal(3)
    assert len(hands) == 3
    for hand in hands:
        assert len(hand) == 8
        sorted_hand = sorted(hand, key=lambda c: (c.number, 0 if c.suit == Suit.BLUE else 1))
        assert hand == sorted_hand


def test_player_flip():
    deck = Deck()
    hand = deck.deal(1)[0]
    player = Player(name="Test", hand=hand)
    assert all(c.is_face_down for c in player.hand)
    card = player.flip_one_face_down()
    assert card is not None
    assert card.state == CardState.FACE_UP
    assert len(player.face_up_cards) == 1
    assert len(player.face_down_cards) == len(hand) - 1


def test_player_out_when_all_flipped():
    player = Player(name="Test", hand=[Card(Suit.RED, 1)])
    card = player.flip_one_face_down()
    assert card is not None
    assert not player.is_alive
    assert player.face_down_cards == []


def test_game_init_3_players():
    game = Game(["Alice", "Bob", "Charlie"])
    assert len(game.players) == 3
    assert all(len(p.hand) == 8 for p in game.players)
    assert not game.is_over


def test_guess_correct_flips_target():
    game = Game(["Alice", "Bob", "Charlie"])
    target_idx = 1
    card_index = 0
    card = game.players[target_idx].hand[card_index]
    result = game.guess(target_idx, card_index, card.suit, card.number)
    assert result is True
    assert game.players[target_idx].hand[card_index].state == CardState.FACE_UP


def test_guess_wrong_returns_false():
    game = Game(["Alice", "Bob", "Charlie"])
    result = game.guess(1, 0, Suit.RED, 99)
    assert result is False
    assert game.last_result is not None and "Wrong" in game.last_result


def test_elimination_when_all_flipped():
    game = Game(["Alice", "Bob", "Charlie"])
    target = game.players[1]
    for i in range(len(target.hand)):
        game.flip_card(1, i)
    assert not target.is_alive
    assert target not in game.active_players
