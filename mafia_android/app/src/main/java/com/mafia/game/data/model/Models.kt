package com.mafia.game.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

/** Envelope: {"type": str, "request_id": str|null, "payload": {...}} */
@Serializable
data class Envelope(
    val type: String,
    @SerialName("request_id") val requestId: String? = null,
    val payload: JsonObject = JsonObject(emptyMap())
)

@Serializable
data class SessionPayload(
    @SerialName("room_code") val roomCode: String,
    @SerialName("player_id") val playerId: String,
    @SerialName("session_token") val sessionToken: String,
    @SerialName("player_name") val playerName: String? = null
)

@Serializable
data class ErrorPayload(val code: String, val message: String)

@Serializable
data class PlayerDto(
    @SerialName("player_id") val playerId: String,
    val name: String,
    val alive: Boolean,
    val connected: Boolean,
    @SerialName("is_host") val isHost: Boolean,
    /** Null unless the role has been revealed (death or game over). */
    val role: String? = null,
    val seat: Int
)

@Serializable
data class EliminationDto(
    @SerialName("player_id") val playerId: String? = null,
    val name: String? = null,
    val role: String? = null,
    val eliminated: Boolean,
    val cause: String,
    val reason: String
)

@Serializable
data class GameConfigDto(
    @SerialName("min_players") val minPlayers: Int,
    @SerialName("max_players") val maxPlayers: Int,
    @SerialName("mafia_count") val mafiaCount: Int? = null,
    @SerialName("role_counts") val roleCounts: Map<String, Int>? = null,
    @SerialName("tie_rule") val tieRule: String,
    @SerialName("role_reveal_seconds") val roleRevealSeconds: Int,
    @SerialName("night_seconds") val nightSeconds: Int,
    @SerialName("day_seconds") val daySeconds: Int,
    @SerialName("voting_seconds") val votingSeconds: Int
)

/** Server-sent role display text, already localized for this player. */
@Serializable
data class RoleDefDto(
    val name: String,
    val team: String,
    @SerialName("night_action") val nightAction: String? = null,
    val description: String = "",
    @SerialName("night_instruction") val nightInstruction: String = "",
    @SerialName("action_label") val actionLabel: String = ""
)

@Serializable
data class InvestigationDto(
    @SerialName("player_id") val playerId: String,
    val team: String
)

@Serializable
data class PublicState(
    @SerialName("room_code") val roomCode: String,
    val phase: String,
    @SerialName("phase_label") val phaseLabel: String,
    val players: List<PlayerDto>,
    @SerialName("player_count") val playerCount: Int,
    @SerialName("alive_count") val aliveCount: Int,
    @SerialName("host_id") val hostId: String,
    val config: GameConfigDto,
    @SerialName("seconds_remaining") val secondsRemaining: Int? = null,
    @SerialName("last_elimination") val lastElimination: EliminationDto? = null,
    @SerialName("elimination_history") val eliminationHistory: List<EliminationDto> = emptyList(),
    @SerialName("votes_cast") val votesCast: Int = 0,
    @SerialName("eligible_voter_count") val eligibleVoterCount: Int = 0,
    val winner: String? = null,
    @SerialName("runoff_active") val runoffActive: Boolean = false,
    @SerialName("runoff_candidate_ids") val runoffCandidateIds: List<String> = emptyList(),
    @SerialName("role_definitions") val roleDefinitions: Map<String, RoleDefDto> = emptyMap(),
    @SerialName("role_counts") val roleCounts: Map<String, Int> = emptyMap()
)

@Serializable
data class PrivateState(
    @SerialName("player_id") val playerId: String,
    @SerialName("your_name") val yourName: String,
    @SerialName("your_role") val yourRole: String? = null,
    @SerialName("is_alive") val isAlive: Boolean,
    @SerialName("is_host") val isHost: Boolean = false,
    @SerialName("mafia_teammates") val mafiaTeammates: List<String> = emptyList(),
    @SerialName("can_vote") val canVote: Boolean = false,
    @SerialName("valid_target_ids") val validTargetIds: List<String> = emptyList(),
    @SerialName("you_voted") val youVoted: Boolean = false,
    @SerialName("chat_channel") val chatChannel: String? = null,
    @SerialName("night_action") val nightAction: String? = null,
    @SerialName("investigation_result") val investigationResult: InvestigationDto? = null
)

@Serializable
data class StateUpdate(
    val public: PublicState,
    val private: PrivateState
)

@Serializable
data class ChatMessage(
    val channel: String,
    @SerialName("sender_id") val senderId: String,
    @SerialName("sender_name") val senderName: String,
    val text: String,
    val phase: String = "",
    val timestamp: Double = 0.0
)
