package com.mafia.game

import com.mafia.game.data.model.StateUpdate
import com.mafia.game.data.protocol.MafiaJson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Golden payload shaped exactly like the Python engine's state_for()
 * output (game/engine.py) during a night round, plus the additive
 * elimination_history / votes_cast fields.
 */
class DtoTest {

    private val nightStateJson = """
    {
      "public": {
        "room_code": "ABC123",
        "phase": "night",
        "phase_label": "Night",
        "players": [
          {"player_id": "p1", "name": "Alice", "alive": true, "connected": true,
           "is_host": true, "role": null, "seat": 1},
          {"player_id": "p2", "name": "Bob", "alive": true, "connected": true,
           "is_host": false, "role": null, "seat": 2},
          {"player_id": "p3", "name": "Carol", "alive": false, "connected": false,
           "is_host": false, "role": "civilian", "seat": 3}
        ],
        "player_count": 3,
        "alive_count": 2,
        "host_id": "p1",
        "config": {"min_players": 4, "max_players": 16, "mafia_count": null,
          "tie_rule": "no_elimination", "role_reveal_seconds": 8,
          "night_seconds": 30, "day_seconds": 45, "voting_seconds": 30},
        "seconds_remaining": 17,
        "last_elimination": {"player_id": "p3", "name": "Carol", "role": "civilian",
          "eliminated": true, "cause": "night", "reason": "eliminated"},
        "elimination_history": [
          {"player_id": "p3", "name": "Carol", "role": "civilian",
           "eliminated": true, "cause": "night", "reason": "eliminated"}
        ],
        "votes_cast": 1,
        "eligible_voter_count": 2,
        "winner": null,
        "runoff_active": false,
        "runoff_candidate_ids": []
      },
      "private": {
        "player_id": "p1",
        "your_name": "Alice",
        "your_role": "mafia",
        "is_alive": true,
        "is_host": true,
        "mafia_teammates": ["p2"],
        "can_vote": true,
        "valid_target_ids": [],
        "you_voted": false,
        "chat_channel": "mafia"
      }
    }
    """.trimIndent()

    @Test
    fun decodesNightStateForMafia() {
        val state = MafiaJson.decodeFromString(StateUpdate.serializer(), nightStateJson)
        assertEquals("ABC123", state.public.roomCode)
        assertEquals("night", state.public.phase)
        assertEquals(3, state.public.players.size)
        assertEquals("mafia", state.private.yourRole)
        assertEquals(listOf("p2"), state.private.mafiaTeammates)
        assertTrue(state.private.canVote)
        assertEquals("mafia", state.private.chatChannel)
        assertEquals(1, state.public.eliminationHistory.size)
        assertEquals("civilian", state.public.eliminationHistory[0].role)
        assertEquals(1, state.public.votesCast)
        assertEquals(2, state.public.eligibleVoterCount)
        // Living players' roles stay hidden; the dead player's is revealed.
        assertNull(state.public.players[0].role)
        assertEquals("civilian", state.public.players[2].role)
        assertFalse(state.public.players[2].connected)
    }

    @Test
    fun decodesServerRoleDefinitionsAndInvestigation() {
        val json = nightStateJson
            .replace(
                "\"runoff_candidate_ids\": []",
                """
                "runoff_candidate_ids": [],
                "role_definitions": {
                  "doctor": {"name": "Dokter", "team": "town",
                    "night_action": "protect",
                    "description": "Kamu adalah Dokter. Di malam hari, lindungi satu pemain dari eliminasi.",
                    "night_instruction": "Pilih siapa yang mau dilindungi malam ini",
                    "action_label": "Kirim perlindungan"}
                },
                "role_counts": {"mafia": 1, "doctor": 1, "seer": 0, "civilian": 1}
                """.trimIndent()
            )
            .replace(
                "\"chat_channel\": \"mafia\"",
                """
                "chat_channel": "mafia",
                "night_action": "kill",
                "investigation_result": {"player_id": "p2", "team": "town"}
                """.trimIndent()
            )
        val state = MafiaJson.decodeFromString(StateUpdate.serializer(), json)
        val doctor = state.public.roleDefinitions.getValue("doctor")
        assertEquals("Dokter", doctor.name)
        assertEquals("protect", doctor.nightAction)
        assertEquals("Kirim perlindungan", doctor.actionLabel)
        assertEquals(1, state.public.roleCounts.getValue("doctor"))
        assertEquals("kill", state.private.nightAction)
        assertEquals("town", state.private.investigationResult?.team)
    }

    @Test
    fun unknownFutureFieldsAreIgnored() {
        val withFuture = nightStateJson.replace(
            "\"runoff_candidate_ids\": []",
            "\"runoff_candidate_ids\": [], \"brand_new_field\": {\"x\": 1}"
        )
        val state = MafiaJson.decodeFromString(StateUpdate.serializer(), withFuture)
        assertEquals("night", state.public.phase)
    }
}
