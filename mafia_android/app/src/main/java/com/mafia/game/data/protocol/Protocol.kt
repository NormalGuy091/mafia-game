package com.mafia.game.data.protocol

import kotlinx.serialization.json.Json
import java.io.EOFException
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.nio.ByteBuffer

/**
 * Wire-compatible with the Python server (networking/protocol.py):
 * 4-byte big-endian unsigned length N, then N bytes of UTF-8 JSON.
 * A single read() is never assumed to return a whole message.
 */
object Framing {
    const val MAX_MESSAGE_BYTES = 64 * 1024

    fun encode(text: String, out: OutputStream) {
        val body = text.toByteArray(Charsets.UTF_8)
        require(body.isNotEmpty() && body.size <= MAX_MESSAGE_BYTES) {
            "message size out of range: ${body.size}"
        }
        val header = ByteBuffer.allocate(4).putInt(body.size).array()
        synchronized(out) {
            out.write(header)
            out.write(body)
            out.flush()
        }
    }

    /** Returns null on a clean EOF exactly at a frame boundary. */
    fun readFrame(input: InputStream): String? {
        val header = readExactly(input, 4, allowCleanEof = true) ?: return null
        val length = ByteBuffer.wrap(header).int
        if (length <= 0 || length > MAX_MESSAGE_BYTES) {
            throw IOException("invalid message length $length")
        }
        val body = readExactly(input, length, allowCleanEof = false)!!
        return String(body, Charsets.UTF_8)
    }

    private fun readExactly(input: InputStream, count: Int, allowCleanEof: Boolean): ByteArray? {
        val buffer = ByteArray(count)
        var offset = 0
        while (offset < count) {
            val read = input.read(buffer, offset, count - offset)
            if (read < 0) {
                if (allowCleanEof && offset == 0) return null
                throw EOFException("connection closed in the middle of a message")
            }
            offset += read
        }
        return buffer
    }
}

/** Shared JSON config: tolerant of additive server fields (CLI/Android interop). */
val MafiaJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    explicitNulls = true
}

class GameException(val code: String, message: String) : Exception(message)
