package com.trump304.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun BidSelector(
    currentBid: Int?,
    bidAmount: Int,
    minBid: Int = 150,
    maxBid: Int = 190,
    bidRound: Int = 1,
    isMyTurn: Boolean,
    onBidChanged: (Int) -> Unit,
    onBid: () -> Unit,
    onPass: () -> Unit,
    modifier: Modifier = Modifier,
    error: String? = null,
) {
    val roundLabel = when (bidRound) {
        2 -> "Round 2 \u2014 bids $minBid\u2013$maxBid"
        3 -> "Final Round \u2014 bid 304"
        else -> "Round 1 \u2014 bids $minBid\u2013$maxBid"
    }

    Column(
        modifier = modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = roundLabel,
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.secondary,
        )
        Spacer(modifier = Modifier.height(8.dp))

        if (currentBid != null) {
            Text(
                text = "Current bid: $currentBid",
                style = MaterialTheme.typography.titleMedium,
            )
            Spacer(modifier = Modifier.height(8.dp))
        }

        if (isMyTurn) {
            Text(
                text = "Min: $minBid",
                style = MaterialTheme.typography.bodySmall,
            )

            Text(
                text = "Your bid: $bidAmount",
                fontSize = 32.sp,
                color = MaterialTheme.colorScheme.secondary,
            )

            Spacer(modifier = Modifier.height(8.dp))

            if (maxBid > minBid) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = { onBidChanged((bidAmount - 10).coerceAtLeast(minBid)) },
                        enabled = bidAmount > minBid,
                    ) {
                        Text("-10")
                    }

                    Button(
                        onClick = { onBidChanged((bidAmount + 10).coerceAtMost(maxBid)) },
                        enabled = bidAmount < maxBid,
                    ) {
                        Text("+10")
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Button(
                    onClick = onBid,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                    ),
                    enabled = bidAmount >= minBid && bidAmount <= maxBid,
                ) {
                    Text("Bid $bidAmount")
                }

                OutlinedButton(onClick = onPass) {
                    Text("Pass")
                }
            }

            if (error != null) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = error,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        } else {
            Text(
                text = "Waiting for other players to bid...",
                color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f),
            )
        }
    }
}
