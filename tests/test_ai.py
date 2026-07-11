from balancer.models.game import Game


def test_ai_play_turn_runs():
    game = Game(["Player", "Alpha", "Beta"], human_idx=0)
    game.current_turn = 1
    correct = game.ai_play_turn()
    assert isinstance(correct, bool)


def test_ai_play_turn_wrong_flips_own():
    game = Game(["Player", "Alpha", "Beta"], human_idx=0)
    game.current_turn = 1
    ai = game.players[1]
    before = len([c for c in ai.hand if not c.is_face_down])
    game.ai_play_turn()
    after = len([c for c in ai.hand if not c.is_face_down])
    assert after >= before

