package io.github.ccch1mneyyy.dsh_app.clipboard

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import java.io.ByteArrayOutputStream

/** Formats Flutter cannot decode itself (HEIC, AVIF, TIFF, some BMP) become PNG. */
object ImageTranscoder {
    fun toPng(bytes: ByteArray): ByteArray? = try {
        val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
        val out = ByteArrayOutputStream()
        val ok = bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
        bitmap.recycle()
        if (ok) out.toByteArray() else null
    } catch (_: Throwable) {
        null
    }
}
