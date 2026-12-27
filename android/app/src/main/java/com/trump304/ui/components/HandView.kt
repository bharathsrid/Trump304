package com.trump304.ui.components

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

private val suitOrder = listOf("hearts", "spades", "diamonds", "clubs")
private val rankPoints = mapOf(
    "J" to 30, "9" to 20, "A" to 11, "10" to 10,
    "K" to 3, "Q" to 2, "8" to 0, "7" to 0,
)

@Composable
fun HandView(
    cards: List<String>,
    validCards: List<String>,
    selectedCard: String?,
    onCardClick: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val sortedCards = remember(cards) {
        cards.sortedWith(compareBy<String> { suitOrder.indexOf(it.substringAfter("_")) }
            .thenComparator { a, b ->
                (rankPoints[b.substringBefore("_")] ?: 0) - (rankPoints[a.substringBefore("_")] ?: 0)
            })
    }

    Row(
        modifier = modifier
            .horizontalScroll(rememberScrollState())
            .padding(horizontal = 8.dp),
        horizontalArrangement = Arrangement.spacedBy((-20).dp),
    ) {
        sortedCards.forEach { cardId ->
            val isPlayable = validCards.isEmpty() || cardId in validCards
            CardView(
                cardId = cardId,
                isSelected = cardId == selectedCard,
                isPlayable = isPlayable,
                onClick = if (isPlayable) { { onCardClick(cardId) } } else null,
            )
        }
    }
}
