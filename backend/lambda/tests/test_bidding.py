"""Tests for bidding rules engine — three-round bidding."""

import pytest
from game_logic.bidding import (
    start_bidding, validate_bid, place_bid, get_scoring_points,
    get_bid_limits,
)
from game_logic.models import GameState, GamePhase, Player, Bid


def _make_game(mode: int = 4) -> GameState:
    state = GameState(game_code="TEST01", mode=mode, phase=GamePhase.DEALING)
    for i in range(mode):
        state.players.append(Player(
            player_id=f"p{i}", name=f"Player {i}", seat=i,
        ))
    state.dealer_seat = 0
    return state


def _pass_round(state: GameState) -> None:
    """Have every player pass the current round."""
    for seat in sorted(p.seat for p in state.players):
        state.bid_turn_seat = seat
        place_bid(state, seat, None)


def test_start_bidding():
    state = _make_game()
    start_bidding(state)
    assert state.phase == GamePhase.BIDDING
    assert state.bid_round == 1
    # First bidder should be seat 1 (left of dealer at seat 0)
    assert state.bid_turn_seat == 1


def test_minimum_bid():
    state = _make_game()
    start_bidding(state)
    # Bid below minimum
    valid, err = validate_bid(state, 1, 140)
    assert not valid
    assert "150" in err


def test_bid_must_be_multiple_of_10():
    state = _make_game()
    start_bidding(state)
    valid, err = validate_bid(state, 1, 155)
    assert not valid
    assert "multiple" in err


def test_valid_bid():
    state = _make_game()
    start_bidding(state)
    valid, err = validate_bid(state, 1, 150)
    assert valid


def test_bid_must_exceed_current():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    # Next bidder (seat 2) tries to bid 150 — too low
    valid, err = validate_bid(state, 2, 150)
    assert not valid


def test_pass_is_valid():
    state = _make_game()
    start_bidding(state)
    valid, _ = validate_bid(state, 1, None)
    assert valid


def test_cannot_bid_twice_in_same_round():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    state.bid_turn_seat = 1  # Force turn back to seat 1
    valid, err = validate_bid(state, 1, 170)
    assert not valid


def test_wrong_turn():
    state = _make_game()
    start_bidding(state)
    valid, err = validate_bid(state, 2, 150)
    assert not valid
    assert "Not your turn" in err


def test_forced_dealer_bid():
    """If everyone passes round 1, dealer is forced to bid minimum."""
    state = _make_game()
    start_bidding(state)
    # All 4 players pass round 1
    _pass_round(state)
    # Dealer forced to 150, then round 2 begins
    assert state.bid_round == 2
    assert state.current_bid.seat == 0  # dealer
    assert state.current_bid.amount == 150
    # All pass round 2 — no round 3, bidding concludes
    _pass_round(state)
    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.trumper_seat == 0  # dealer
    assert state.current_bid.amount == 150


def test_cannot_overbid_partner_normally():
    """In 4-player round 1, cannot overbid partner without opponent overbidding first."""
    state = _make_game(4)
    start_bidding(state)
    # Seat 1 bids 160
    place_bid(state, 1, 160)
    # Seat 2 passes
    state.bid_turn_seat = 2
    place_bid(state, 2, None)
    # Seat 3 (partner of seat 1) tries to overbid
    state.bid_turn_seat = 3
    valid, err = validate_bid(state, 3, 170)
    assert not valid
    assert "partner" in err.lower()


def test_scoring_tokens_low_bid():
    win, lose = get_scoring_points(150)
    assert win == 5
    assert lose == 3


def test_scoring_tokens_high_bid():
    win, lose = get_scoring_points(200)
    assert win == 6
    assert lose == 5


def test_scoring_tokens_304():
    win, lose = get_scoring_points(304)
    assert win == 9
    assert lose == 6


def test_max_bid_validation():
    state = _make_game()
    start_bidding(state)
    # 304 is not allowed in round 1
    valid, err = validate_bid(state, 1, 304)
    assert not valid
    valid, err = validate_bid(state, 1, 310)
    assert not valid


# ---- Round-based bidding tests ----

def test_round1_rejects_200_plus():
    state = _make_game()
    start_bidding(state)
    valid, err = validate_bid(state, 1, 200)
    assert not valid
    valid, err = validate_bid(state, 1, 190)
    assert valid


