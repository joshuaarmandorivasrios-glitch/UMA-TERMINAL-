package com.uma.mobile

import android.app.Activity
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.Gravity
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.nio.charset.StandardCharsets
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/**
 * Independent Android shell preview.
 *
 * Android's ordinary app sandbox does not expose a POSIX PTY. This preview uses
 * /system/bin/sh with piped stdin/stdout: useful for command execution, but not
 * a replacement for the POSIX PTY backend and not compatible with full-screen
 * TUI applications, terminal resize, or complete ANSI interaction.
 */
class MainActivity : Activity() {
    private val mainHandler = Handler(Looper.getMainLooper())
    private lateinit var output: TextView
    private lateinit var status: TextView
    private lateinit var command: EditText
    @Volatile private var shellActive = false
    @Volatile private var ptyFd = -1
    @Volatile private var shellPid = -1
    private var readerThread: Thread? = null
    private var outputChars = 0
    private val outputLimit = 180_000
    private lateinit var workspace: File

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        workspace = File(filesDir, "workspace").apply { mkdirs() }
        buildInterface()
        appendOutput("UMA Mobile Preview\n")
        appendOutput("Runtime Android independiente · almacenamiento privado\n")
        appendOutput("Workspace: ${workspace.name}/\n")
        appendOutput("Aviso: shell sin PTY; aplicaciones TUI y ANSI completos no están soportados.\n\n")
        startShell()
    }

    private fun buildInterface() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(18), dp(16), dp(12))
            setBackgroundColor(0xFFF4F6F8.toInt())
        }
        val heading = TextView(this).apply {
            text = "UMA"
            textSize = 28f
            setTextColor(0xFF15202B.toInt())
            typeface = Typeface.DEFAULT_BOLD
        }
        root.addView(heading)
        val subtitle = TextView(this).apply {
            text = "ENTORNO LOCAL ANDROID"
            textSize = 11f
            letterSpacing = 0.12f
            setTextColor(0xFF64748B.toInt())
        }
        root.addView(subtitle)
        status = TextView(this).apply {
            text = "Iniciando shell local…"
            textSize = 12f
            setPadding(0, dp(12), 0, dp(12))
            setTextColor(0xFF0F766E.toInt())
        }
        root.addView(status)
        val scroll = ScrollView(this).apply {
            setBackgroundColor(0xFF101820.toInt())
            isFillViewport = true
        }
        output = TextView(this).apply {
            textSize = 12f
            typeface = Typeface.MONOSPACE
            setTextColor(0xFFE2E8F0.toInt())
            setPadding(dp(12), dp(12), dp(12), dp(12))
            setTextIsSelectable(true)
        }
        scroll.addView(output)
        root.addView(scroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        command = EditText(this).apply {
            hint = "Escribe un comando…"
            setSingleLine(true)
            textSize = 14f
            imeOptions = EditorInfo.IME_ACTION_SEND
            setOnEditorActionListener { _, actionId, _ ->
                if (actionId == EditorInfo.IME_ACTION_SEND) { sendCommand(); true } else false
            }
        }
        root.addView(command)
        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.END
        }
        actions.addView(Button(this).apply {
            text = "Reiniciar"
            setOnClickListener { stopShell(); startShell() }
        })
        actions.addView(Button(this).apply {
            text = "Enviar"
            setOnClickListener { sendCommand() }
        })
        actions.addView(Button(this).apply {
            text = "Detener"
            setOnClickListener { stopShell() }
        })
        root.addView(actions)
        val foot = TextView(this).apply {
            text = "Solo comandos dentro del sandbox de UMA · Sin root · Sin Termux"
            textSize = 10f
            setTextColor(0xFF64748B.toInt())
            setPadding(0, dp(8), 0, 0)
        }
        root.addView(foot)
        setContentView(root)
    }

    private fun startShell() {
        if (shellActive) return
        try {
            val handles = NativePty.nativeSpawn(workspace.absolutePath, 28, 100)
            if (handles.size < 2 || handles[0] < 0 || handles[1] <= 0) {
                throw IOException("El backend PTY no devolvió identificadores válidos")
            }
            ptyFd = handles[0].toInt()
            shellPid = handles[1].toInt()
            shellActive = true
            Log.i("UMA_PTY", "PTY_STARTED")
            status.text = "PTY ACTIVA · /system/bin/sh · Android"
            appendOutput("[PTY Android iniciada · sesión local del operador]\r\n")
            readerThread = thread(name = "uma-android-pty-reader", isDaemon = true) {
                val buffer = ByteArray(8192)
                try {
                    while (shellActive) {
                        val count = NativePty.nativeRead(ptyFd, buffer)
                        if (count > 0) {
                            val chunk = String(buffer, 0, count, StandardCharsets.UTF_8)
                            if (chunk.contains("\r\nUMA_ANDROID_PTY_IO_OK\r\n")) Log.i("UMA_PTY", "PTY_IO_OK")
                            mainHandler.post { appendOutput(chunk) }
                        } else if (count < 0) {
                            break
                        } else {
                            Thread.sleep(20)
                        }
                    }
                } catch (error: InterruptedException) {
                    Thread.currentThread().interrupt()
                    val probe = "echo UMA_ANDROID_PTY_IO_OK\r".toByteArray(StandardCharsets.UTF_8)
            var probeOffset = 0
            val probeDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2)
            while (probeOffset < probe.size && System.nanoTime() < probeDeadline) {
                val written = NativePty.nativeWrite(ptyFd, probe.copyOfRange(probeOffset, probe.size))
                if (written < 0) throw IOException("La PTY no aceptó la prueba de entrada/salida")
                if (written == 0) Thread.sleep(10) else probeOffset += written
            }
            if (probeOffset != probe.size) throw IOException("Tiempo límite en prueba PTY")
        } catch (error: Exception) {
                    mainHandler.post { appendOutput("\r\n[PTY detenida: ${error.javaClass.simpleName}]\r\n") }
                } finally {
                    shellActive = false
                    mainHandler.post { status.text = "PTY DETENIDA" }
                }
            }
        } catch (error: Exception) {
            Log.e("UMA_PTY", "PTY_START_FAILED", error)
            shellActive = false
            status.text = "No se pudo iniciar la PTY"
            appendOutput("[Error: ${error.message ?: error.javaClass.simpleName}]\n")
        }
    }

    private fun sendCommand() {
        val line = command.text.toString()
        if (line.isBlank()) return
        if (!shellActive || ptyFd < 0) {
            appendOutput("[La PTY no está activa]\r\n")
            return
        }
        val bytes = (line + "\r").toByteArray(StandardCharsets.UTF_8)
        try {
            var offset = 0
            val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2)
            while (offset < bytes.size && System.nanoTime() < deadline) {
                val written = NativePty.nativeWrite(ptyFd, bytes.copyOfRange(offset, bytes.size))
                if (written < 0) throw IOException("La PTY rechazó la entrada")
                if (written == 0) Thread.sleep(10) else offset += written
            }
            if (offset != bytes.size) throw IOException("Tiempo límite al enviar entrada")
            command.text.clear()
        } catch (error: Exception) {
            appendOutput("[No se pudo enviar el comando: ${error.message ?: error.javaClass.simpleName}]\r\n")
        }
    }

    private fun stopShell() {
        val fd = ptyFd
        val pid = shellPid
        shellActive = false
        ptyFd = -1
        shellPid = -1
        if (fd >= 0 || pid > 0) {
            try { NativePty.nativeClose(fd, pid) } catch (_: Exception) {}
        }
        status.text = "PTY DETENIDA"
        appendOutput("\r\n[PTY detenida]\r\n")
    }

    private fun appendOutput(value: String) {
        if (!::output.isInitialized) return
        output.append(value)
        outputChars += value.length
        if (outputChars > outputLimit) {
            val current = output.text.toString()
            val keep = current.takeLast(outputLimit / 2)
            output.text = "[Salida anterior recortada]\n$keep"
            outputChars = output.text.length
        }
        output.post {
            val layout = output.layout
            if (layout != null) {
                val bottom = layout.getLineTop(output.lineCount) - output.height
                if (bottom > 0) output.scrollTo(0, bottom)
            }
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    override fun onDestroy() {
        stopShell()
        super.onDestroy()
    }
}
