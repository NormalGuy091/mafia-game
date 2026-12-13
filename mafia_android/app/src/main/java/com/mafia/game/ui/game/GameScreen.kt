package com.mafia.game.ui.game

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.mafia.game.R
import com.mafia.game.data.ConnectionState
import com.mafia.game.data.model.PlayerDto
import com.mafia.game.data.model.StateUpdate
import com.mafia.game.ui.components.CountdownChip
import com.mafia.game.ui.components.InfoBanner
import com.mafia.game.ui.components.LanguageToggle
import com.mafia.game.ui.components.PlayerList
import com.mafia.game.ui.components.PlayerRow
import com.mafia.game.ui.components.SectionTitle
import com.mafia.game.ui.theme.Crimson
import com.mafia.game.ui.theme.MutedText
import com.mafia.game.ui.theme.SurfaceCard
import com.mafia.game.viewmodel.GameViewModel
import com.mafia.game.viewmodel.UiState
import kotlinx.coroutines.delay

@Composable
private fun phaseLabel(state: StateUpdate): String = when (state.public.phase) {
    "lobby" -> stringResource(R.string.phase_lobby)
    "role_reveal" -> stringResource(R.string.phase_role_reveal)
    "night" -> stringResource(R.string.phase_night)
    "day" -> stringResource(R.string.phase_day)
    "voting" -> stringResource(R.string.phase_voting)
    "game_over" -> stringResource(R.string.game_over)
    else -> stringResource(R.string.phase_fallback, state.public.phaseLabel)
}

private fun roleLabel(state: StateUpdate, roleCode: String?): String {
    if (roleCode == null) return ""
    return state.public.roleDefinitions[roleCode]?.name ?: roleCode
}

@Composable
fun GameScreen(ui: UiState, vm: GameViewModel, currentLang: String,
               onLanguageChange: (String) -> Unit) {
    val state = ui.gameState ?: return
    val pub = state.public
    val priv = state.private

    var remaining by remember(pub.roomCode, pub.phase, pub.secondsRemaining) {
        mutableStateOf(pub.secondsRemaining ?: 0)
    }
    LaunchedEffect(pub.phase, pub.secondsRemaining) {
        remaining = pub.secondsRemaining ?: 0
        while (remaining > 0) {
            delay(1000)
            remaining--
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // Header: room code, phase, timer, connection, leave
        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = SurfaceCard)
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        text = stringResource(R.string.room_label, pub.roomCode),
                        style = MaterialTheme.typography.headlineSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.weight(1f)
                    )
                    LanguageToggle(currentLang, onLanguageChange)
                    TextButton(onClick = { vm.leaveRoom() }) {
                        Text(stringResource(R.string.action_leave))
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = phaseLabel(state),
                        style = MaterialTheme.typography.titleLarge,
                        color = Crimson,
                        modifier = Modifier.weight(1f)
                    )
                    if (pub.phase in setOf("role_reveal", "night", "day", "voting")) {
                        CountdownChip(if (remaining > 0) remaining else pub.secondsRemaining)
                    }
                }
                if (ui.connection == ConnectionState.Reconnecting ||
                    ui.connection == ConnectionState.Disconnected
                ) {
                    Text(
                        stringResource(R.string.reconnecting_safe),
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium
                    )
                }
            }
        }

        when (pub.phase) {
            "lobby" -> LobbySection(state, vm)
            "role_reveal" -> RoleRevealSection(state)
            "night" -> NightSection(state, ui, vm)
            "day" -> DaySection(state, ui, vm)
            "voting" -> VotingSection(state, ui, vm)
            "game_over" -> GameOverSection(state, vm)
            else -> InfoBanner(stringResource(R.string.phase_fallback, pub.phaseLabel))
        }

        priv.investigationResult?.let { result ->
            val targetName = pub.players.firstOrNull { it.playerId == result.playerId }?.name
                ?: stringResource(R.string.fallback_someone)
            InfoBanner(
                if (result.team == "mafia")
                    stringResource(R.string.seer_result_mafia, targetName)
                else
                    stringResource(R.string.seer_result_town, targetName),
                accent = MaterialTheme.colorScheme.onSurface
            )
        }

        if (pub.phase != "role_reveal" && pub.phase != "game_over") {
            SectionTitle(
                stringResource(R.string.players_count, pub.aliveCount, pub.playerCount)
            )
            PlayerList(pub.players, priv.playerId, roleDefinitions = pub.roleDefinitions)
        }
    }
}

