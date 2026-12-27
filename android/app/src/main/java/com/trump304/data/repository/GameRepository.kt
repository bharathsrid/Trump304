package com.trump304.data.repository

import com.trump304.data.models.GameState
import com.trump304.data.network.RestClient
import com.trump304.data.network.WebSocketClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import javax.inject.Inject
import javax.inject.Singleton

data class WsError(
    val message: String,
    val shouldReconnect: Boolean = false,
)

@Singleton
class GameRepository @Inject constructor(
    private val restClient: RestClient,
    private val wsClient: WebSocketClient,
) {
    private val json = Json { ignoreUnknownKeys = true }

    private val _gameState = MutableStateFlow(GameState())
    val gameState: StateFlow<GameState> = _gameState.asStateFlow()

    private val _wsError = MutableStateFlow<WsError?>(null)
    val wsError: StateFlow<WsError?> = _wsError.asStateFlow()

    private var _gameCode: String = ""
    val gameCode: String get() = _gameCode

    private var _playerId: String = ""
    val playerId: String get() = _playerId

    private var _wsUrl: String = ""
    private var reconnectInProgress = false

    val wsMessages: SharedFlow<String> = wsClient.messages
    val connectionState = wsClient.connectionState

    suspend fun createGame(mode: Int, playerName: String): Result<String> {
        val result = restClient.createGame(mode, playerName)
        return result.map { response ->
            _gameCode = response["game_code"] as String
            _playerId = response["player_id"] as String
            _wsUrl = response["websocket_url"] as String
            _gameCode
        }
    }

    suspend fun joinGame(code: String, playerName: String): Result<String> {
        val result = restClient.joinGame(code, playerName)
        return result.map { response ->
            _gameCode = response["game_code"] as String
            _playerId = response["player_id"] as String
            _wsUrl = response["websocket_url"] as String
            _gameCode
        }
    }

    fun connectWebSocket() {
        wsClient.connect(_wsUrl, _gameCode, _playerId)
    }

    fun updateGameState(state: GameState) {
        _gameState.value = state
    }

    fun parseGameState(message: String): GameState? {
        return try {
            val parsed = json.decodeFromString<GameState>(message)
            if (parsed.game_code.isNotEmpty()) parsed else null
        } catch (e: Exception) {
            android.util.Log.e("GameRepository", "Failed to parse game state: ${e.message}")
            null
        }
    }

    fun parseError(message: String): WsError? {
        return try {
            val obj = json.parseToJsonElement(message).jsonObject
            val errorMsg = obj["error"]?.jsonPrimitive?.content ?: return null
            WsError(
                message = errorMsg,
                shouldReconnect = errorMsg == "reconnect",
            )
        } catch (e: Exception) {
            null
        }
    }

    fun clearError() {
        _wsError.value = null
    }

    data class TrickResultData(
        val winnerSeat: Int,
        val points: Int,
        val cards: List<Pair<Int, String>>,
        val draws: List<Pair<Int, String>>,
    )

    fun parseTrickResult(message: String): TrickResultData? {
        return try {
            val obj = json.parseToJsonElement(message).jsonObject
            if (obj["trick_won"]?.jsonPrimitive?.content == "true") {
                val winnerSeat = obj["winner_seat"]?.jsonPrimitive?.content?.toIntOrNull() ?: return null
                val points = obj["trick_points"]?.jsonPrimitive?.content?.toIntOrNull() ?: 0
                val cards = mutableListOf<Pair<Int, String>>()
                obj["trick_cards"]?.let { cardsEl ->
                    if (cardsEl is JsonArray) {
                        cardsEl.forEach { item ->
                            val itemObj = item.jsonObject
                            val seat = itemObj["seat"]?.jsonPrimitive?.content?.toIntOrNull() ?: 0
                            val card = itemObj["card"]?.jsonPrimitive?.content ?: ""
                            cards.add(Pair(seat, card))
                        }
                    }
                }
                val draws = mutableListOf<Pair<Int, String>>()
                obj["draws"]?.let { drawsEl ->
                    if (drawsEl is JsonArray) {
                        drawsEl.forEach { item ->
                            val itemObj = item.jsonObject
                            val seat = itemObj["seat"]?.jsonPrimitive?.content?.toIntOrNull() ?: 0
                            val card = itemObj["card"]?.jsonPrimitive?.content ?: ""
                            draws.add(Pair(seat, card))
                        }
                    }
                }
                TrickResultData(winnerSeat, points, cards, draws)
            } else null
        } catch (e: Exception) {
            null
        }
    }

    fun requestReconnect() {
        if (reconnectInProgress) return
        reconnectInProgress = true
        android.util.Log.d("GameRepository", "Requesting reconnect - closing stale connection")
        wsClient.closeForReconnect()
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            reconnectInProgress = false
        }, 5000)
    }

    fun reconnect() {
        wsClient.connect(_wsUrl, _gameCode, _playerId)
    }

    // Game actions
    fun startGame() = wsClient.sendAction("start_game")
    fun syncGameState() = wsClient.sendAction("sync")
    fun placeBid(amount: Int) = wsClient.sendAction("bid", mapOf("amount" to amount))
    fun passBid() = wsClient.sendAction("pass")
    fun selectTrump(suit: String, card: String) =
        wsClient.sendAction("select_trump", mapOf("suit" to suit, "card" to card))
    fun exchangeCards(cards: List<String>) =
        wsClient.sendAction("exchange_cards", mapOf("cards" to cards))
    fun skipExchange() = wsClient.sendAction("skip_exchange")
    fun playCard(cardId: String) =
        wsClient.sendAction("play_card", mapOf("card" to cardId))
    fun askTrump() = wsClient.sendAction("ask_trump")
    fun revealTrump() = wsClient.sendAction("reveal_trump")
    fun nextGame() = wsClient.sendAction("next_game")

    fun disconnect() {
        wsClient.disconnect()
    }
}
