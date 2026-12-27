"""Tests for game state machine — full lifecycle."""

import pytest
from game_logic.game import (
    create_game, join_game, start_game, handle_bid,
    handle_trump_selection, handle_play_card, handle_ask_trump,
    handle_reveal_trump, get_player_view, next_game,
)
from game_logic.models import (
    GameState, GamePhase, Card, Suit, Rank, Player,
)


def test_create_game():
    state, player = create_game(4, "Alice")
    assert state.mode == 4
    assert state.phase == GamePhase.WAITING
    assert len(state.players) == 1
    assert player.name == "Alice"
    assert player.seat == 0
    assert len(state.game_code) == 6


def test_join_game():
    state, _ = create_game(4, "Alice")
    success, player = join_game(state, "Bob")
    assert success
    assert player.name == "Bob"
    assert player.seat == 1
    assert len(state.players) == 2


def test_join_full_game():
    state, _ = create_game(2, "Alice")
    join_game(state, "Bob")
    success, err = join_game(state, "Charlie")
    assert not success
    assert "full" in err.lower()


def test_start_game():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    success, _ = start_game(state)
    assert success
    assert state.phase == GamePhase.BIDDING
    # All players should have 8 cards
    for p in state.players:
        assert len(p.hand) == 8


def test_cannot_start_incomplete():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    success, err = start_game(state)
    assert not success


def test_full_bidding_flow():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    # Bidding: seat left of dealer bids first
    first_bidder = state.bid_turn_seat
    handle_bid(state, first_bidder, 160)

    # Others pass (rounds 1 and 2 — no 200+ bids, so no round 3)
    while state.phase == GamePhase.BIDDING:
        handle_bid(state, state.bid_turn_seat, None)

    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.trumper_seat == first_bidder


def test_full_bidding_flow_three_rounds():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    # Round 1: everyone passes -> dealer forced to 150
    while state.bid_round == 1:
        handle_bid(state, state.bid_turn_seat, None)
    assert state.bid_round == 2
    assert state.current_bid.amount == 150

    # Round 2: one player bids 200, rest pass
    handle_bid(state, state.bid_turn_seat, 200)
    while state.bid_round == 2 and state.phase == GamePhase.BIDDING:
        handle_bid(state, state.bid_turn_seat, None)

    # Round 3 happens; someone bids 304
    assert state.bid_round == 3
    handle_bid(state, state.bid_turn_seat, 304)

    assert state.phase == GamePhase.TRUMP_SELECTION
    assert state.current_bid.amount == 304


def test_bid_round_view_fields():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    view = get_player_view(state, 0)
    assert view["bid_round"] == 1
    assert view["bid_min"] == 150
    assert view["bid_max"] == 190

    handle_bid(state, state.bid_turn_seat, 170)
    view = get_player_view(state, 0)
    assert view["bid_min"] == 180
    assert view["bid_max"] == 190


def test_player_view_hides_trump():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    state.phase = GamePhase.PLAYING
    state.trumper_seat = 0
    state.trump_suit = Suit.HEARTS
    state.trump_card = Card(Suit.HEARTS, Rank.JACK)
    state.trump_revealed = False

    # Non-trumper should not see trump suit
    view = get_player_view(state, 1)
    assert "trump_suit" not in view or view.get("trump_suit") is None
    assert "trump_card" not in view or view.get("trump_card") is None

    # Trumper should see it
    view = get_player_view(state, 0)
    assert view["trump_suit"] == "hearts"
    assert view["trump_card"] == "J_hearts"

    # Once revealed, EVERYONE sees the trump suit and card
    state.trump_revealed = True
    view = get_player_view(state, 1)
    assert view["trump_suit"] == "hearts"
    assert view["trump_card"] == "J_hearts"


def test_player_view_shows_hand():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    view = get_player_view(state, 0)
    assert "your_hand" in view
    assert len(view["your_hand"]) == 8


def test_card_from_id_roundtrip():
    card = Card(Suit.HEARTS, Rank.JACK)
    assert card.id == "J_hearts"
    restored = Card.from_id("J_hearts")
    assert restored == card


def test_card_beats_same_suit():
    j = Card(Suit.SPADES, Rank.JACK)
    nine = Card(Suit.SPADES, Rank.NINE)
    assert j.beats(nine, None, False, Suit.SPADES)
    assert not nine.beats(j, None, False, Suit.SPADES)


def test_card_beats_trump():
    trump7 = Card(Suit.HEARTS, Rank.SEVEN)
    spadeJ = Card(Suit.SPADES, Rank.JACK)
    # Trump beats non-trump when revealed
    assert trump7.beats(spadeJ, Suit.HEARTS, True, Suit.SPADES)
    # But not when hidden
    assert not trump7.beats(spadeJ, Suit.HEARTS, False, Suit.SPADES)


def test_next_game_rotates_dealer():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    old_dealer = state.dealer_seat
    state.phase = GamePhase.SCORING  # Simulate game end
    success, _ = next_game(state)
    assert success
    assert state.dealer_seat == state.next_seat(old_dealer)
    assert state.phase == GamePhase.BIDDING
    assert state.bid_round == 1