@Composable
private fun LobbySection(state: StateUpdate, vm: GameViewModel) {
    val pub = state.public
    val priv = state.private

    InfoBanner(
        if (priv.isHost)
            stringResource(R.string.host_lobby_hint, pub.roomCode)
        else
            stringResource(R.string.waiting_host, pub.roomCode)
    )

    if (priv.isHost) {
        SectionTitle(stringResource(R.string.settings_title))
        Text(
            stringResource(R.string.tie_breaking),
            color = MutedText, fontWeight = FontWeight.Bold
        )
        val tieOptions = listOf(
            "no_elimination" to R.string.tie_none,
            "runoff" to R.string.tie_runoff,
            "random_elimination" to R.string.tie_random
        )
        // Full-width stacked chips: long labels (especially Indonesian)
        // wrap cleanly instead of squeezing three chips onto one row.
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            tieOptions.forEach { (value, labelRes) ->
                FilterChip(
                    selected = pub.config.tieRule == value,
                    onClick = { vm.setTieRule(value) },
                    label = { Text(stringResource(labelRes), fontSize = 14.sp) },
                    modifier = Modifier.fillMaxWidth()
                )
            }
        }

        val maxMafia = maxOf(1, (pub.playerCount - 1) / 2)
        SettingStepper(
            label = stringResource(R.string.setting_mafia_members),
            valueText = pub.config.mafiaCount?.toString() ?: stringResource(R.string.value_auto),
            canMinus = pub.config.mafiaCount != null,
            canPlus = (pub.config.mafiaCount ?: 0) < maxMafia,
            onMinus = {
                val current = pub.config.mafiaCount
                vm.setMafiaCount(if (current == null || current <= 1) null else current - 1)
            },
            onPlus = {
                val current = pub.config.mafiaCount ?: 0
                vm.setMafiaCount(current + 1)
            }
        )
        SettingStepper(
            label = stringResource(R.string.setting_night_phase),
            valueText = "${pub.config.nightSeconds}s",
            canMinus = pub.config.nightSeconds > 5,
            canPlus = pub.config.nightSeconds < 300,
            onMinus = { vm.setTimer("night_seconds", pub.config.nightSeconds - 5) },
            onPlus = { vm.setTimer("night_seconds", pub.config.nightSeconds + 5) }
        )
        SettingStepper(
            label = stringResource(R.string.setting_day_discussion),
            valueText = "${pub.config.daySeconds}s",
            canMinus = pub.config.daySeconds > 5,
            canPlus = pub.config.daySeconds < 300,
            onMinus = { vm.setTimer("day_seconds", pub.config.daySeconds - 5) },
            onPlus = { vm.setTimer("day_seconds", pub.config.daySeconds + 5) }
        )
        SettingStepper(
            label = stringResource(R.string.setting_voting_phase),
            valueText = "${pub.config.votingSeconds}s",
            canMinus = pub.config.votingSeconds > 5,
            canPlus = pub.config.votingSeconds < 300,
            onMinus = { vm.setTimer("voting_seconds", pub.config.votingSeconds - 5) },
            onPlus = { vm.setTimer("voting_seconds", pub.config.votingSeconds + 5) }
        )

        val canStart = pub.playerCount >= pub.config.minPlayers
        Button(
            onClick = { vm.startGame() },
            enabled = canStart,
            modifier = Modifier.fillMaxWidth().height(54.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Crimson)
        ) {
            Text(
                if (canStart) stringResource(R.string.action_start_game)
                else stringResource(
                    R.string.need_players, pub.config.minPlayers, pub.playerCount
                ),
                fontWeight = FontWeight.Bold
            )
        }
    } else {
        Text(
            stringResource(R.string.host_settings_hint),
            color = MutedText,
            style = MaterialTheme.typography.bodyMedium
        )
    }
}

@Composable
private fun SettingStepper(
    label: String,
    valueText: String,
    canMinus: Boolean,
    canPlus: Boolean,
    onMinus: () -> Unit,
    onPlus: () -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(
            label,
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f),
            maxLines = 2
        )
        StepperButton(text = "−", enabled = canMinus, onClick = onMinus)
        Text(
            valueText,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface,
            textAlign = TextAlign.Center,
            modifier = Modifier.width(64.dp)
        )
        StepperButton(text = "+", enabled = canPlus, onClick = onPlus)
    }
}

@Composable
private fun StepperButton(text: String, enabled: Boolean, onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .size(44.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(SurfaceCard)
            .border(
                1.dp,
                if (enabled) Crimson else MaterialTheme.colorScheme.outline,
                RoundedCornerShape(12.dp)
            )
            .clickable(enabled = enabled) { onClick() },
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = text,
            fontSize = 22.sp,
            fontWeight = FontWeight.Bold,
            color = if (enabled) MaterialTheme.colorScheme.onSurface else MutedText
        )
    }
}

