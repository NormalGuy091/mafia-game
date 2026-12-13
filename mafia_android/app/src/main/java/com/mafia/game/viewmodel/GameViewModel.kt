package com.mafia.game.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.mafia.game.R
import com.mafia.game.data.ConnectionState
import com.mafia.game.data.GameSocket
import com.mafia.game.data.LanguageStore
import com.mafia.game.data.SessionStore
import com.mafia.game.data.StoredSettings
import com.mafia.game.data.model.ChatMessage
import com.mafia.game.data.model.ErrorPayload
import com.mafia.game.data.model.SessionPayload
import com.mafia.game.data.model.StateUpdate
import com.mafia.game.data.protocol.GameException
import com.mafia.game.data.protocol.MafiaJson
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

data class UiState(
    val connection: ConnectionState = ConnectionState.Disconnected,
    val settings: StoredSettings = StoredSettings(),
    /** Non-null exactly while this player is seated in a room. */
    val gameState: StateUpdate? = null,
    val chats: List<ChatMessage> = emptyList(),
    val error: String? = null,
    val busy: Boolean = false
) {
    val inRoom: Boolean get() = gameState != null
}

/**
 * Single owner of the socket + persisted session. The server is the only
 * authority: this class just forwards intents and mirrors server state.
 */
class GameViewModel(app: Application) : AndroidViewModel(app) {

    val socket = GameSocket()
    private val store = SessionStore(app)
    private val languageStore = LanguageStore(app)

    fun currentLanguage(): String = languageStore.get()

    /** Persist the choice and tell the server (role texts switch live). */
    fun setLanguage(lang: String) {
        val normalized = if (lang == "id") "id" else "en"
        languageStore.set(normalized)
        socket.language = normalized
        if (_ui.value.inRoom) {
            runAction { socket.setLanguage(normalized) }
        }
    }

    private val _ui = MutableStateFlow(UiState())
    val ui: StateFlow<UiState> = _ui.asStateFlow()

    init {
        socket.language = languageStore.get()
        viewModelScope.launch {
            store.settings.collect { s -> _ui.update { it.copy(settings = s) } }
        }
        viewModelScope.launch {
            socket.packets.collect { packet ->
                when (packet.type) {
                    "state_update" -> {
                        val update = MafiaJson.decodeFromJsonElement(
                            StateUpdate.serializer(), packet.payload
                        )
                        _ui.update { it.copy(gameState = update) }
                    }
                    "chat_message" -> {
                        val message = MafiaJson.decodeFromJsonElement(
                            ChatMessage.serializer(), packet.payload
                        )
                        _ui.update { state ->
                            state.copy(chats = (state.chats + message).takeLast(200))
                        }
                    }
                    "error" -> {
                        val error = MafiaJson.decodeFromJsonElement(
                            ErrorPayload.serializer(), packet.payload
                        )
                        val text = errorTextForCode(error.code)
                            ?: "${error.code}: ${error.message}"
                        _ui.update { it.copy(error = text) }
                    }
                    "room_created", "room_joined", "session_restored" -> {
                        val session = MafiaJson.decodeFromJsonElement(
                            SessionPayload.serializer(), packet.payload
                        )
                        socket.setReconnectCredentials(session)
                        viewModelScope.launch { store.saveCredentials(session) }
                    }
                    "left_room" -> {
                        socket.setReconnectCredentials(null)
                        _ui.update { it.copy(gameState = null, chats = emptyList()) }
                    }
                }
            }
        }
        viewModelScope.launch {
            socket.connection.collect { conn ->
                _ui.update { it.copy(connection = conn) }
            }
        }
        restorePreviousSession()
    }

    private fun restorePreviousSession() {
        viewModelScope.launch {
            val creds = store.currentCredentials() ?: return@launch
            val settings = store.currentSettings()
            if (settings.host.isBlank()) return@launch
            try {
                socket.connect(settings.host, settings.port)
                val session = socket.reconnect(
                    SessionPayload(creds.roomCode, creds.playerId, creds.sessionToken)
                )
                socket.setReconnectCredentials(session)
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                store.clearCredentials()
                socket.close()
                _ui.update {
                    it.copy(
                        error = getApplication<Application>().getString(
                            R.string.error_resume_failed, describe(e)
                        )
                    )
                }
            }
        }
    }

