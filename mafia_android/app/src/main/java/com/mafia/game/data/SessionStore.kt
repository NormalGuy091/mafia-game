package com.mafia.game.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.mafia.game.data.model.SessionPayload
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class StoredSettings(
    val host: String = "",
    val port: Int = 5000,
    val playerName: String = ""
)

data class StoredCredentials(
    val roomCode: String,
    val playerId: String,
    val sessionToken: String
)

/**
 * Persists connection settings and the room session. The session token is
 * AES-GCM encrypted with an Android-Keystore-backed key before it touches
 * DataStore, and is never logged.
 */
class SessionStore(private val context: Context) {

    private val Context.dataStore by preferencesDataStore(name = "mafia_session")

    private object Keys {
        val HOST = stringPreferencesKey("host")
        val PORT = intPreferencesKey("port")
        val NAME = stringPreferencesKey("player_name")
        val ROOM_CODE = stringPreferencesKey("room_code")
        val PLAYER_ID = stringPreferencesKey("player_id")
        val TOKEN_ENC = stringPreferencesKey("session_token_enc")
    }

    val settings: Flow<StoredSettings> = context.dataStore.data.map { prefs ->
        StoredSettings(
            host = prefs[Keys.HOST] ?: "",
            port = prefs[Keys.PORT] ?: 5000,
            playerName = prefs[Keys.NAME] ?: ""
        )
    }

    val credentials: Flow<StoredCredentials?> = context.dataStore.data.map { prefs ->
        val token = prefs[Keys.TOKEN_ENC]?.let { TokenCipher.decrypt(it) }
        val room = prefs[Keys.ROOM_CODE]
        val player = prefs[Keys.PLAYER_ID]
        if (room != null && player != null && token != null) {
            StoredCredentials(room, player, token)
        } else null
    }

    suspend fun saveConnection(host: String, port: Int, playerName: String) {
        context.dataStore.edit { prefs ->
            prefs[Keys.HOST] = host
            prefs[Keys.PORT] = port
            prefs[Keys.NAME] = playerName
        }
    }

    suspend fun saveCredentials(payload: SessionPayload) {
        context.dataStore.edit { prefs ->
            prefs[Keys.ROOM_CODE] = payload.roomCode
            prefs[Keys.PLAYER_ID] = payload.playerId
            prefs[Keys.TOKEN_ENC] = TokenCipher.encrypt(payload.sessionToken)
        }
    }

    suspend fun clearCredentials() {
        context.dataStore.edit { prefs ->
            prefs.remove(Keys.ROOM_CODE)
            prefs.remove(Keys.PLAYER_ID)
            prefs.remove(Keys.TOKEN_ENC)
        }
    }

    suspend fun currentSettings(): StoredSettings = settings.first()
    suspend fun currentCredentials(): StoredCredentials? = credentials.first()
}

/**
 * App language preference ("en" | "id") in plain SharedPreferences so it
 * can be read synchronously in attachBaseContext before the UI starts.
 */
class LanguageStore(context: Context) {
    private val prefs = context.applicationContext
        .getSharedPreferences("mafia_prefs", Context.MODE_PRIVATE)

    fun get(): String = prefs.getString(KEY, "en")?.takeIf { it == "id" } ?: "en"

    fun set(lang: String) {
        prefs.edit().putString(KEY, if (lang == "id") "id" else "en").apply()
    }

    private companion object {
        const val KEY = "language"
    }
}

/** AES/GCM with a Keystore-held key; falls back to a hard failure (null) on error. */
object TokenCipher {
    private const val ALIAS = "mafia_session_token_key"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val IV_BYTES = 12
    private const val TAG_BITS = 128

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val combined = cipher.iv + cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(combined, Base64.NO_WRAP)
    }

    fun decrypt(encoded: String): String? = try {
        val combined = Base64.decode(encoded, Base64.NO_WRAP)
        if (combined.size <= IV_BYTES) {
            null
        } else {
            val cipher = Cipher.getInstance(TRANSFORMATION)
            val spec = GCMParameterSpec(TAG_BITS, combined.copyOfRange(0, IV_BYTES))
            cipher.init(Cipher.DECRYPT_MODE, key(), spec)
            String(cipher.doFinal(combined.copyOfRange(IV_BYTES, combined.size)), Charsets.UTF_8)
        }
    } catch (e: Exception) {
        null
    }
}
