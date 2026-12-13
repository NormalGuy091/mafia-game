package com.mafia.game.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.mafia.game.R
import com.mafia.game.data.model.PlayerDto
import com.mafia.game.data.model.RoleDefDto
import com.mafia.game.ui.theme.AliveGreen
import com.mafia.game.ui.theme.Crimson
import com.mafia.game.ui.theme.DeadGrey
import com.mafia.game.ui.theme.Gold
import com.mafia.game.ui.theme.MutedText
import com.mafia.game.ui.theme.SurfaceCard

@Composable
fun PlayerRow(
    player: PlayerDto,
    isYou: Boolean = false,
    selected: Boolean = false,
    onClick: (() -> Unit)? = null,
    roleLabel: String? = null
) {
    val borderColor = when {
        selected -> Crimson
        isYou -> Gold
        else -> Color.Transparent
    }
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, borderColor, RoundedCornerShape(14.dp))
            .then(if (onClick != null) Modifier.clickable { onClick() } else Modifier),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = SurfaceCard)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(10.dp)
                    .clip(CircleShape)
                    .background(if (player.connected) AliveGreen else DeadGrey)
            )
            Spacer(Modifier.width(10.dp))
            Text(
                text = "${player.seat}.",
                color = MutedText,
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp
            )
            Spacer(Modifier.width(8.dp))
            Column(modifier = Modifier.weight(1f)) {
                val youTag = stringResource(R.string.tag_you)
                val hostTag = stringResource(R.string.tag_host)
                val tags = buildList {
                    if (isYou) add(youTag)
                    if (player.isHost) add(hostTag)
                }
                Text(
                    text = player.name + if (tags.isNotEmpty())
                        "  ·  " + tags.joinToString(" ") else "",
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = if (isYou) FontWeight.Bold else FontWeight.Normal,
                    color = if (player.alive) MaterialTheme.colorScheme.onSurface
                    else MutedText
                )
                val aliveText = stringResource(R.string.status_alive)
                val eliminatedText = stringResource(R.string.status_eliminated)
                val offlineText = stringResource(R.string.status_offline)
                val status = buildString {
                    append(if (player.alive) aliveText else eliminatedText)
                    if (!player.connected) append(" · $offlineText")
                    (roleLabel ?: player.role)?.let { append(" · $it") }
                }
                Text(text = status, color = MutedText, fontSize = 13.sp)
            }
            if (selected) {
                Text("✓", color = Crimson, fontWeight = FontWeight.Bold, fontSize = 20.sp)
            }
        }
    }
}

@Composable
fun CountdownChip(seconds: Int?) {
    if (seconds == null) return
    val urgent = seconds <= 5
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(if (urgent) Crimson.copy(alpha = 0.25f) else SurfaceCard)
            .border(1.dp, if (urgent) Crimson else Color(0xFF33333F), RoundedCornerShape(50))
            .padding(horizontal = 12.dp, vertical = 5.dp)
    ) {
        Text(
            text = stringResource(R.string.ends_in, seconds),
            color = if (urgent) Crimson else Gold,
            fontWeight = FontWeight.Bold,
            fontSize = 14.sp
        )
    }
}

@Composable
fun SectionTitle(text: String) {
    Text(
        text = text,
        style = MaterialTheme.typography.titleLarge,
        color = MaterialTheme.colorScheme.onSurface,
        modifier = Modifier.padding(vertical = 6.dp)
    )
}

@Composable
fun InfoBanner(text: String, accent: Color = Gold) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = SurfaceCard)
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(14.dp),
            style = MaterialTheme.typography.bodyLarge,
            color = accent
        )
    }
}

@Composable
fun PlayerList(
    players: List<PlayerDto>,
    myId: String,
    modifier: Modifier = Modifier,
    roleDefinitions: Map<String, RoleDefDto> = emptyMap()
) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        players.forEach { player ->
            PlayerRow(
                player = player,
                isYou = player.playerId == myId,
                roleLabel = player.role?.let { roleDefinitions[it]?.name ?: it }
            )
        }
    }
}

/** EN | ID segmented toggle, always visible top-right; labels never translate. */
@Composable
fun LanguageToggle(currentLang: String, onSelect: (String) -> Unit) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(SurfaceCard)
            .border(1.dp, Color(0xFF33333F), RoundedCornerShape(50))
            .padding(3.dp),
        horizontalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        listOf("en" to "EN", "id" to "ID").forEach { (code, label) ->
            val selected = currentLang == code
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(50))
                    .background(if (selected) Crimson else Color.Transparent)
                    .clickable { onSelect(code) }
                    .padding(horizontal = 10.dp, vertical = 4.dp)
            ) {
                Text(
                    text = label,
                    color = if (selected) Color.White else MutedText,
                    fontWeight = FontWeight.Bold,
                    fontSize = 12.sp
                )
            }
        }
    }
}