private fun playerName(state: StateUpdate, id: String, fallback: String): String =
    state.public.players.firstOrNull { it.playerId == id }?.name ?: fallback

@Composable
private fun RoleRevealSection(state: StateUpdate) {
    val priv = state.private
    val role = priv.yourRole ?: "?"
    // Role name/description come from the server (already localized).
    val definition = state.public.roleDefinitions[role]
    val someone = stringResource(R.string.fallback_someone)
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SurfaceCard)
    ) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.your_role_is), color = MutedText)
            Text(
                text = (definition?.name ?: role).uppercase(),
                style = MaterialTheme.typography.headlineMedium,
                color = if (definition?.team == "mafia" || role == "mafia") Crimson
                else MaterialTheme.colorScheme.onSurface
            )
            if (definition?.description?.isNotBlank() == true) {
                Text(definition.description, color = MutedText)
            }
            if (priv.mafiaTeammates.isNotEmpty()) {
                val mates = priv.mafiaTeammates.map { playerName(state, it, someone) }
                Text(
                    stringResource(R.string.fellow_mafia, mates.joinToString(", ")),
                    style = MaterialTheme.typography.bodyLarge
                )
            } else if (definition?.team == "mafia" || role == "mafia") {
                Text(
                    stringResource(R.string.only_mafia),
                    style = MaterialTheme.typography.bodyLarge
                )
            }
        }
    }
}

@Composable
private fun NightSection(state: StateUpdate, ui: UiState, vm: GameViewModel) {
    val priv = state.private
    val definition = priv.yourRole?.let { state.public.roleDefinitions[it] }
    if (priv.canVote && priv.isAlive) {
        val instruction = definition?.nightInstruction?.takeIf { it.isNotBlank() }
        SectionTitle(instruction ?: stringResource(R.string.night_mafia_title))
        var selected by remember(state.public.roomCode, state.public.phase) {
            mutableStateOf<String?>(null)
        }
        val targets = state.public.players.filter { it.playerId in priv.validTargetIds }
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            targets.forEach { player ->
                PlayerRow(
                    player = player,
                    isYou = player.playerId == priv.playerId,
                    selected = selected == player.playerId,
                    onClick = { if (!priv.youVoted) selected = player.playerId },
                    roleLabel = player.role?.let {
                        state.public.roleDefinitions[it]?.name ?: it
                    }
                )
            }
        }
        if (priv.youVoted) {
            InfoBanner(stringResource(R.string.your_action_in))
        } else {
            Button(
                onClick = { selected?.let { vm.vote(it) } },
                enabled = selected != null,
                modifier = Modifier.fillMaxWidth().height(52.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Crimson)
            ) {
                Text(
                    definition?.actionLabel?.takeIf { it.isNotBlank() }
                        ?: stringResource(R.string.submit_night_vote),
                    fontWeight = FontWeight.Bold
                )
            }
        }
        if ((definition?.team == "mafia" || priv.yourRole == "mafia")) {
            ChatSection(
                title = stringResource(R.string.mafia_chat_title),
                messages = ui.chats.filter { it.channel == "mafia" },
                canSend = true,
                onSend = { vm.sendChat(it) }
            )
        }
    } else {
        InfoBanner(stringResource(R.string.night_falls))
        if (!priv.isAlive) {
            Text(
                stringResource(R.string.spectating_night),
                color = MutedText
            )
        }
    }
}

@Composable
private fun DaySection(state: StateUpdate, ui: UiState, vm: GameViewModel) {
    val last = state.public.lastElimination
    val text = when {
        last == null -> stringResource(R.string.day_new)
        last.reason == "protected" && last.name != null -> stringResource(
            R.string.protected_announcement, last.name, roleLabel(state, last.role)
        )
        last.eliminated -> if (last.cause == "night") stringResource(
            R.string.eliminated_night, last.name ?: "", roleLabel(state, last.role)
        ) else stringResource(
            R.string.eliminated_vote, last.name ?: "", roleLabel(state, last.role)
        )
        else -> stringResource(R.string.peaceful_night)
    }
    InfoBanner(text, accent = MaterialTheme.colorScheme.onSurface)
    ChatSection(
        title = stringResource(R.string.town_discussion),
        messages = ui.chats.filter { it.channel == "public" },
        canSend = state.private.isAlive,
        onSend = { vm.sendChat(it) }
    )
}

