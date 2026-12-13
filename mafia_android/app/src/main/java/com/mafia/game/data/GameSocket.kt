package com.mafia.game.data

import com.mafia.game.data.model.Envelope
import com.mafia.game.data.model.ErrorPayload
import com.mafia.game.data.model.SessionPayload
import com.mafia.game.data.protocol.Framing
import com.mafia.game.data.protocol.GameException
import com.mafia.game.data.protocol.MafiaJson
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean

enum class ConnectionState { Disconnected, Connecting, Connected, Reconnecting }

data class Packet(
    val type: String,
    val requestId: String?,
    val payload: JsonObject
)

/**
 * Async TCP client speaking the Python server's framed JSON protocol.
 * A reader coroutine owns the input stream and emits decoded packets on
 * [packets]; all writes go through a mutex so frames never interleave.
 * On unexpected EOF it auto-reconnects with the stored session token
 * (set via [setReconnectCredentials]) using exponential backoff.
 */
class GameSocket {

    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private val sendMutex = Mutex()
    private val reconnecting = AtomicBoolean(false)

    private var socket: Socket? = null
    private var input: InputStream? = null
    private var output: OutputStream? = null
    private var readerJob: Job? = null

    @Volatile private var manualClose = true
    @Volatile private var host: String = ""
    @Volatile private var port: Int = 5000
    @Volatile private var reconnectCredentials: SessionPayload? = null
    @Volatile private var generation = 0

    /** Language sent to the server for localized role texts ("en" | "id"). */
    @Volatile var language: String = "en"

    private val _packets = MutableSharedFlow<Packet>(extraBufferCapacity = 128)
    val packets: SharedFlow<Packet> = _packets.asSharedFlow()

    private val _connection = MutableStateFlow(ConnectionState.Disconnected)
    val connection: StateFlow<ConnectionState> = _connection.asStateFlow()

    fun setReconnectCredentials(payload: SessionPayload?) {
        reconnectCredentials = payload
    }

    suspend fun connect(host: String, port: Int) {
        this.host = host
        this.port = port
        this.manualClose = false
        connectInternal()
    }

    private suspend fun connectInternal() {
        _connection.value = if (reconnecting.get())
            ConnectionState.Reconnecting else ConnectionState.Connecting
        val gen = ++generation
        closeSocketOnly()
        // NB: capture locals first — inside Socket.apply{}, an unqualified
        // `port` would resolve to Socket.getPort() (0 before connecting).
        val targetHost = host
        val targetPort = port
        val newSocket = try {
            withContext(Dispatchers.IO) {
                Socket().apply {
                    tcpNoDelay = true
                    connect(InetSocketAddress(targetHost, targetPort), CONNECT_TIMEOUT_MS)
                }
            }
        } catch (e: Exception) {
            if (!reconnecting.get()) _connection.value = ConnectionState.Disconnected
            throw e
        }
        socket = newSocket
        input = newSocket.getInputStream()
        output = newSocket.getOutputStream()
        _connection.value = ConnectionState.Connected
        readerJob = scope.launch { readLoop(newSocket.getInputStream(), gen) }
    }

    private suspend fun readLoop(stream: InputStream, gen: Int) {
        try {
            while (!manualClose) {
                val text = withContext(Dispatchers.IO) { Framing.readFrame(stream) }
                    ?: break
                val envelope = MafiaJson.decodeFromString(Envelope.serializer(), text)
                _packets.tryEmit(Packet(envelope.type, envelope.requestId, envelope.payload))
            }
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            // Any read failure ends this connection; reconnect below.
        } finally {
            // Only the current connection's reader may trigger reconnection;
            // a superseded reader (cancelled by connectInternal) must not.
            if (!manualClose && gen == generation) {
                _connection.value = ConnectionState.Disconnected
                scheduleReconnect()
            }
        }
    }

    private fun scheduleReconnect() {
        val creds = reconnectCredentials ?: return
        if (!reconnecting.compareAndSet(false, true)) return
        _connection.value = ConnectionState.Reconnecting
        scope.launch {
            var backoff = 1000L
            try {
                while (!manualClose && reconnectCredentials != null) {
                    delay(backoff)
                    try {
                        connectInternal()
                        reconnectInternal(creds)
                        _connection.value = ConnectionState.Connected
                        return@launch
                    } catch (e: Exception) {
                        if (e is kotlinx.coroutines.CancellationException) throw e
                        backoff = minOf(backoff * 2, 10_000L)
                        _connection.value = ConnectionState.Reconnecting
                    }
                }
            } finally {
                reconnecting.set(false)
                if (manualClose) _connection.value = ConnectionState.Disconnected
            }
        }
    }

