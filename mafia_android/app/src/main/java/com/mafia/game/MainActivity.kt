package com.mafia.game

import android.content.Context
import android.content.res.Configuration
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.mafia.game.data.LanguageStore
import com.mafia.game.ui.game.GameScreen
import com.mafia.game.ui.menu.MenuScreen
import com.mafia.game.ui.theme.Crimson
import com.mafia.game.ui.theme.MafiaTheme
import com.mafia.game.ui.theme.SurfaceCard
import com.mafia.game.viewmodel.GameViewModel
import java.util.Locale

class MainActivity : ComponentActivity() {

    override fun attachBaseContext(base: Context) {
        val lang = LanguageStore(base).get()
        val locale = if (lang == "id") Locale.Builder().setLanguage("id").build()
        else Locale.ENGLISH
        val config = Configuration(base.resources.configuration)
        config.setLocale(locale)
        super.attachBaseContext(base.createConfigurationContext(config))
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MafiaTheme {
                MafiaApp()
            }
        }
    }
}

@Composable
private fun MafiaApp(vm: GameViewModel = viewModel()) {
    val ui by vm.ui.collectAsState()
    val context = LocalContext.current
    var currentLang by remember { mutableStateOf(LanguageStore(context).get()) }
    val onLanguageChange: (String) -> Unit = { lang ->
        if (lang != currentLang) {
            currentLang = lang
            vm.setLanguage(lang)
            (context as? ComponentActivity)?.recreate()
        }
    }
    // Surface (not a plain Box) so default text content color is onSurface
    // (light) instead of black on our dark background.
    androidx.compose.material3.Surface(
        modifier = Modifier.fillMaxSize(),
        color = MaterialTheme.colorScheme.background,
        contentColor = MaterialTheme.colorScheme.onSurface
    ) {
        Column(
            Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
        ) {
            ui.error?.let { message ->
                Card(
                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                    colors = CardDefaults.cardColors(containerColor = SurfaceCard)
                ) {
                    Column(Modifier.padding(12.dp)) {
                        Text(message, color = Crimson)
                        Button(
                            onClick = { vm.clearError() },
                            colors = ButtonDefaults.buttonColors(containerColor = Crimson)
                        ) { Text(stringResource(R.string.action_dismiss)) }
                    }
                }
            }
            if (ui.gameState == null) {
                MenuScreen(
                    settings = ui.settings,
                    connection = ui.connection,
                    busy = ui.busy,
                    currentLang = currentLang,
                    onLanguageChange = onLanguageChange,
                    onCreate = { host, port, name -> vm.connectAndCreate(host, port, name) },
                    onJoin = { host, port, name, code ->
                        vm.connectAndJoin(host, port, name, code)
                    }
                )
            } else {
                GameScreen(ui, vm, currentLang, onLanguageChange)
            }
        }
    }
}
