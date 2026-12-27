package com.trump304.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.trump304.data.models.GamePhase
import com.trump304.ui.components.*
import com.trump304.ui.viewmodels.GameViewModel

@Composable
fun GameScreen(
    viewModel: GameViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsState()
    val gs = uiState.gameState
    val phase = uiState.phase
    val isMyTurn = gs.turn_seat == gs.your_seat
    val playerNames = gs.players.associate { it.seat to it.name }

    LaunchedEffect(Unit) {
        viewModel.syncGameState()
    }

    // Trick winner banner — auto-clear after 2.5s
    // Trick winner banner — auto-clear after 2.5s, then show new card if any
    LaunchedEffect(uiState.trickWinnerText) {
        if (uiState.trickWinnerText != null) {
            kotlinx.coroutines.delay(2500)
            viewModel.clearTrickWinner()
        }
    }

    // New card banner — shows after trick winner clears, auto-clears after 2.5s
    LaunchedEffect(uiState.newCardText) {
        if (uiState.newCardText != null) {
            kotlinx.coroutines.delay(2500)
            viewModel.clearNewCard()
        }
    }

    // Trump reveal banner — shows the trump card to everyone, auto-clears after 2.5s
    LaunchedEffect(uiState.trumpRevealCard) {
        if (uiState.trumpRevealCard != null) {
            kotlinx.coroutines.delay(2500)
            viewModel.clearTrumpReveal()
        }
    }

    Box(modifier = Modifier.fillMaxSize()) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(8.dp),
    ) {
        // Top bar — game info
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = "Game: ${gs.game_code}",
                style = MaterialTheme.typography.labelMedium,
            )
            Text(
                text = "Trick ${gs.trick_number}",
                style = MaterialTheme.typography.labelMedium,
            )
            if (gs.trump_revealed && gs.trump_suit != null) {
                val suitSymbol = when (gs.trump_suit) {
                    "hearts" -> "\u2665"; "diamonds" -> "\u2666"
                    "clubs" -> "\u2663"; "spades" -> "\u2660"
                    else -> "?"
                }
                val trumpCardRank = gs.trump_card?.substringBefore("_") ?: ""
                Text(
                    text = "Trump: $trumpCardRank $suitSymbol",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.secondary,
                )
            }
        }

        // Score display — show team names with player names
        val trumperPts = gs.team_tricks_points["trumper"] ?: 0
        val opposingPts = gs.team_tricks_points["opposing"] ?: 0
        val trumperSeat = gs.trumper_seat
        val trumperName = if (trumperSeat != null) playerNames[trumperSeat] ?: "?" else "?"
        val opposingNames = gs.players.filter { it.seat != trumperSeat }.joinToString(", ") { it.name }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 4.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            Text("$trumperName (T): $trumperPts pts", style = MaterialTheme.typography.bodySmall)
            gs.current_bid?.let {
                Text("Target: ${it.amount}", style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.secondary)
            }
            Text("$opposingNames: $opposingPts pts", style = MaterialTheme.typography.bodySmall)
        }

        Spacer(modifier = Modifier.height(4.dp))

        // Timer
        TimerBar(isMyTurn = isMyTurn && phase == GamePhase.PLAYING)

        // Revealed trump card — visible to everyone
        if (gs.trump_revealed && gs.trump_card != null) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "Trump Card:",
                    style = MaterialTheme.typography.labelMedium,
                )
                Spacer(modifier = Modifier.width(8.dp))
                CardView(cardId = gs.trump_card)
            }
        }

        // Error display
        if (uiState.error != null) {
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = uiState.error!!,
                color = MaterialTheme.colorScheme.error,
                style = MaterialTheme.typography.bodySmall,
            )
        }

        Spacer(modifier = Modifier.weight(1f))

        // Main play area
        when (phase) {
            GamePhase.BIDDING -> {
                BidSelector(
                    currentBid = gs.current_bid?.amount,
                    bidAmount = uiState.bidAmount,
                    minBid = gs.bid_min,
                    maxBid = gs.bid_max,
                    bidRound = gs.bid_round,
                    isMyTurn = gs.bid_turn_seat == gs.your_seat,
                    onBidChanged = viewModel::setBidAmount,
                    onBid = viewModel::placeBid,
                    onPass = viewModel::passBid,
                    error = uiState.error,
                )
            }

            GamePhase.TRUMP_SELECTION -> {
                if (gs.trumper_seat == gs.your_seat) {
                    TrumpSelectionView(
                        hand = gs.your_hand,
                        selectedSuit = uiState.selectedTrumpSuit,
                        selectedCard = uiState.selectedCard,
                        onSuitSelected = viewModel::selectTrumpSuit,
                        onCardSelected = viewModel::selectCard,
                        onConfirm = viewModel::confirmTrumpSelection,
                    )
                } else {
                    Box(
                        modifier = Modifier.fillMaxWidth(),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text("Waiting for trumper to select trump...")
                    }
                }
            }

            GamePhase.CARD_EXCHANGE -> {
                if (gs.trumper_seat == gs.your_seat) {
                    Text("Exchange 2 cards with center pile or skip")
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = viewModel::skipExchange) {
                            Text("Skip")
                        }
                    }
                } else {
                    Text("Waiting for trumper to exchange cards...")
                }
            }

            GamePhase.PLAYING -> {
                TrickPile(
                    trickCards = gs.current_trick,
                    playerNames = playerNames,
                )

                Spacer(modifier = Modifier.height(8.dp))

                // Determine if player needs to cut (has no calling-suit cards)
                val callingSuitCard = gs.current_trick.firstOrNull()?.card
                val callingSuit = callingSuitCard?.substringAfter("_")
                val hasCallingSuit = callingSuit != null && gs.your_hand.any { it.endsWith("_$callingSuit") }
                val needsToCut = callingSuit != null && !hasCallingSuit

                // Action buttons
                if (isMyTurn) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.Center,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Button(
                            onClick = viewModel::playSelectedCard,
                            enabled = uiState.selectedCard != null,
                        ) {
                            Text("Play Card")
                        }

                        if (needsToCut && !gs.trump_revealed) {
                            Spacer(modifier = Modifier.width(8.dp))
                            if (gs.trumper_seat == gs.your_seat) {
                                OutlinedButton(onClick = viewModel::revealTrump) {
                                    Text("Reveal Trump")
                                }
                            } else {
                                OutlinedButton(onClick = viewModel::askTrump) {
                                    Text("Ask Trump")
                                }
                            }
                        }
                    }
                } else {
                    Box(
                        modifier = Modifier.fillMaxWidth(),
                        contentAlignment = Alignment.Center,
                    ) {
                        val turnPlayer = playerNames[gs.turn_seat] ?: "Player"
                        Text("Waiting for $turnPlayer...")
                    }
                }
            }

            GamePhase.SCORING -> {
                ScoreView(
                    scores = gs.scores,
                    playerNames = playerNames,
                    gamesPlayed = gs.games_played,
                    onNextGame = viewModel::nextGame,
                )
            }

            else -> {
                Box(
                    modifier = Modifier.fillMaxWidth(),
                    contentAlignment = Alignment.Center,
                ) {
                    Text("Loading...")
                }
            }
        }

        Spacer(modifier = Modifier.weight(1f))

        // Player hand at bottom
        HandView(
            cards = gs.your_hand,
            validCards = gs.valid_cards,
            selectedCard = uiState.selectedCard,
            onCardClick = viewModel::selectCard,
            modifier = Modifier.fillMaxWidth(),
        )

        Spacer(modifier = Modifier.height(8.dp))
    }

    // Trick winner banner overlay
    if (uiState.trickWinnerText != null) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Card(
                modifier = Modifier.padding(16.dp),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                ),
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        text = uiState.trickWinnerText!!,
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        uiState.trickWinnerCards.forEach { (seat, cardId) ->
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                val pName = playerNames[seat] ?: "P${seat + 1}"
                                Text(
                                    text = pName,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (seat == uiState.trickWinnerSeat) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f),
                                )
                                Spacer(modifier = Modifier.height(4.dp))
                                CardView(cardId = cardId)
                            }
                        }
                    }
                }
            }
        }
    }

    // New card drawn banner overlay (shows after trick winner)
    if (uiState.newCardText != null) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Card(
                modifier = Modifier.padding(16.dp),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                ),
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        text = uiState.newCardText!!,
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.secondary,
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        uiState.newCardCards.forEach { cardId ->
                            CardView(cardId = cardId)
                        }
                    }
                }
            }
        }
    }

    // Trump reveal banner overlay — shows the trump card to everyone
    if (uiState.trumpRevealCard != null) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Card(
                modifier = Modifier.padding(16.dp),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                ),
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        text = "Trump revealed!",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    CardView(cardId = uiState.trumpRevealCard!!)
                }
            }
        }
    }
    } // end Box
}

