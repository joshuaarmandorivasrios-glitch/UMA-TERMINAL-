# UMA Mobile Preview (Android)

Esta aplicación Kotlin es independiente de Termux. Integra un runtime Python 3.14 embebido mediante Chaquopy, Operations Studio empaquetado offline, AgentRuntime, Agent Bridge, scheduler local, registro de proyectos, gestor de sesiones PTY Python, diagnósticos y perfiles de agentes. Mantiene además un backend PTY POSIX JNI/C/NDK como terminal local de recuperación. No solicita root.

## Alcance implementado en la preview

- APK Android debug con JDK 17, Gradle 8.11.1, Android SDK 35, NDK 27.0.12077973 y CMake 3.22.1.
- Python 3.14 embebido con Chaquopy para cargar módulos UMA dentro del proceso de la app.
- Inicio local de AgentRuntime, Agent Bridge, LocalScheduler, ProjectRegistry, TerminalManager, DiagnosticStore, AgentRegistry y Operations Studio.
- API y Agent Bridge enlazados únicamente a 127.0.0.1 en puertos efímeros.
- Token aleatorio efímero de 256 bits para las rutas /api; no se persiste ni se comparte con Agent Bridge.
- Diálogo Android nativo para revisar el paso exacto y aprobar una sola operación sensible.
- TerminalManager Python crea una PTY real, ejecuta una prueba de entrada/salida y cierra la sesión antes de presentar la consola.
- Operations Studio y sus recursos se copian dentro del almacenamiento privado de la app; no requiere Vercel ni conexión externa.
- WebView limita navegación y subrecursos HTTP(S) al origen loopback, permite solo assets empaquetados, y aplica CSP restrictiva al HTML de la consola.
- PTY JNI/C y xterm.js local se conservan como ruta de recuperación si falla el arranque del runtime Python.

## Límites explícitos de esta vista previa

- Todavía no incluye Storage Access Framework para trabajar directamente con carpetas elegidas por el usuario; el workspace inicial vive en el sandbox privado de la app.
- No incluye aún un instalador de toolchains Android con catálogo de artefactos, hashes, licencias y actualización/desinstalación ARM64.
- El scheduler, backups y auditoría están disponibles en el núcleo Python; todavía falta exponer y validar todos sus flujos de gestión desde la interfaz Android.
- No hay servicio foreground ni garantía de procesos en segundo plano tras cierre del proceso Android. Las sesiones activas no sobreviven a la terminación del proceso; el historial marca sesiones interrumpidas.
- La compatibilidad con todas las aplicaciones TUI, señales y procesos prolongados necesita validación en el Samsung físico.
- La vista Git de Operations Studio es de consulta; las operaciones de escritura Git siguen en el CLI local.
- La preview no es la versión final de UMA ni sustituye todas las capacidades de Termux.

## Construcción

Con JDK 17, Node.js 22, npm, Android SDK platform 35, NDK 27.0.12077973, CMake 3.22.1 y Gradle 8.11.1:

```bash
npm ci --prefix apps/web
gradle -p android assembleDebug
```

El APK de depuración se genera en `android/app/build/outputs/apk/debug/app-debug.apk`. GitHub Actions compila y ejecuta el smoke test en un emulador Android.

 
## Runtime Python embebido Android

La APK incorpora Chaquopy 17.2.0 para ejecutar el núcleo Python dentro del proceso de la aplicación, con Python 3.14 y ABI arm64-v8a/x86_64. Chaquopy se distribuye como software libre y abierto; la página oficial de licencia indica que se eliminaron las restricciones de licencia desde 12.0.1. Se mantienen las atribuciones/licencias de CPython y de cada dependencia empaquetada. Fuentes: https://chaquo.com/chaquopy/license/ y https://chaquo.com/chaquopy/doc/current/android.html.

La prueba Android comprueba importación de módulos del núcleo y una llamada controlada a /system/bin/sh mediante subprocess. La disponibilidad de subprocess en Android no debe confundirse con soporte oficial completo de todas las APIs POSIX: las operaciones de procesos, señales, IPC y runtimes externos se validarán por separado antes de habilitar funciones completas.


La APK incluye ahora el build de Operations Studio y arranca el Agent Runtime, Agent Bridge, scheduler y API de consola en loopback dentro del proceso de la aplicación. El acceso HTTP se limita a 127.0.0.1 y la política de red de Android permite cleartext solo para loopback. La interfaz se sirve desde el mismo origen local para evitar CORS y no se abre ningún puerto LAN/Internet.

La validación integrada de Android inicia una sesión real con el TerminalManager Python, envía una instrucción fija, comprueba el eco de salida y cierra la sesión antes de mostrar Operations Studio. La PTY nativa JNI permanece como ruta de recuperación de la preview, no como sustituto del gestor de sesiones integrado.

 
En Android, los trabajos que requieren aprobación se presentan mediante un diálogo nativo con el paso exacto (operación, ruta y argumentos). La huella de aprobación permanece dentro del runtime Python y nunca se expone al JavaScript; la confirmación nativa aprueba un solo paso y el runtime vuelve a validar su huella antes de ejecutarlo. La navegación WebView se restringe al origen loopback de la consola y al HTML local de recuperación.

 
La API loopback incluida en la APK exige un token efímero aleatorio por ejecución, además de validar host y origen local. El token se entrega al JavaScript solo mediante el puente nativo del WebView local; no se guarda en archivos, URL, logs ni se comparte con el Agent Bridge. Las conexiones API desde otra aplicación local sin el token son rechazadas.
