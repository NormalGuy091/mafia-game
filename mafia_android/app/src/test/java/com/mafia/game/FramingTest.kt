package com.mafia.game

import com.mafia.game.data.model.Envelope
import com.mafia.game.data.protocol.Framing
import com.mafia.game.data.protocol.MafiaJson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.InputStream

/** InputStream that returns at most [chunk] bytes per read, like a busy socket. */
class ChunkedInputStream(private val data: ByteArray, private val chunk: Int) : InputStream() {
    private var pos = 0
    override fun read(): Int = if (pos < data.size) data[pos++].toInt() and 0xFF else -1
    override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
        if (pos >= data.size) return -1
        val count = minOf(chunk, length, data.size - pos)
        System.arraycopy(data, pos, buffer, offset, count)
        pos += count
        return count
    }
}

class FramingTest {

    private fun framed(vararg texts: String): ByteArray {
        val out = ByteArrayOutputStream()
        texts.forEach { Framing.encode(it, out) }
        return out.toByteArray()
    }

    @Test
    fun fragmentedFrameIsReassembled() {
        val json = """{"type":"ping","request_id":null,"payload":{}}"""
        val stream = ChunkedInputStream(framed(json), chunk = 1)
        assertEquals(json, Framing.readFrame(stream))
        assertNull(Framing.readFrame(stream))
    }

    @Test
    fun coalescedFramesAreSplit() {
        val first = """{"type":"ping","request_id":null,"payload":{}}"""
        val second = """{"type":"chat","request_id":"9","payload":{"text":"hi"}}"""
        val stream = ByteArrayInputStream(framed(first, second))
        assertEquals(first, Framing.readFrame(stream))
        assertEquals(second, Framing.readFrame(stream))
        assertNull(Framing.readFrame(stream))
    }

    @Test
    fun oversizedLengthIsRejected() {
        val bad = ByteArray(4 + 4)
        // 0x7FFFFFFF length header
        bad[0] = 0x7F; bad[1] = 0xFF.toByte()
        val stream = ByteArrayInputStream(bad)
        assertThrows(java.io.IOException::class.java) { Framing.readFrame(stream) }
    }

    @Test
    fun envelopeRoundTrips() {
        val envelope = Envelope("vote", "abc", kotlinx.serialization.json.JsonObject(emptyMap()))
        val out = ByteArrayOutputStream()
        Framing.encode(MafiaJson.encodeToString(Envelope.serializer(), envelope), out)
        val decoded = MafiaJson.decodeFromString(
            Envelope.serializer(), Framing.readFrame(ByteArrayInputStream(out.toByteArray()))!!
        )
        assertEquals("vote", decoded.type)
        assertEquals("abc", decoded.requestId)
    }
}