    fun connectAndCreate(host: String, port: Int, name: String) {
        runBusy {
            store.saveConnection(host, port, name)
            socket.connect(host, port)
            val session = socket.createRoom(name)
            socket.setReconnectCredentials(session)
            store.saveCredentials(session)
            _ui.update { it.copy(chats = emptyList()) }
        }
    }

    fun connectAndJoin(host: String, port: Int, name: String, roomCode: String) {
        runBusy {
            store.saveConnection(host, port, name)
            socket.connect(host, port)
            val session = socket.joinRoom(roomCode, name)
            socket.setReconnectCredentials(session)
            store.saveCredentials(session)
            _ui.update { it.copy(chats = emptyList()) }
        }
    }

    fun startGame() = runAction { socket.startGame() }
    fun restartGame() = runAction { socket.restartGame() }
    fun vote(targetId: String) = runAction { socket.vote(targetId) }
    fun sendChat(text: String) = runAction { socket.chat(text) }

    fun leaveRoom() {
        runBusy {
            try {
                socket.leaveRoom()
            } finally {
                socket.setReconnectCredentials(null)
                store.clearCredentials()
                _ui.update { it.copy(gameState = null, chats = emptyList()) }
            }
        }
    }

    fun setTieRule(rule: String) = runAction {
        socket.setConfig(buildJsonObject { put("tie_rule", rule) })
    }

    fun setMafiaCount(count: Int?) = runAction {
        socket.setConfig(buildJsonObject {
            if (count == null) put("mafia_count", kotlinx.serialization.json.JsonNull)
            else put("mafia_count", count)
        })
    }

    fun setTimer(key: String, seconds: Int) = runAction {
        socket.setConfig(buildJsonObject { put(key, seconds) })
    }

    fun clearError() = _ui.update { it.copy(error = null) }

    private fun runAction(block: suspend () -> Unit) {
        viewModelScope.launch {
            try {
                block()
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                _ui.update { it.copy(error = describe(e)) }
            }
        }
    }

    private fun runBusy(block: suspend () -> Unit) {
        viewModelScope.launch {
            _ui.update { it.copy(busy = true, error = null) }
            try {
                block()
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                _ui.update { it.copy(error = describe(e)) }
            } finally {
                _ui.update { it.copy(busy = false) }
            }
        }
    }

    private fun errorTextForCode(code: String): String? {
        val resId = ERROR_STRING_RES[code] ?: return null
        return getApplication<Application>().getString(resId)
    }

    private fun describe(e: Exception): String = when (e) {
        is GameException -> errorTextForCode(e.code) ?: (e.message ?: e.code)
        else -> {
            val message = e.message ?: ""
            if ("failed to connect" in message || e is java.io.IOException) {
                getApplication<Application>().getString(R.string.error_connect_failed)
            } else if (message.isNotBlank()) {
                message
            } else {
                getApplication<Application>().getString(R.string.error_network)
            }
        }
    }

    private companion object {
        val ERROR_STRING_RES = mapOf(
            "ROOM_NOT_FOUND" to R.string.error_room_not_found,
            "GAME_IN_PROGRESS" to R.string.error_game_started,
            "INVALID_NAME" to R.string.error_name_taken,
            "ROOM_FULL_OR_NAME_TAKEN" to R.string.error_name_taken,
            "UNAUTHORIZED" to R.string.error_not_in_room,
            "WRONG_PHASE" to R.string.error_unavailable,
            "NOT_HOST" to R.string.error_not_host,
            "NOT_ENOUGH_PLAYERS" to R.string.error_not_enough_players,
            "TOO_MANY_PLAYERS" to R.string.error_room_full,
            "INVALID_CONFIG" to R.string.error_invalid_settings,
            "NO_NIGHT_ACTION" to R.string.error_unavailable,
            "NOT_MAFIA" to R.string.error_mafia_only_night,
            "DEAD" to R.string.error_dead_cannot,
            "INVALID_VOTE" to R.string.error_invalid_vote,
            "CHAT_FORBIDDEN" to R.string.error_civilian_chat,
            "INVALID_CHAT" to R.string.error_chat_empty,
            "PROTOCOL_ERROR" to R.string.error_network
        )
    }

    override fun onCleared() {
        socket.shutdown()
        super.onCleared()
    }
}
