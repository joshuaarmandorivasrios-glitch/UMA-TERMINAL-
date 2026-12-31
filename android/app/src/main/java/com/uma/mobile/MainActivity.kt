package com.uma.mobile

import android.app.Activity
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.Gravity
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.io.File
import java.io.IOException
import java.nio.charset.StandardCharsets
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.json.JSONObject
import com.chaquo.python.Python

/**
 * Independent Android terminal preview. Native PTY is provided by the NDK;
 * xterm.js is packaged locally and has no network access.
 */
class MainActivity : Activity() {
    private val mainHandler = Handler(Looper.getMainLooper())
    private lateinit var webView: WebView
    private lateinit var status: TextView
    private lateinit var workspace: File
    private val writerExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    @Volatile private var shellActive = false
    @Volatile private var ptyFd = -1
    @Volatile private var shellPid = -1
    @Volatile private var ptyGeneration = 0
    @Volatile private var terminalReady = false
    private var readerThread: Thread? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        workspace = File(filesDir, "workspace").apply { mkdirs() }
        buildInterface()
        webView.loadUrl("file:///android_asset/terminal.html")
        startPythonRuntime()
    }


    private fun startPythonRuntime() {
        thread(name = "uma-python-bootstrap", isDaemon = true) {
            try {
                val py = Python.getInstance()
                val result = py.getModule("uma_android_runtime")
                    .callAttr("self_test", filesDir.absolutePath)
                val summary = result.toString()
                Log.i("UMA_PYTHON", "PYTHON_RUNTIME_READY $summary")
                val report = JSONObject(summary)
                if (report.optBoolean("ok")) {
                    Log.i("UMA_PYTHON", "PYTHON_CORE_IMPORTS_OK")
                    mainHandler.post {
                        if (::status.isInitialized && status.text.toString().startsWith("PREPARANDO")) {
                            status.text = "NÚCLEO PYTHON ACTIVO"
                        }
                    }
                } else {
                    Log.e("UMA_PYTHON", "PYTHON_CORE_IMPORTS_FAILED $summary")
                }
                if (report.optBoolean("subprocess_ok")) {
                    Log.i("UMA_PYTHON", "PYTHON_SUBPROCESS_OK")
                } else {
                    Log.e("UMA_PYTHON", "PYTHON_SUBPROCESS_UNAVAILABLE $summary")
                }
            } catch (error: Exception) {
                Log.e("UMA_PYTHON", "PYTHON_RUNTIME_FAILED", error)
            }
        }
    }

    private fun buildInterface() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(12), dp(12), dp(8))
            setBackgroundColor(0xFFF4F6F8.toInt())
        }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val brand = TextView(this).apply {
            text = "UMA"
            textSize = 24f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(0xFF15202B.toInt())
        }
        header.addView(brand)
        status = TextView(this).apply {
            text = "PREPARANDO PTY…"
            textSize = 10f
            setTextColor(0xFF0F766E.toInt())
            setPadding(dp(10), 0, dp(6), 0)
        }
        header.addView(status, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        header.addView(Button(this).apply {
            text = "Reiniciar"
            setOnClickListener { stopShell(); startShell() }
        })
        header.addView(Button(this).apply {
            text = "Detener"
            setOnClickListener { stopShell() }
        })
        root.addView(header)

        webView = WebView(this).apply {
            setBackgroundColor(0xFF071116.toInt())
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = false
            settings.allowFileAccess = true
            settings.allowContentAccess = false
            settings.allowFileAccessFromFileURLs = false
            settings.allowUniversalAccessFromFileURLs = false
            settings.mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            addJavascriptInterface(TerminalBridge(), "UMA")
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView, url: String) {
                    super.onPageFinished(view, url)
                    view.evaluateJavascript("(typeof window.umaWrite === 'function')") { result ->
                        if (result == "true") {
                            terminalReady = true
                            Log.i("UMA_PTY", "XTERM_READY")
                            view.evaluateJavascript("window.umaFit && window.umaFit()", null)
                            startShell()
                        } else {
                            status.text = "XTERM NO DISPONIBLE"
                            Log.e("UMA_PTY", "XTERM_ASSETS_MISSING")
                        }
                    }
                }
            }
        }
        root.addView(webView, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        val footer = TextView(this).apply {
            text = "PTY NATIVA · XTERM LOCAL · SIN TERMUX · SIN RED"
            textSize = 9f
            setTextColor(0xFF64748B.toInt())
            setPadding(0, dp(7), 0, 0)
        }
        root.addView(footer)
        setContentView(root)
    }

    private fun startShell() {
        if (shellActive || !terminalReady) return
        try {
            val handles = NativePty.nativeSpawn(workspace.absolutePath, 28, 100)
            if (handles.size < 2 || handles[0] < 0 || handles[1] <= 0) {
                throw IOException("El backend PTY no devolvió identificadores válidos")
            }
            val fd = handles[0].toInt()
            val pid = handles[1].toInt()
            val generation = synchronized(this) {
                ptyGeneration += 1
                ptyFd = fd
                shellPid = pid
                shellActive = true
                ptyGeneration
            }
            Log.i("UMA_PTY", "PTY_STARTED")
            status.text = "PTY ACTIVA · ANDROID"
            writeTerminal("\r\nUMA Mobile · terminal local\r\nWorkspace privado: ${workspace.name}\r\n")
            readerThread = thread(name = "uma-android-pty-reader", isDaemon = true) {
                val buffer = ByteArray(8192)
                try {
                    while (shellActive && ptyGeneration == generation) {
                        val count = NativePty.nativeRead(fd, buffer)
                        if (count > 0) {
                            val chunk = String(buffer, 0, count, StandardCharsets.UTF_8)
                            if (chunk.contains("\r\nUMA_ANDROID_PTY_IO_OK\r\n")) {
                                Log.i("UMA_PTY", "PTY_IO_OK")
                            }
                            mainHandler.post { writeTerminal(chunk) }
                        } else if (count < 0) {
                            break
                        } else {
                            Thread.sleep(15)
                        }
                    }
                } catch (error: InterruptedException) {
                    Thread.currentThread().interrupt()
                } catch (error: Exception) {
                    Log.e("UMA_PTY", "PTY_READ_FAILED", error)
                } finally {
                    releasePtyFromReader(generation, fd, pid)
                }
            }
            writerExecutor.execute {
                try {
                    writeBytes(fd, generation, "echo UMA_ANDROID_PTY_IO_OK\r".toByteArray(StandardCharsets.UTF_8))
                } catch (error: Exception) {
                    Log.w("UMA_PTY", "PTY_SELF_TEST_FAILED", error)
                }
            }
        } catch (error: Exception) {
            Log.e("UMA_PTY", "PTY_START_FAILED", error)
            shellActive = false
            status.text = "PTY NO DISPONIBLE"
            writeTerminal("\r\n[No se pudo iniciar la PTY: ${error.message ?: error.javaClass.simpleName}]\r\n")
        }
    }

    private fun writeBytes(fd: Int, generation: Int, bytes: ByteArray) {
        if (!shellActive || ptyGeneration != generation || fd < 0) return
        var offset = 0
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2)
        while (offset < bytes.size && shellActive && ptyGeneration == generation &&
            System.nanoTime() < deadline) {
            val written = NativePty.nativeWrite(fd, bytes.copyOfRange(offset, bytes.size))
            if (written < 0) throw IOException("La PTY rechazó la entrada")
            if (written == 0) Thread.sleep(8) else offset += written
        }
        if (ptyGeneration == generation && offset != bytes.size) {
            throw IOException("Tiempo límite al enviar entrada")
        }
    }

    private fun writeTerminal(value: String) {
        if (!terminalReady || !::webView.isInitialized) return
        val encoded = JSONObject.quote(value)
        webView.evaluateJavascript("window.umaWrite && window.umaWrite($encoded)", null)
    }

    private fun stopShell() {
        val handles = synchronized(this) {
            ptyGeneration += 1
            shellActive = false
            val current = Pair(ptyFd, shellPid)
            ptyFd = -1
            shellPid = -1
            current
        }
        if (handles.first >= 0 || handles.second > 0) {
            try { NativePty.nativeClose(handles.first, handles.second) } catch (error: Exception) {
                Log.w("UMA_PTY", "PTY_CLOSE_FAILED", error)
            }
        }
        status.text = "PTY DETENIDA"
        writeTerminal("\r\n[PTY detenida]\r\n")
    }

    private fun releasePtyFromReader(generation: Int, fd: Int, pid: Int) {
        val shouldClose = synchronized(this) {
            if (ptyGeneration != generation || ptyFd != fd) {
                false
            } else {
                shellActive = false
                ptyFd = -1
                shellPid = -1
                true
            }
        }
        if (!shouldClose) return
        if (fd >= 0 || pid > 0) {
            try { NativePty.nativeClose(fd, pid) } catch (_: Exception) {}
        }
        mainHandler.post {
            if (ptyGeneration == generation) status.text = "PTY DETENIDA"
        }
    }

    inner class TerminalBridge {
        @JavascriptInterface
        fun send(value: String) {
            val bytes = value.toByteArray(StandardCharsets.UTF_8)
            val fd = ptyFd
            val generation = ptyGeneration
            try {
                writerExecutor.execute {
                    try { writeBytes(fd, generation, bytes) } catch (error: Exception) {
                        Log.w("UMA_PTY", "PTY_WRITE_FAILED", error)
                    }
                }
            } catch (_: Exception) {}
        }

        @JavascriptInterface
        fun resize(rows: Int, columns: Int) {
            val fd = ptyFd
            val generation = ptyGeneration
            if (shellActive && fd >= 0 && ptyGeneration == generation) {
                try { NativePty.nativeResize(fd, rows, columns) } catch (_: Exception) {}
            }
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    override fun onDestroy() {
        stopShell()
        terminalReady = false
        writerExecutor.shutdownNow()
        if (::webView.isInitialized) webView.destroy()
        super.onDestroy()
    }
}
