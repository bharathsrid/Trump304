package com.trump304.data.network

import android.os.Handler
import android.os.Looper
import android.util.Log
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.receiveAsFlow
import okhttp3.*
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.min
import kotlin.math.pow

@Singleton
class WebSocketClient @Inject constructor() {

    private val client = OkHttpClient.Builder()
        .pingInterval(java.time.Duration.ofSeconds(15))
        .build()

    private var webSocket: WebSocket? = null
    private val _messages = MutableSharedFlow<String>(extraBufferCapacity = 64)
    val messages: SharedFlow<String> = _messages

    private val _connectionState = Channel<ConnectionState>(Channel.CONFLATED)
    val connectionState: Flow<ConnectionState> = _connectionState.receiveAsFlow()

    private var currentUrl: String? = null
    private var reconnectAttempts = 0
    private val maxReconnectAttempts = 10
    private val handler = Handler(Looper.getMainLooper())
    private var autoReconnect = true

    enum class ConnectionState { CONNECTING, CONNECTED, DISCONNECTED, ERROR }

    fun connect(wsUrl: String, gameCode: String, playerId: String) {
        disconnect()
        autoReconnect = true
        reconnectAttempts = 0

        val url = "$wsUrl?game_code=$gameCode&player_id=$playerId"
        currentUrl = url
        _connectionState.trySend(ConnectionState.CONNECTING)

        openWebSocket(url)
    }

    private fun openWebSocket(url: String) {
        val request = Request.Builder().url(url).build()
        webSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                Log.d("WebSocket", "Connected")
                reconnectAttempts = 0
                _connectionState.trySend(ConnectionState.CONNECTED)
                webSocket.send("{\"action\":\"sync\"}")
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                _messages.tryEmit(text)
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
                _connectionState.trySend(ConnectionState.DISCONNECTED)
                scheduleReconnect()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                Log.e("WebSocket", "Error: ${t.message}")
                _connectionState.trySend(ConnectionState.ERROR)
                scheduleReconnect()
            }
        })
    }

    private fun scheduleReconnect() {
        if (!autoReconnect) return
        if (reconnectAttempts >= maxReconnectAttempts) {
            Log.e("WebSocket", "Max reconnect attempts reached")
            return
        }
        val delayMs = min(30000L, 1000L * 2.0.pow(reconnectAttempts).toLong())
        reconnectAttempts++
        Log.d("WebSocket", "Scheduling reconnect attempt $reconnectAttempts in ${delayMs}ms")
        webSocket = null
        handler.postDelayed({
            val url = currentUrl
            if (url != null && autoReconnect) {
                _connectionState.trySend(ConnectionState.CONNECTING)
                openWebSocket(url)
            }
        }, delayMs)
    }

    fun send(message: String) {
        webSocket?.send(message)
    }

    fun sendAction(action: String, extras: Map<String, Any> = emptyMap()) {
        val json = buildString {
            append("{\"action\":\"$action\"")
            extras.forEach { (key, value) ->
                when (value) {
                    is String -> append(",\"$key\":\"$value\"")
                    is Number -> append(",\"$key\":$value")
                    is List<*> -> {
                        val items = value.joinToString(",") { "\"$it\"" }
                        append(",\"$key\":[$items]")
                    }
                    else -> append(",\"$key\":\"$value\"")
                }
            }
            append("}")
        }
        send(json)
    }

    fun disconnect() {
        autoReconnect = false
        handler.removeCallbacksAndMessages(null)
        webSocket?.close(1000, "Client disconnect")
        webSocket = null
    }

    fun closeForReconnect() {
        if (webSocket != null) {
            webSocket?.close(1000, "Stale connection")
            webSocket = null
        }
    }
}
