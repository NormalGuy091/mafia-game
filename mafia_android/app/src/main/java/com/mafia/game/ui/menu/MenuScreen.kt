package com.mafia.game.ui.menu

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.mafia.game.R
import com.mafia.game.data.ConnectionState
import com.mafia.game.data.StoredSettings
import com.mafia.game.ui.components.LanguageToggle
import com.mafia.game.ui.theme.Crimson
import com.mafia.game.ui.theme.MutedText
import com.mafia.game.ui.theme.SurfaceCard

@Composable
fun MenuScreen(
    settings: StoredSettings,
    connection: ConnectionState,
    busy: Boolean,
    currentLang: String,
    onLanguageChange: (String) -> Unit,
    onCreate: (host: String, port: Int, name: String) -> Unit,
    onJoin: (host: String, port: Int, name: String, roomCode: String) -> Unit
) {
    var host by remember(settings.host) { mutableStateOf(settings.host) }
    var portText by remember(settings.port) { mutableStateOf(settings.port.toString()) }
    var name by remember(settings.playerName) { mutableStateOf(settings.playerName) }
    var roomCode by remember { mutableStateOf("") }
    var attempted by remember { mutableStateOf(false) }

    val port = portText.toIntOrNull()
    val valid = host.isNotBlank() && !name.isBlank() && port != null && port in 1..65535
    val joinValid = valid && roomCode.trim().length >= 4

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Spacer(Modifier.height(24.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(
                text = stringResource(R.string.menu_title),
                style = MaterialTheme.typography.headlineMedium,
                color = Crimson
            )
            LanguageToggle(currentLang, onLanguageChange)
        }
        Text(
            text = stringResource(R.string.menu_subtitle),
            style = MaterialTheme.typography.bodyLarge,
            color = MutedText
        )

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = SurfaceCard)
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    stringResource(R.string.menu_before_play),
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface
                )
                Text(
                    stringResource(R.string.menu_before_play_body),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MutedText
                )
            }
        }

        OutlinedTextField(
            value = name,
            onValueChange = { name = it.take(24) },
            label = { Text(stringResource(R.string.label_player_name)) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            OutlinedTextField(
                value = host,
                onValueChange = { host = it.trim() },
                label = { Text(stringResource(R.string.label_server_ip)) },
                placeholder = { Text("192.168.1.42") },
                singleLine = true,
                modifier = Modifier.weight(1.6f)
            )
            OutlinedTextField(
                value = portText,
                onValueChange = { portText = it.filter { c -> c.isDigit() }.take(5) },
                label = { Text(stringResource(R.string.label_port)) },
                singleLine = true,
                modifier = Modifier.weight(0.8f)
            )
        }

        Text(
            when (connection) {
                ConnectionState.Connected -> stringResource(R.string.status_connected)
                ConnectionState.Connecting -> stringResource(R.string.status_connecting)
                ConnectionState.Reconnecting -> stringResource(R.string.status_reconnecting)
                ConnectionState.Disconnected -> stringResource(R.string.status_not_connected)
            },
            color = if (connection == ConnectionState.Connected) Crimson else MutedText,
            fontWeight = FontWeight.SemiBold
        )

        Button(
            onClick = {
                attempted = true
                if (valid) onCreate(host.trim(), port!!, name.trim())
            },
            enabled = valid && !busy,
            modifier = Modifier.fillMaxWidth().height(54.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Crimson)
        ) {
            if (busy) CircularProgressIndicator(color = Color.White, modifier = Modifier.padding(end = 8.dp))
            Text(stringResource(R.string.action_create_room), fontWeight = FontWeight.Bold)
        }

        OutlinedTextField(
            value = roomCode,
            onValueChange = { roomCode = it.uppercase().filter { c -> c.isLetterOrDigit() }.take(6) },
            label = { Text(stringResource(R.string.label_room_code_join)) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        OutlinedButton(
            onClick = {
                attempted = true
                if (joinValid) onJoin(host.trim(), port!!, name.trim(), roomCode.trim())
            },
            enabled = joinValid && !busy,
            modifier = Modifier.fillMaxWidth().height(54.dp)
        ) {
            Text(stringResource(R.string.action_join_room), fontWeight = FontWeight.Bold)
        }

        if (attempted && !valid) {
            Text(
                stringResource(R.string.hint_enter_name_ip_port),
                color = MaterialTheme.colorScheme.error
            )
        }
        Text(
            stringResource(R.string.tip_cross_play),
            style = MaterialTheme.typography.bodyMedium,
            color = MutedText
        )
    }
}
