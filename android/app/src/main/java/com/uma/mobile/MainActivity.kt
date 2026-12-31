package com.uma.mobile

import android.app.Activity
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.BufferedReader
import java.io.BufferedWriter
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.nio.charset.StandardCharsets
import java.io.File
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
    private var shell: Process? = null
    private var writer: BufferedWriter? = null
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
        if (shell?.isAlive == true) return
        try {
            val process = ProcessBuilder("/system/bin/sh")
                .directory(workspace)
                .redirectErrorStream(true)
                .apply {
                    environment()["HOME"] = filesDir.absolutePath
                    environment()["TMPDIR"] = cacheDir.absolutePath
                    environment()["PATH"] = "/system/bin:/system/xbin"
                    environment()["TERM"] = "dumb"
                }
                .start()
            shell = process
            writer = BufferedWriter(OutputStreamWriter(process.outputStream, StandardCharsets.UTF_8))
            status.text = "SHELL ACTIVA · /system/bin/sh · sin PTY"
            readerThread = thread(name = "uma-android-shell-reader", isDaemon = true) {
                try {
                    BufferedReader(InputStreamReader(process.inputStream, StandardCharsets.UTF_8)).use { reader ->
                        while (true) {
                            val line = reader.readLine() ?: break
                            mainHandler.post { appendOutput(line + "\n") }
                        }
                    }
                } catch (error: Exception) {
                    mainHandler.post { appendOutput("\n[Lectura detenida: ${error.javaClass.simpleName}]\n") }
                } finally {
                    mainHandler.post {
                        if (shell === process) status.text = "SHELL DETENIDA"
                    }
                }
            }
            appendOutput("[Shell Android iniciada]\n")
        } catch (error: Exception) {
            status.text = "No se pudo iniciar la shell"
            appendOutput("[Error: ${error.message ?: error.javaClass.simpleName}]\n")
        }
    }

    private fun sendCommand() {
        val line = command.text.toString()
        if (line.isBlank()) return
        val activeWriter = writer
        if (shell?.isAlive != true || activeWriter == null) {
            appendOutput("[La shell no está activa]\n")
            return
        }
        try {
            activeWriter.write(line)
            activeWriter.newLine()
            activeWriter.flush()
            appendOutput("$ $line\n")
            command.text.clear()
        } catch (error: Exception) {
            appendOutput("[No se pudo enviar el comando: ${error.javaClass.simpleName}]\n")
        }
    }

    private fun stopShell() {
        try { writer?.close() } catch (_: Exception) {}
        writer = null
        val active = shell
        active?.destroy()
        try {
            if (active != null && !active.waitFor(800, TimeUnit.MILLISECONDS)) {
                active.destroyForcibly()
            }
        } catch (_: Exception) {
            active?.destroyForcibly()
        }
        shell = null
        status.text = "SHELL DETENIDA"
        appendOutput("\n[Shell detenida]\n")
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
