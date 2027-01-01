package com.uma.mobile

import android.app.Activity
import android.app.AlertDialog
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
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import java.io.ByteArrayInputStream
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.ScrollView
import android.widget.Toast
import java.io.File
import java.io.IOException
import java.nio.charset.StandardCharsets
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.json.JSONObject
import com.chaquo.python.Python
import java.security.SecureRandom
import android.util.Base64

/**
 * Independent Android terminal preview. Native PTY is provided by the NDK;
 * xterm.js is packaged locally and has no network access.
 */
class MainActivity : Activity() {
    private val mainHandler = Handler(Looper.getMainLooper())
    private lateinit var webView: WebView
    @Volatile private var webViewDisposed = false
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
        startPythonRuntime()
    }


    @Volatile private var pythonServicesStarted = false
    @Volatile private var consolePort = -1
    private val localApiToken: String = ByteArray(32).also { SecureRandom().nextBytes(it) }
        .let { Base64.encodeToString(it, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING) }

    private fun startPythonRuntime() {
        thread(name = "uma-python-bootstrap", isDaemon = true) {
            try {
                val py = Python.getInstance()
                val report = JSONObject(py.getModule("uma_android_runtime")
                    .callAttr("self_test", filesDir.absolutePath).toString())
                Log.i("UMA_PYTHON", "PYTHON_RUNTIME_READY $report")
                if (!report.optBoolean("ok")) throw IOException("Fallaron imports del núcleo: " + report.optJSONObject("failures"))
                if (!report.optBoolean("subprocess_ok")) throw IOException("subprocess no está disponible: " + report.optString("subprocess_error"))

                val distDir = File(filesDir, "operations-studio")
                if (distDir.exists()) distDir.deleteRecursively()
                copyAssetTree("operations-studio", distDir)
                val indexFile = File(distDir, "index.html")
                if (!indexFile.isFile) throw IOException("No se encontró Operations Studio empaquetado")
                val indexHtml = indexFile.readText(Charsets.UTF_8)
                val csp = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; frame-src 'none'; object-src 'none'; base-uri 'self'; form-action 'self'\">"
                if (!indexHtml.contains("Content-Security-Policy")) {
                    if (!indexHtml.contains("<head>")) throw IOException("El HTML de Operations Studio no contiene head")
                    indexFile.writeText(indexHtml.replaceFirst("<head>", "<head>\n$csp"), Charsets.UTF_8)
                }

                val result = JSONObject(py.getModule("uma_android_runtime")
                    .callAttr("start_services", workspace.absolutePath,
                        File(filesDir, "uma-state").absolutePath, distDir.absolutePath, localApiToken).toString())
                if (!result.optBoolean("ok")) throw IOException(result.optString("error", "No se pudo iniciar el núcleo UMA"))
                val port = result.getInt("console_port")
                consolePort = port
                pythonServicesStarted = true
                Log.i("UMA_PYTHON", "PYTHON_CORE_IMPORTS_OK")
                Log.i("UMA_PYTHON", "PYTHON_SUBPROCESS_OK")
                if (result.optBoolean("terminal_smoke_ok")) Log.i("UMA_PYTHON", "PYTHON_CORE_PTY_OK")
                Log.i("UMA_APP", "OPERATIONS_STUDIO_SERVER_READY port=$port")
                mainHandler.post {
                    status.text = "NÚCLEO UMA ACTIVO"
                    webView.loadUrl("http://127.0.0.1:$port/")
                }
            } catch (error: Exception) {
                Log.e("UMA_PYTHON", "PYTHON_RUNTIME_FAILED", error)
                mainHandler.post {
                    status.text = "MODO DE RECUPERACIÓN"
                    webView.loadUrl("file:///android_asset/terminal.html")
                }
            }
        }
    }

    private fun copyAssetTree(assetPath: String, target: File) {
        val children = assets.list(assetPath) ?: emptyArray()
        if (children.isEmpty()) {
            target.parentFile?.mkdirs()
            assets.open(assetPath).use { input ->
                target.outputStream().use { output -> input.copyTo(output) }
            }
            return
        }
        target.mkdirs()
        for (child in children) {
            copyAssetTree("$assetPath/$child", File(target, child))
        }
    }

    private fun restartServices() {
        status.text = "REINICIANDO NÚCLEO…"
        stopPythonRuntime {
            startPythonRuntime()
        }
    }

    private fun stopServicesFromUi() {
        stopPythonRuntime {
            mainHandler.post { status.text = "SERVICIOS DETENIDOS" }
        }
    }

    private fun stopPythonRuntime(onStopped: (() -> Unit)? = null) {
        consolePort = -1
        if (!pythonServicesStarted) {
            onStopped?.invoke()
            return
        }
        thread(name = "uma-python-shutdown", isDaemon = true) {
            try {
                if (Python.isStarted()) Python.getInstance().getModule("uma_android_runtime").callAttr("stop_services")
            } catch (error: Exception) {
                Log.w("UMA_PYTHON", "PYTHON_STOP_FAILED", error)
            } finally {
                pythonServicesStarted = false
                onStopped?.let { callback -> mainHandler.post { callback() } }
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
            text = "INICIANDO UMA…"
            textSize = 10f
            setTextColor(0xFF0F766E.toInt())
            setPadding(dp(10), 0, dp(6), 0)
        }
        header.addView(status, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        header.addView(Button(this).apply {
            text = "Reiniciar"
            setOnClickListener { restartServices() }
        })
        header.addView(Button(this).apply {
            text = "Detener"
            setOnClickListener { stopServicesFromUi() }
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
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val uri = request.url
                    val localConsole = uri.scheme == "http" && uri.host == "127.0.0.1" && uri.port == consolePort
                    val bundledFallback = uri.toString() == "file:///android_asset/terminal.html"
                    return !(localConsole || bundledFallback)
                }

                override fun shouldInterceptRequest(view: WebView, request: android.webkit.WebResourceRequest): WebResourceResponse? {
                    val uri = request.url
                    if (uri.scheme == "http" || uri.scheme == "https") {
                        val localConsole = uri.scheme == "http" && uri.host == "127.0.0.1" && uri.port == consolePort
                        if (!localConsole) {
                            return WebResourceResponse("text/plain", "UTF-8", 403, "Blocked by UMA WebView policy",
                                emptyMap(), ByteArrayInputStream(ByteArray(0)))
                        }
                    } else if (uri.scheme == "file") {
                        val bundledAsset = uri.host.isNullOrEmpty() && uri.path?.startsWith("/android_asset/") == true
                        if (!bundledAsset) {
                            return WebResourceResponse("text/plain", "UTF-8", 403, "Blocked by UMA WebView policy",
                                emptyMap(), ByteArrayInputStream(ByteArray(0)))
                        }
                    }
                    return super.shouldInterceptRequest(view, request)
                }

                override fun onRenderProcessGone(
                    view: WebView,
                    detail: android.webkit.RenderProcessGoneDetail
                ): Boolean {
                    Log.e(
                        "UMA_APP",
                        "WEBVIEW_RENDER_PROCESS_GONE handled=true didCrash=${detail.didCrash()} priority=${detail.rendererPriorityAtExit()}"
                    )
                    terminalReady = false
                    val handles = synchronized(this@MainActivity) {
                        ptyGeneration += 1
                        shellActive = false
                        val current = Pair(ptyFd, shellPid)
                        ptyFd = -1
                        shellPid = -1
                        current
                    }
                    if (handles.first >= 0 || handles.second > 0) {
                        try {
                            NativePty.nativeClose(handles.first, handles.second)
                        } catch (error: Exception) {
                            Log.w("UMA_PTY", "PTY_CLOSE_AFTER_WEBVIEW_EXIT_FAILED", error)
                        }
                    }
                    val parent = view.parent as? ViewGroup
                    parent?.removeView(view)
                    view.destroy()
                    webViewDisposed = true
                    parent?.addView(
                        TextView(this@MainActivity).apply {
                            text = "La vista de UMA se reinició por un fallo del motor WebView. El núcleo local permanece protegido; reinicia la interfaz para volver a conectarte."
                            textSize = 14f
                            setTextColor(0xFFCBD5E1.toInt())
                            setPadding(dp(20), dp(24), dp(20), dp(24))
                            setBackgroundColor(0xFF071116.toInt())
                        },
                        LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            0,
                            1f
                        )
                    )
                    status.text = if (pythonServicesStarted) "NÚCLEO ACTIVO · VISTA RECUPERADA" else "VISTA WEBVIEW CERRADA"
                    return true
                }

                override fun onPageFinished(view: WebView, url: String) {
                    super.onPageFinished(view, url)
                    if (url.startsWith("http://127.0.0.1:")) {
                        view.evaluateJavascript(
                            "(async()=>{let ui=false;let api=false;" +
                                "for(let i=0;i<40;i++){const root=document.getElementById('root');ui=!!(root&&root.children.length>0);" +
                                "if(ui){try{const r=await fetch('/api/status',{headers:{'X-UMA-Local-Token':window.UMA.getLocalToken()}});" +
                                "api=r.ok;if(api)break;}catch(e){api=false;}}" +
                                "await new Promise(resolve=>setTimeout(resolve,250));}" +
                                "window.UMA.reportStudioReady(ui,api);})()",
                            null
                        )
                    } else {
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
        }
        root.addView(webView, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        val footer = TextView(this).apply {
            text = "NÚCLEO PYTHON · OPERATIONS STUDIO · API LOOPBACK"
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

    private fun showApprovalDialog(jobId: String, details: JSONObject) {
        val step = details.optJSONObject("step") ?: JSONObject()
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), dp(8))
            addView(TextView(this@MainActivity).apply {
                text = "UMA solicita autorización de un solo uso para el trabajo $jobId. Revisa la operación exacta antes de aprobar."
                textSize = 14f
                setPadding(0, 0, 0, dp(12))
            })
            addView(ScrollView(this@MainActivity).apply {
                addView(TextView(this@MainActivity).apply {
                    text = step.toString(2)
                    textSize = 12f
                    typeface = Typeface.MONOSPACE
                    setTextIsSelectable(true)
                })
            }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(240)))
        }
        AlertDialog.Builder(this)
            .setTitle("Aprobación humana")
            .setView(content)
            .setNegativeButton("No aprobar", null)
            .setPositiveButton("Aprobar una vez") { _, _ ->
                thread(name = "uma-approve-job", isDaemon = true) {
                    try {
                        val result = JSONObject(Python.getInstance().getModule("uma_android_runtime")
                            .callAttr("approve_job", jobId).toString())
                        mainHandler.post {
                            val message = if (result.optBoolean("ok")) "Operación aprobada. UMA continuará el trabajo."
                                else result.optString("error", "No se pudo aprobar la operación.")
                            Toast.makeText(this, message, Toast.LENGTH_LONG).show()
                        }
                    } catch (error: Exception) {
                        Log.e("UMA_PYTHON", "APPROVAL_FAILED", error)
                        mainHandler.post {
                            Toast.makeText(this, "No se pudo completar la aprobación.", Toast.LENGTH_LONG).show()
                        }
                    }
                }
            }
            .show()
    }

    inner class TerminalBridge {
        @JavascriptInterface
        fun getLocalToken(): String = localApiToken

        @JavascriptInterface
        fun reportStudioReady(uiReady: Boolean, apiReady: Boolean) {
            if (uiReady && apiReady && pythonServicesStarted) {
                Log.i("UMA_APP", "OPERATIONS_STUDIO_READY")
                mainHandler.post { status.text = "OPERATIONS STUDIO · ACTIVO" }
            } else {
                Log.e("UMA_APP", "OPERATIONS_STUDIO_NOT_READY ui=$uiReady api=$apiReady")
                mainHandler.post { status.text = "ERROR DE INTERFAZ O API" }
            }
        }

        @JavascriptInterface
        fun requestApproval(jobId: String) {
            if (!pythonServicesStarted) return
            thread(name = "uma-read-approval", isDaemon = true) {
                try {
                    val details = JSONObject(Python.getInstance().getModule("uma_android_runtime")
                        .callAttr("get_approval_details", jobId).toString())
                    mainHandler.post {
                        if (details.optBoolean("ok")) showApprovalDialog(jobId, details)
                        else Toast.makeText(this@MainActivity, details.optString("error", "No hay aprobación pendiente."),
                            Toast.LENGTH_LONG).show()
                    }
                } catch (error: Exception) {
                    Log.e("UMA_PYTHON", "APPROVAL_DETAILS_FAILED", error)
                    mainHandler.post {
                        Toast.makeText(this@MainActivity, "No se pudo leer la operación pendiente.", Toast.LENGTH_LONG).show()
                    }
                }
            }
        }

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
        stopPythonRuntime()
        terminalReady = false
        writerExecutor.shutdownNow()
        if (::webView.isInitialized && !webViewDisposed) webView.destroy()
        super.onDestroy()
    }
}
