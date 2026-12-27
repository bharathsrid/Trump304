"""Bidding rules engine for the 304 card game — three-round bidding.

Round 1: bids 150-190 (multiples of 10), one action per player.
Round 2: bids 200-300 (multiples of 10), one action per player.
Round 3: bid of exactly 304, first to take it wins the bidding.
Round 3 only happens if at least one bid was placed in round 2.
"""

from __future__ import annotations

from typing import Optional
from .models import GameState, Bid, GamePhase

MIN_BID = 150
MAX_BID = 304
BID_STEP = 10
SPECIAL_BID_THRESHOLD = 200

ROUND1_MIN, ROUND1_MAX = 150, 190
ROUND2_MIN, ROUND2_MAX = 200, 300
ROUND3_BID = 304


def start_bidding(state: GameState) -> None:
    """Initialize bidding phase. First bidder is left of dealer."""
    state.phase = GamePhase.BIDDING
    state.bids = []
    state.current_bid = None
    state.bid_round = 1
    state.bid_turn_seat = state.next_seat(state.dealer_seat)


def get_partner_seat(state: GameState, seat: int) -> Optional[int]:
    """Return partner's seat in 4-player mode, None otherwise."""
    if state.mode != 4:
        return None
    return (seat + 2) % 4


def round_range(bid_round: int) -> tuple[int, int]:
    """Return (min, max) allowed bid for a given bidding round."""
    if bid_round == 2:
        return ROUND2_MIN, ROUND2_MAX
    if bid_round == 3:
        return ROUND3_BID, ROUND3_BID
    return ROUND1_MIN, ROUND1_MAX


def _round_bids(state: GameState) -> list[Bid]:
    """Return bids placed in the current round."""
    return [b for b in state.bids if b.round == state.bid_round]


def _player_has_bid_in_round(state: GameState, seat: int) -> bool:
    """Check if a player has already acted in the current round."""
    return any(b.seat == seat for b in _round_bids(state))


def _round_highest(state: GameState) -> int:
    """Return the highest bid amount in the current round, or 0 if none."""
    amounts = [b.amount for b in _round_bids(state) if b.amount is not None]
    return max(amounts) if amounts else 0


def get_bid_limits(state: GameState) -> tuple[int, int]:
    """Return (min, max) bid currently allowed, accounting for the
    highest bid already placed in the current round."""
    lo, hi = round_range(state.bid_round)
    highest = _round_highest(state)
    if highest > 0:
        lo = max(lo, highest + BID_STEP)
    if lo > hi:
        lo = hi  # no legal raise possible — only pass remains
    return lo, hi


def validate_bid(state: GameState, seat: int, amount: Optional[int]) -> tuple[bool, str]:
    """Validate a bid or pass.

    Args:
        state: Current game state
        seat: Seat making the bid
        amount: Bid amount, or None for pass

    Returns:
        (valid, error_message) tuple
    """
    if state.phase != GamePhase.BIDDING:
        return False, "Not in bidding phase"

    if state.bid_turn_seat != seat:
        return False, "Not your turn to bid"

    # Pass is always allowed
    if amount is None:
        return True, ""

    lo, hi = round_range(state.bid_round)
    if amount < lo or amount > hi:
        return False, f"Round {state.bid_round} bids must be between {lo} and {hi}"
    if amount != ROUND3_BID and amount % BID_STEP != 0:
        return False, f"Bid must be a multiple of {BID_STEP}"

    # One action per player per round
    if _player_has_bid_in_round(state, seat):
        return False, "You have already bid or passed this round"

    # Must exceed the highest bid of the current round
    highest = _round_highest(state)
    if highest > 0 and amount <= highest:
        return False, f"Bid must exceed current highest bid of {highest}"

    # Partner overbidding rules apply within round 1 only
    # (rounds 2 and 3 are open — all their bids are 200+)
    if state.bid_round == 1 and state.mode == 4:
        partner = get_partner_seat(state, seat)
        partner_amount = None
        if partner is not None:
            for b in _round_bids(state):
                if b.seat == partner and b.amount is not None:
                    partner_amount = b.amount
                    break
        if partner_amount is not None and amount > partner_amount:
            opponent_overbid_partner = any(
                b.amount is not None and b.amount > partner_amount
                and b.seat != seat and b.seat != partner
                for b in _round_bids(state)
            )
            if not opponent_overbid_partner:
                return False, "Cannot overbid your partner unless an opponent has overbid them"

    return True, ""


def place_bid(state: GameState, seat: int, amount: Optional[int]) -> dict:
    """Place a bid or pass. Returns event dict for broadcasting.

    Assumes validate_bid was called first.
    """
    bid = Bid(seat=seat, amount=amount, round=state.bid_round)
    state.bids.append(bid)

    if amount is not None:
        state.current_bid = bid

    # Determine next bidder or end bidding
    result = _advance_bidding(state)
    return result


def _advance_bidding(state: GameState) -> dict:
    """Advance to next bidder or conclude bidding.

    Returns event information.
    """
    num_players = len(state.players)

    # If the round's maximum bid has been reached, no one can raise — end round
    _, hi = round_range(state.bid_round)
    if _round_highest(state) >= hi:
        return _end_round(state)

    # Find next player in this round who hasn't acted yet
    current = state.bid_turn_seat
    for _ in range(num_players):
        current = state.next_seat(current)
        if not _player_has_bid_in_round(state, current):
            state.bid_turn_seat = current
            return {"next_bidder": current, "bid_round": state.bid_round}

    # Everyone has acted in this round
    return _end_round(state)


def _end_round(state: GameState) -> dict:
    """Handle the end of a bidding round.

    Round 1 -> always start round 2 (at 200).
    Round 2 -> if a bid was placed, start round 3 (304 only);
              if everyone passed, conclude bidding (no round 3).
    Round 3 -> conclude bidding.
    """
    if state.bid_round == 1:
        # No one bid in round 1 — dealer is forced to bid the minimum
        if _round_highest(state) == 0:
            forced_bid = Bid(seat=state.dealer_seat, amount=MIN_BID, round=1)
            state.bids.append(forced_bid)
            state.current_bid = forced_bid

        state.bid_round = 2
        state.bid_turn_seat = state.next_seat(state.dealer_seat)
        return {"bid_round": 2, "next_bidder": state.bid_turn_seat}

    if state.bid_round == 2:
        if _round_highest(state) == 0:
            # Everyone passed round 2 — no round 3, round 1 result stands
            return _conclude_bidding(state)

        state.bid_round = 3
        state.bid_turn_seat = state.next_seat(state.dealer_seat)
        return {"bid_round": 3, "next_bidder": state.bid_turn_seat}

    return _conclude_bidding(state)


def _conclude_bidding(state: GameState) -> dict:
    """Conclude bidding phase and determine trumper."""
    state.trumper_seat = state.current_bid.seat
    state.phase = GamePhase.TRUMP_SELECTION

    return {
        "bidding_complete": True,
        "trumper_seat": state.trumper_seat,
        "bid": state.current_bid.amount,
    }


def get_scoring_points(bid_amount: int) -> tuple[int, int]:
    """Return (win_points, lose_points_per_opponent) based on bid range.

    Trumper wins: <200 -> 5 pts, 200-300 -> 6 pts, 304 -> 9 pts.
    Trumper loses: each opponent gets <200 -> 3, 200-300 -> 5, 304 -> 6.
    """
    if bid_amount == MAX_BID:
        return 9, 6
    if bid_amount >= SPECIAL_BID_THRESHOLD:
        return 6, 5
    return 5, 3