def test_next_game_preserves_cumulative_scores():
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    state.scores = {0: 5, 1: 3, 2: 5, 3: 3}
    state.phase = GamePhase.SCORING
    next_game(state)

    # Cumulative scores carry over into the next game
    assert state.scores == {0: 5, 1: 3, 2: 5, 3: 3}


def _finished_game_with_bid(bid_amount: int, trumper_seat: int = 1):
    """Build a 4-player game at the point of scoring with a given bid."""
    from game_logic.models import Bid
    state, _ = create_game(4, "Alice")
    join_game(state, "Bob")
    join_game(state, "Charlie")
    join_game(state, "Dave")
    start_game(state)

    # Clear hands so spoilt-trump card counting is deterministic
    for p in state.players:
        p.hand = []
    state.phase = GamePhase.PLAYING
    state.trumper_seat = trumper_seat
    state.current_bid = Bid(seat=trumper_seat, amount=bid_amount)
    return state


def test_scoring_low_bid_trumper_wins():
    from game_logic.game import _score_game
    from game_logic.models import Card, Suit, Rank
    state = _finished_game_with_bid(170, trumper_seat=1)
    # Give trumper's team (seats 1 & 3) 172 points (>= 170)
    cards = [
        Card(Suit.HEARTS, Rank.JACK), Card(Suit.SPADES, Rank.JACK),
        Card(Suit.DIAMONDS, Rank.JACK),
        Card(Suit.HEARTS, Rank.NINE), Card(Suit.SPADES, Rank.NINE),
        Card(Suit.DIAMONDS, Rank.NINE),
        Card(Suit.HEARTS, Rank.ACE), Card(Suit.SPADES, Rank.ACE),
    ]
    state.tricks_won = {1: cards}

    result = _score_game(state)
    assert result["trumper_won"] is True
    assert result["points_awarded"] == 5
    assert state.scores[1] == 5
    assert state.scores[3] == 5
    assert state.scores[0] == 0


def test_scoring_low_bid_trumper_loses_each_opponent_gets_3():
    from game_logic.game import _score_game
    state = _finished_game_with_bid(170, trumper_seat=1)
    # No points for trumper's team -> loses

    result = _score_game(state)
    assert result["trumper_won"] is False
    assert result["points_awarded"] == 3
    # EACH opponent (seats 0 and 2) gets 3 points
    assert state.scores[0] == 3
    assert state.scores[2] == 3
    assert state.scores[1] == 0
    assert state.scores[3] == 0


def test_scoring_200_bid_trumper_loses_each_opponent_gets_5():
    from game_logic.game import _score_game
    state = _finished_game_with_bid(200, trumper_seat=1)

    result = _score_game(state)
    assert result["points_awarded"] == 5
    assert state.scores[0] == 5
    assert state.scores[2] == 5


def test_scoring_304_bid_trumper_wins_9():
    from game_logic.game import _score_game
    from game_logic.models import Card, Suit, Rank
    state = _finished_game_with_bid(304, trumper_seat=1)

    # Trump is spades; trump card (7 of spades) was never revealed
    state.trump_suit = Suit.SPADES
    state.trump_card = Card(Suit.SPADES, Rank.SEVEN)
    state.trump_revealed = False

    # Trumper team captures ALL 24 point cards = 304 points
    # (J, 9, A, 10, K, Q of every suit)
    team_cards = []
    opposing_cards = [Card(Suit.SPADES, Rank.EIGHT)]  # 8 of spades: 0 pts
    for suit in [Suit.HEARTS, Suit.DIAMONDS, Suit.CLUBS, Suit.SPADES]:
        for rank in [Rank.JACK, Rank.NINE, Rank.ACE, Rank.TEN,
                     Rank.KING, Rank.QUEEN]:
            team_cards.append(Card(suit, rank))
    state.tricks_won = {1: team_cards[:12], 3: team_cards[12:], 0: opposing_cards}

    result = _score_game(state)
    assert result["trumper_won"] is True
    assert result["trumper_points"] == 304
    assert result["points_awarded"] == 9
    assert state.scores[1] == 9
    assert state.scores[3] == 9
    assert state.scores[0] == 0
    assert state.scores[2] == 0


def test_scoring_304_bid_trumper_loses_each_opponent_gets_6():
    from game_logic.game import _score_game
    state = _finished_game_with_bid(304, trumper_seat=1)

    result = _score_game(state)
    assert result["trumper_won"] is False
    assert result["points_awarded"] == 6
    assert state.scores[0] == 6
    assert state.scores[2] == 6


def test_scores_accumulate_across_games():
    from game_logic.game import _score_game
    from game_logic.models import Bid
    state = _finished_game_with_bid(170, trumper_seat=1)

    _score_game(state)  # opponents get 3 each
    next_game(state)
    # Second game: same setup, opponents get 3 each again
    state.phase = GamePhase.PLAYING
    state.trumper_seat = 1
    state.current_bid = Bid(seat=1, amount=170)
    _score_game(state)

    assert state.scores[0] == 6
    assert state.scores[2] == 6
    assert state.games_played == 2