def test_round2_starts_after_round1():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)  # round 1: seat 1 bids
    state.bid_turn_seat = 2
    place_bid(state, 2, None)
    state.bid_turn_seat = 3
    place_bid(state, 3, None)
    state.bid_turn_seat = 0
    place_bid(state, 0, None)
    # Round 1 done -> round 2 starts
    assert state.bid_round == 2
    assert state.bid_turn_seat == 1
    # Round 2 bids start at 200
    valid, err = validate_bid(state, 1, 190)
    assert not valid
    valid, err = validate_bid(state, 1, 200)
    assert valid


def test_round2_all_pass_skips_round3():
    """If everyone passes round 2, round 3 must not happen."""
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    assert state.bid_round == 2
    _pass_round(state)
    # No round 3 — round 1 winner stands
    assert state.bid_round == 2
    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.trumper_seat == 1
    assert state.current_bid.amount == 160


def test_round3_happens_after_round2_bid():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    # Round 2: seat 2 bids 200, others pass
    place_bid(state, 1, None)
    state.bid_turn_seat = 2
    place_bid(state, 2, 200)
    state.bid_turn_seat = 3
    place_bid(state, 3, None)
    state.bid_turn_seat = 0
    place_bid(state, 0, None)
    assert state.bid_round == 3
    # Round 3: only 304 is allowed
    valid, err = validate_bid(state, 1, 200)
    assert not valid
    valid, err = validate_bid(state, 1, 304)
    assert valid


def test_round3_all_pass_round2_winner_stands():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    # Round 2: seat 2 bids 250, others pass
    place_bid(state, 1, None)
    state.bid_turn_seat = 2
    place_bid(state, 2, 250)
    for seat in [3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    assert state.bid_round == 3
    # Round 3: all pass
    _pass_round(state)
    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.trumper_seat == 2
    assert state.current_bid.amount == 250


def test_round3_304_wins_immediately():
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 160)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    # Round 2: seat 3 bids 200
    place_bid(state, 1, None)
    state.bid_turn_seat = 2
    place_bid(state, 2, None)
    state.bid_turn_seat = 3
    place_bid(state, 3, 200)
    state.bid_turn_seat = 0
    place_bid(state, 0, None)
    assert state.bid_round == 3
    # Round 3: seat 1 passes, seat 2 bids 304 — bidding ends immediately
    place_bid(state, 1, None)
    assert state.bid_turn_seat == 2
    place_bid(state, 2, 304)
    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.trumper_seat == 2
    assert state.current_bid.amount == 304


def test_round2_max_bid_300_ends_round():
    state = _make_game()
    start_bidding(state)
    _pass_round(state)  # round 1: all pass, dealer forced 150
    assert state.bid_round == 2
    # Round 2: first bidder jumps to 300 — no one can raise, go to round 3
    place_bid(state, state.bid_turn_seat, 300)
    assert state.bid_round == 3
    assert state.current_bid.amount == 300


def test_passed_player_can_bid_in_round2():
    """A player who passed round 1 can still bid 200+ in round 2."""
    state = _make_game()
    start_bidding(state)
    place_bid(state, 1, 170)
    # Seat 2 passes round 1
    state.bid_turn_seat = 2
    place_bid(state, 2, None)
    for seat in [3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    assert state.bid_round == 2
    # Seat 2 bids 200 in round 2
    state.bid_turn_seat = 2
    valid, err = validate_bid(state, 2, 200)
    assert valid
    place_bid(state, 2, 200)
    assert state.current_bid.seat == 2
    assert state.current_bid.amount == 200


def test_bid_limits_by_round():
    state = _make_game()
    start_bidding(state)
    assert get_bid_limits(state) == (150, 190)
    place_bid(state, 1, 170)
    assert get_bid_limits(state) == (180, 190)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    assert state.bid_round == 2
    assert get_bid_limits(state) == (200, 300)
    place_bid(state, 1, 200)
    assert get_bid_limits(state) == (210, 300)
    for seat in [2, 3, 0]:
        state.bid_turn_seat = seat
        place_bid(state, seat, None)
    assert state.bid_round == 3
    assert get_bid_limits(state) == (304, 304)