@Composable
private fun VotingSection(state: StateUpdate, ui: UiState, vm: GameViewModel) {
    val pub = state.public
    val priv = state.private
    SectionTitle(
        stringResource(if (pub.runoffActive) R.string.tie_runoff else R.string.vote_someone_out)
    )
    if (pub.eligibleVoterCount > 0) {
        Text(
            stringResource(R.string.votes_cast, pub.votesCast, pub.eligibleVoterCount),
            color = MutedText
        )
        LinearProgressIndicator(
            progress = { pub.votesCast.toFloat() / pub.eligibleVoterCount.toFloat() },
            modifier = Modifier.fillMaxWidth().height(8.dp),
            color = Crimson
        )
    }
    if (!priv.isAlive) {
        InfoBanner(stringResource(R.string.spectating_vote))
        return
    }
    var selected by remember(pub.roomCode, pub.runoffCandidateIds) {
        mutableStateOf<String?>(null)
    }
    val candidates = pub.players.filter { it.playerId in priv.validTargetIds }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        candidates.forEach { player ->
            PlayerRow(
                player = player,
                isYou = false,
                selected = selected == player.playerId,
                onClick = { if (!priv.youVoted) selected = player.playerId },
                roleLabel = player.role?.let {
                    state.public.roleDefinitions[it]?.name ?: it
                }
            )
        }
    }
    if (priv.youVoted) {
        InfoBanner(stringResource(R.string.vote_in_waiting_town))
    } else {
        Button(
            onClick = { selected?.let { vm.vote(it) } },
            enabled = selected != null,
            modifier = Modifier.fillMaxWidth().height(52.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Crimson)
        ) { Text(stringResource(R.string.submit_vote), fontWeight = FontWeight.Bold) }
    }
}

@Composable
private fun GameOverSection(state: StateUpdate, vm: GameViewModel) {
    val pub = state.public
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SurfaceCard)
    ) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = when (pub.winner) {
                    "mafia" -> stringResource(R.string.mafia_win)
                    "civilian" -> stringResource(R.string.civilians_win)
                    else -> stringResource(R.string.game_over)
                },
                style = MaterialTheme.typography.headlineMedium,
                color = Crimson
            )
            Text(
                stringResource(R.string.final_roles_revealed_hint),
                color = MutedText
            )
        }
    }
    SectionTitle(stringResource(R.string.final_roles))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        pub.players.forEach { player ->
            PlayerRow(
                player = player,
                isYou = player.playerId == state.private.playerId,
                roleLabel = player.role?.let {
                    pub.roleDefinitions[it]?.name ?: it
                }
            )
        }
    }
    if (pub.eliminationHistory.isNotEmpty()) {
        SectionTitle(stringResource(R.string.elimination_history))
        pub.eliminationHistory.forEachIndexed { index, elim ->
            Text(
                stringResource(
                    if (elim.cause == "night") R.string.history_night else R.string.history_vote,
                    index + 1, elim.name ?: "", roleLabel(state, elim.role)
                ),
                style = MaterialTheme.typography.bodyLarge,
                color = MutedText
            )
        }
    }
    if (state.private.isHost) {
        Button(
            onClick = { vm.restartGame() },
            modifier = Modifier.fillMaxWidth().height(52.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Crimson)
        ) { Text(stringResource(R.string.restart_lobby), fontWeight = FontWeight.Bold) }
    }
    OutlinedButton(
        onClick = { vm.leaveRoom() },
        modifier = Modifier.fillMaxWidth().height(48.dp)
    ) { Text(stringResource(R.string.leave_to_menu)) }
}

@Composable
private fun ChatSection(
    title: String,
    messages: List<com.mafia.game.data.model.ChatMessage>,
    canSend: Boolean,
    onSend: (String) -> Unit
) {
    SectionTitle(title)
    var draft by remember(title) { mutableStateOf("") }
    val listState = androidx.compose.foundation.lazy.rememberLazyListState()
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) {
            listState.animateScrollToItem(messages.lastIndex)
        }
    }
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SurfaceCard)
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            androidx.compose.foundation.lazy.LazyColumn(
                state = listState,
                modifier = Modifier.fillMaxWidth().height(200.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                if (messages.isEmpty()) {
                    item {
                        Text(
                            stringResource(R.string.chat_empty),
                            color = MutedText, fontSize = 13.sp
                        )
                    }
                } else {
                    items(messages.size) { idx ->
                        val msg = messages[idx]
                        Text(
                            "${msg.senderName}: ${msg.text}",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
            if (canSend) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = draft,
                        onValueChange = { draft = it.take(300) },
                        placeholder = { Text(stringResource(R.string.chat_placeholder)) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    Button(
                        onClick = {
                            if (draft.isNotBlank()) {
                                onSend(draft.trim())
                                draft = ""
                            }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Crimson)
                    ) { Text(stringResource(R.string.chat_send)) }
                }
            } else {
                Text(
                    stringResource(R.string.chat_unavailable),
                    color = MutedText, fontSize = 13.sp
                )
            }
        }
    }
}
