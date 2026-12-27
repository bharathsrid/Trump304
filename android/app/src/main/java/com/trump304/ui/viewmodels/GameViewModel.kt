package com.trump304.ui.viewmodels

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.trump304.data.models.GamePhase
import com.trump304.data.models.GameState
import com.trump304.data.repository.GameRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

data class GameUiState(
    val gameState: GameState = GameState(),
    val phase: GamePhase = GamePhase.WAITING,
    val selectedCard: String? = null,
    val selectedTrumpSuit: String? = null,
    val bidAmount: Int = 150,
    val bidRound: Int = 1,
    val showTrumpSelector: Boolean = false,
    val showScoreDialog: Boolean = false,
    val lastEvent: Map<String, Any>? = null,
    val error: String? = null,
    val trickWinnerText: String? = null,
    val trickWinnerCards: List<Pair<Int, String>> = emptyList(),
    val trickWinnerSeat: Int? = null,
    val newCardText: String? = null,
    val newCardCards: List<String> = emptyList(),
    val pendingNewCards: List<String> = emptyList(),
    val trumpRevealCard: String? = null,
)

@HiltViewModel
class GameViewModel @Inject constructor(
    private val repository: GameRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(GameUiState())
    val uiState: StateFlow<GameUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            repository.gameState.collect { state ->
                val prev = _uiState.value.gameState
                val prevPhase = _uiState.value.phase

                // Round-aware bid amount: reset when round changes or out of bounds
                val round = state.bid_round
                val minBid = state.bid_min
                val maxBid = state.bid_max
                val currentBidAmount = _uiState.value.bidAmount

                // Fresh game started (e.g. after "Next Game") — clear local selections
                val freshGame = state.phase == "BIDDING" && prevPhase != GamePhase.BIDDING

                val adjustedBid = when {
                    freshGame -> minBid
                    round != _uiState.value.bidRound -> minBid
                    currentBidAmount < minBid || currentBidAmount > maxBid -> minBid
                    else -> currentBidAmount
                }

                // Trump just got revealed — show the trump card to everyone
                val justRevealed = !prev.trump_revealed && state.trump_revealed

                _uiState.value = _uiState.value.copy(
                    gameState = state,
                    phase = GamePhase.from(state.phase),
                    bidAmount = adjustedBid,
                    bidRound = round,
                    selectedCard = if (freshGame) null else _uiState.value.selectedCard,
                    selectedTrumpSuit = if (freshGame) null else _uiState.value.selectedTrumpSuit,
                    trumpRevealCard = if (justRevealed) state.trump_card else null,
                )
            }
        }

viewModelScope.launch {
            repository.wsMessages.collect { message ->
                val gameState = repository.parseGameState(message)
                if (gameState != null) {
                    repository.updateGameState(gameState)
                    _uiState.value = _uiState.value.copy(error = null)
                } else {
                    val trickResult = repository.parseTrickResult(message)
                    if (trickResult != null) {
                        val gs = repository.gameState.value
                        val winnerName = gs.players.find { it.seat == trickResult.winnerSeat }?.name ?: "Player ${trickResult.winnerSeat}"
                        val mySeat = gs.your_seat
                        val myDraws = trickResult.draws.filter { it.first == mySeat }.map { it.second }
                        _uiState.value = _uiState.value.copy(
                            trickWinnerText = "$winnerName won this turn! (+${trickResult.points} pts)",
                            trickWinnerCards = trickResult.cards,
                            trickWinnerSeat = trickResult.winnerSeat,
                            pendingNewCards = myDraws,
                            newCardText = null,
                            newCardCards = emptyList(),
                        )
                    } else {
                        val error = repository.parseError(message)
                        if (error != null) {
                            if (error.shouldReconnect) {
                                repository.requestReconnect()
                            } else {
                                _uiState.value = _uiState.value.copy(error = error.message)
                            }
                        }
                    }
                }
            }
        }
    }

    fun selectCard(cardId: String) {
        val current = _uiState.value.selectedCard
        _uiState.value = _uiState.value.copy(
            selectedCard = if (current == cardId) null else cardId
        )
    }

    // Bidding
    fun setBidAmount(amount: Int) {
        val gs = _uiState.value.gameState
        _uiState.value = _uiState.value.copy(
            bidAmount = amount.coerceIn(gs.bid_min, gs.bid_max)
        )
    }

    fun placeBid() {
        repository.placeBid(_uiState.value.bidAmount)
    }

    fun passBid() {
        repository.passBid()
    }

    // Trump selection
    fun showTrumpSelector() {
        _uiState.value = _uiState.value.copy(showTrumpSelector = true)
    }

    fun selectTrumpSuit(suit: String) {
        _uiState.value = _uiState.value.copy(selectedTrumpSuit = suit)
    }

    fun confirmTrumpSelection() {
        val suit = _uiState.value.selectedTrumpSuit ?: return
        val card = _uiState.value.selectedCard ?: return
        repository.selectTrump(suit, card)
        _uiState.value = _uiState.value.copy(
            showTrumpSelector = false,
            selectedTrumpSuit = null,
            selectedCard = null,
        )
    }

    // Card exchange (3-player)
    fun exchangeCards(cards: List<String>) {
        repository.exchangeCards(cards)
    }

    fun skipExchange() {
        repository.skipExchange()
    }

    // Play
    fun playSelectedCard() {
        val card = _uiState.value.selectedCard ?: return
        repository.playCard(card)
        _uiState.value = _uiState.value.copy(selectedCard = null)
    }

    fun askTrump() {
        repository.askTrump()
    }

    fun revealTrump() {
        repository.revealTrump()
    }

    fun nextGame() {
        repository.nextGame()
    }

    fun dismissScoreDialog() {
        _uiState.value = _uiState.value.copy(showScoreDialog = false)
    }

    fun syncGameState() {
        repository.syncGameState()
    }

    fun clearTrickWinner() {
        val pending = _uiState.value.pendingNewCards
        _uiState.value = _uiState.value.copy(
            trickWinnerText = null,
            trickWinnerCards = emptyList(),
            trickWinnerSeat = null,
            pendingNewCards = emptyList(),
            newCardText = if (pending.isNotEmpty()) "New card drawn!" else null,
            newCardCards = pending,
        )
    }

    fun clearNewCard() {
        _uiState.value = _uiState.value.copy(
            newCardText = null,
            newCardCards = emptyList(),
        )
    }

    fun clearTrumpReveal() {
        _uiState.value = _uiState.value.copy(trumpRevealCard = null)
    }

    override fun onCleared() {
        // Do NOT disconnect — repository is a singleton shared with other ViewModels.
        // Disconnect only when explicitly leaving the game.
    }
}