    private suspend fun reconnectInternal(creds: SessionPayload) {
        val payload = buildJsonObject {
            put("room_code", creds.roomCode)
            put("player_id", creds.playerId)
            put("session_token", creds.sessionToken)
            put("lang", language)
        }
        request("session_restored", "reconnect", payload)
    }

    /** Send a request and await its correlated response (errors throw GameException). */
    suspend fun request(expectedType: String, type: String, payload: JsonObject): Packet {
        val requestId = UUID.randomUUID().toString()
        val response = kotlinx.coroutines.coroutineScope {
            val waiting = async {
                withTimeout(10_000) {
                    packets.first { packet ->
                        packet.requestId == requestId &&
                            (packet.type == expectedType || packet.type == "error")
                    }
                }
            }
            sendEnvelope(Envelope(type, requestId, payload))
            waiting.await()
        }
        if (response.type == "error") {
            val error = MafiaJson.decodeFromJsonElement(ErrorPayload.serializer(), response.payload)
            throw GameException(error.code, error.message)
        }
        return response
    }

    private suspend fun sendEnvelope(envelope: Envelope) {
        val out = output ?: throw IOException("not connected")
        val text = MafiaJson.encodeToString(Envelope.serializer(), envelope)
        sendMutex.withLock {
            withContext(Dispatchers.IO) { Framing.encode(text, out) }
        }
    }

    suspend fun createRoom(name: String, config: JsonObject? = null): SessionPayload {
        val payload = buildJsonObject {
            put("name", name)
            put("lang", language)
            if (config != null) put("config", config)
        }
        val packet = request("room_created", "create_room", payload)
        return MafiaJson.decodeFromJsonElement(SessionPayload.serializer(), packet.payload)
    }

    suspend fun joinRoom(roomCode: String, name: String): SessionPayload {
        val payload = buildJsonObject {
            put("room_code", roomCode.uppercase())
            put("name", name)
            put("lang", language)
        }
        val packet = request("room_joined", "join_room", payload)
        return MafiaJson.decodeFromJsonElement(SessionPayload.serializer(), packet.payload)
    }

    suspend fun reconnect(payloadData: SessionPayload): SessionPayload {
        val packet = request(
            "session_restored", "reconnect", buildJsonObject {
                put("room_code", payloadData.roomCode)
                put("player_id", payloadData.playerId)
                put("session_token", payloadData.sessionToken)
                put("lang", language)
            }
        )
        return MafiaJson.decodeFromJsonElement(SessionPayload.serializer(), packet.payload)
    }

    suspend fun startGame() = sendSimple("start_game")
    suspend fun restartGame() = sendSimple("restart_game")
    suspend fun leaveRoom() = sendSimple("leave_room")
    suspend fun ping() = sendSimple("ping")

    suspend fun setConfig(updates: JsonObject) =
        sendSimple("set_config", buildJsonObject { put("config", updates) })

    suspend fun vote(targetId: String) =
        sendSimple("vote", buildJsonObject { put("target_id", targetId) })

    suspend fun chat(text: String) =
        sendSimple("chat", buildJsonObject { put("text", text) })

    suspend fun setLanguage(lang: String) {
        language = lang
        sendSimple("set_language", buildJsonObject { put("lang", lang) })
    }

    private suspend fun sendSimple(type: String, payload: JsonObject = JsonObject(emptyMap())) {
        sendEnvelope(Envelope(type, UUID.randomUUID().toString(), payload))
    }

    fun close() {
        manualClose = true
        reconnectCredentials = null
        _connection.value = ConnectionState.Disconnected
        closeSocketOnly()
    }

    fun shutdown() {
        close()
        scope.coroutineContext[kotlinx.coroutines.Job]?.cancel()
    }

    private fun closeSocketOnly() {
        readerJob?.cancel()
        readerJob = null
        try { socket?.close() } catch (_: Exception) {}
        socket = null
        input = null
        output = null
    }

    private companion object {
        const val CONNECT_TIMEOUT_MS = 8000
    }
}