@Composable
private fun TrumpSelectionView(
    hand: List<String>,
    selectedSuit: String?,
    selectedCard: String?,
    onSuitSelected: (String) -> Unit,
    onCardSelected: (String) -> Unit,
    onConfirm: () -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("Select Trump Suit", style = MaterialTheme.typography.titleMedium)
        Spacer(modifier = Modifier.height(8.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(
                "hearts" to "\u2665",
                "diamonds" to "\u2666",
                "clubs" to "\u2663",
                "spades" to "\u2660",
            ).forEach { (suit, symbol) ->
                if (selectedSuit == suit) {
                    Button(onClick = { onSuitSelected(suit) }) {
                        Text(symbol, style = MaterialTheme.typography.titleLarge)
                    }
                } else {
                    OutlinedButton(onClick = { onSuitSelected(suit) }) {
                        Text(symbol, style = MaterialTheme.typography.titleLarge)
                    }
                }
            }
        }

        if (selectedSuit != null) {
            Spacer(modifier = Modifier.height(16.dp))
            Text("Select a ${selectedSuit} card to place face-down:")
            Spacer(modifier = Modifier.height(8.dp))

            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                val suitCards = hand.filter { it.endsWith("_$selectedSuit") }
                    .sortedByDescending { cardId ->
                        val rank = cardId.substringBefore("_")
                        when (rank) {
                            "J" -> 30; "9" -> 20; "A" -> 11; "10" -> 10
                            "K" -> 3; "Q" -> 2; else -> 0
                        }
                    }
                suitCards.forEach { cardId ->
                    CardView(
                        cardId = cardId,
                        isSelected = selectedCard == cardId,
                        onClick = { onCardSelected(cardId) },
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        Button(
            onClick = onConfirm,
            enabled = selectedSuit != null && selectedCard != null,
        ) {
            Text("Confirm Trump")
        }
    }
}

@Composable
private fun ScoreView(
    scores: Map<String, Int>,
    playerNames: Map<Int, String>,
    gamesPlayed: Int = 0,
    onNextGame: () -> Unit = {},
) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("Game Over!", style = MaterialTheme.typography.headlineMedium)
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = "Cumulative scores after $gamesPlayed game(s):",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f),
        )
        Spacer(modifier = Modifier.height(8.dp))

        scores.forEach { (seatStr, points) ->
            val seat = seatStr.toIntOrNull() ?: return@forEach
            val name = playerNames[seat] ?: "Player ${seat + 1}"
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(name)
                Text("$points points", color = MaterialTheme.colorScheme.secondary)
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        Button(onClick = onNextGame) {
            Text("Next Game")
        }
    }
}
