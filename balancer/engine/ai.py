import random

from balancer.models.card import Suit, CardState


def all_card_pairs() -> list[tuple[Suit, int]]:
    return [(s, n) for s in [Suit.RED, Suit.BLUE] for n in range(1, 13)]


def _sort_key(pair: tuple[Suit, int]) -> tuple:
    return (pair[1], 0 if pair[0] == Suit.BLUE else 1)


def _pick_position(
    hand: list,
    guessed_suit: Suit,
    guessed_num: int,
    remaining_sorted: list[tuple[Suit, int]],
) -> int:
    positions = [i for i, c in enumerate(hand) if c.is_face_down]
    if len(positions) <= 1:
        return positions[0]

    if (guessed_suit, guessed_num) == remaining_sorted[0]:
        return positions[0]
    if (guessed_suit, guessed_num) == remaining_sorted[-1]:
        return positions[-1]

    for i, (s, n) in enumerate(remaining_sorted):
        if s == guessed_suit and n == guessed_num:
            pct = i / max(len(remaining_sorted) - 1, 1)
            return positions[round(pct * (len(positions) - 1))]

    return random.choice(positions)


def ai_guess(
    ai_idx: int,
    player_hands: list[list],
    player_alive: list[bool],
) -> tuple[int, int, Suit, int] | None:
    opponents = [i for i in range(len(player_hands)) if i != ai_idx and player_alive[i]]
    if not opponents:
        return None

    known = set()
    for p_idx, hand in enumerate(player_hands):
        for c in hand:
            if c.state == CardState.FACE_UP or p_idx == ai_idx:
                known.add((c.suit, c.number))

    remaining = [p for p in all_card_pairs() if p not in known]
    remaining.sort(key=_sort_key)

    if not remaining:
        return None

    candidates: list[tuple[Suit, int, int]] = []
    for i, opp_idx in enumerate(opponents):
        if i < len(remaining):
            candidates.append((remaining[i][0], remaining[i][1], opp_idx))
        if i + 1 <= len(remaining):
            candidates.append((remaining[-(i + 1)][0], remaining[-(i + 1)][1], opp_idx))

    global_min = remaining[0]
    global_max = remaining[-1]

    final_guess: list[tuple[Suit, int, int]] = []
    for suit, num, opp_idx in candidates:
        if (suit, num) == global_min and suit == Suit.BLUE:
            final_guess.append((suit, num, opp_idx))
        elif (suit, num) == global_max and suit == Suit.RED:
            final_guess.append((suit, num, opp_idx))

    if not final_guess:
        final_guess = [random.choice(candidates)]

    owner_set = set(c[2] for c in final_guess)
    if len(owner_set) == 1:
        target_idx = final_guess[0][2]
        chosen = final_guess[0]
    else:
        fd_counts = {}
        for c in final_guess:
            opp = c[2]
            fd_counts[opp] = len([card for card in player_hands[opp] if card.is_face_down])
        max_fd = max(fd_counts.values())
        tied = [o for o, fd in fd_counts.items() if fd == max_fd]
        target_idx = random.choice(tied)
        candidates_for_target = [c for c in final_guess if c[2] == target_idx]
        chosen = random.choice(candidates_for_target)

    target_suit, target_num, target_idx = chosen
    hand = player_hands[target_idx]
    positions = [i for i, c in enumerate(hand) if c.is_face_down]

    if not positions:
        return None

    picked_pos = _pick_position(hand, target_suit, target_num, remaining)
    return target_idx, picked_pos, target_suit, target_num
