# UMA Android Runtime — plan de independencia de Termux

## Objetivo del producto

La aplicación UMA debe instalarse y funcionar desde Android como aplicación independiente. Termux se utiliza únicamente como taller temporal para sincronizar, construir y validar el código. El runtime instalado de UMA no dependerá de Termux, de una distribución Linux externa, de Vercel, de GitHub ni de ChatGPT.

## Arquitectura propuesta

1. **Shell nativo del sistema:** adaptador Android que utiliza únicamente capacidades permitidas por Android y el espacio privado de la aplicación. No requiere root.
2. **UMA Core:** módulos Python de runtime, proyectos, tareas, auditoría, backups, scheduler, diagnósticos y contratos de Agent Bridge, empaquetados dentro de la aplicación o portados a componentes nativos cuando sea necesario.
3. **PTY Android:** backend PTY propio, probado en Android real. No se asumirá que la PTY de Termux funciona igual dentro de una app Android ordinaria.
4. **Toolchain Manager:** catálogo de herramientas compatibles con Android arm64, versiones, hashes, licencias, instalación en el directorio privado de UMA, actualización y desinstalación. No utilizará pkg ni dependerá del prefijo de Termux.
5. **Consola UMA:** interfaz web local o WebView empaquetada en la APK, conectada al core por un canal local autenticado. No abrirá puertos LAN ni Internet.
6. **Proyectos y archivos:** acceso al almacenamiento de la aplicación y a carpetas elegidas por el usuario mediante Storage Access Framework/URI grants. No se solicitará acceso total al almacenamiento sin una necesidad real.
7. **ChatGPT Companion:** integración opcional. UMA funciona completamente sin ChatGPT; el complemento solo recibe herramientas y permisos después de la auditoría y el emparejamiento.

## Herramientas y comandos

UMA ofrecerá una interfaz unificada para inspeccionar, ejecutar, probar, construir y depurar proyectos. El Project Runner ya detecta tareas de Node.js, Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make en el runtime de desarrollo actual.

En Android, cada herramienta debe tener un paquete/artefacto compatible, licencia comercialmente compatible, hash verificable, arquitectura arm64 y política de actualización. No se afirmará que un lenguaje está disponible hasta que su runtime esté incluido o se instale y pruebe correctamente.

## Restricciones Android

- Sin root ni modificación del sistema.
- Sin asumir que Android incluye bash, Python, Node, Git o gestores de paquetes Linux.
- Los procesos y archivos quedan sujetos al sandbox y permisos de la aplicación.
- Los comandos que necesiten herramientas externas deben utilizar toolchains empaquetadas y aisladas en el directorio privado de UMA.
- Las carpetas de usuario se autorizan mediante selección explícita y permisos persistentes del sistema.
- La terminal ejecuta con los permisos de UMA; no es un sandbox de procesos.
- La compatibilidad de PTY, señales, procesos hijos, almacenamiento y background execution se valida en el Samsung Android antes de declarar soporte.

## Puertas de implementación

1. Completar suite local, auditoría integrada y prueba manual de la consola actual en Termux/Brave.
2. Elegir y verificar el runtime Python/PTY Android y su licencia de uso comercial.
3. Crear proyecto Gradle/Kotlin, AndroidManifest, ciclo de vida, permisos y almacenamiento privado.
4. Integrar UMA Core y los adaptadores Android sin introducir dependencia de Termux.
5. Empaquetar la consola y el terminal; añadir Toolchain Manager con paquetes verificables.
6. Construir APK debug y probar instalación, reinicio, ejecución offline, procesos, archivos, respaldos y recuperación.
7. Revisar UI, corregir errores, definir diseño final y crear el logo con el usuario.
8. Firmar una versión release solo después de superar las pruebas y revisar licencias.

## Criterio de aceptación

Una instalación limpia de la APK debe iniciar UMA y ejecutar sus funciones soportadas sin Termux instalado ni abierto, sin Vercel/GitHub y sin conexión ChatGPT. La falta de una herramienta opcional debe mostrarse claramente, no simular disponibilidad.


## Estado de implementación — 31-12-2026

La aplicación Android ya no es solo el shell JNI inicial. La APK integra Chaquopy/Python 3.14, importa los módulos principales del núcleo, arranca AgentRuntime, Agent Bridge, LocalScheduler, ProjectRegistry, TerminalManager, DiagnosticStore, AgentRegistry y Operations Studio. El gestor PTY Python ejecuta una prueba real de entrada/salida al arrancar; la PTY JNI/xterm.js offline queda como modo de recuperación. Los servicios escuchan solo en loopback y la API local exige un token efímero de 256 bits.

La consola se sirve desde assets privados empaquetados, con CSP restrictiva y WebView bloqueando solicitudes HTTP(S) fuera del origen loopback. Las operaciones sensibles muestran un diálogo nativo que enseña el paso exacto y autoriza una sola vez. El reinicio de servicios espera al cierre anterior para evitar carreras.

La compilación Android y la subida del artefacto APK de preview ya terminaron correctamente en el run 53040527840. El smoke test del emulador sigue en ejecución; por tanto, no se considera todavía validado el arranque integrado. Tampoco se ha probado en el Samsung físico.

### Pendientes obligatorios antes de declarar el bloque Android terminado

1. Terminar y aprobar el smoke test Android Emulator sobre la revisión actual; después validar en el Samsung físico PTY, resize, señales, sesiones, cierre y recuperación.
2. Validar el runtime Chaquopy en dispositivo Android real, incluidos procesos, permisos POSIX y comportamiento Bionic durante una sesión prolongada.
3. Implementar Storage Access Framework para abrir carpetas elegidas por el usuario sin permisos amplios; integrar esas URI con el workspace de forma segura.
4. Completar ciclo de vida Android con servicio foreground cuando corresponda, notificación visible, cierre ordenado y recuperación tras interrupción del proceso.
5. Completar Toolchain Manager Android con catálogo verificable, compatibilidad ARM64, hashes/licencias y operaciones explícitas de instalación, actualización y desinstalación.
6. Exponer y validar en Operations Studio las funciones de scheduler, auditoría y backup/restore, con aprobación y recuperación seguras.
7. Instalar y probar la APK en el Samsung: funcionamiento offline, reinicio, almacenamiento, seguridad, sesiones y límites.

No anunciar la preview como UMA terminada ni como sustituto de Termux.

## Actualización de la validación Android — 31-12-2026

- El workflow se ejecuta ahora en Ubuntu 24.04 y Android API 34 para evitar el fallo de arranque de emulador observado en Ubuntu 26.04/API 35.
- El APK preview se publica como artifact antes de la prueba del emulador, para separar la disponibilidad del binario de la infraestructura de emulación.
- Maven Central respondió HTTP 429 durante el build de Ubuntu 24.04. Se añadió un mirror de Maven Central para reducir la dependencia del endpoint que limitó solicitudes; la ejecución siguiente debe confirmarlo.
- La prueba de emulador exige XTERM_READY, PTY_STARTED y PTY_IO_OK. Una compilación correcta por sí sola no acredita la PTY ejecutándose.

 
## Runtime Python embebido — decisión técnica y validación

Se incorporó Chaquopy 17.2.0 como integración Gradle del intérprete Python 3.14 dentro de la APK, con ABI arm64-v8a para dispositivos Android actuales y x86_64 para emulador. La documentación oficial confirma compatibilidad de Chaquopy 17.2 con AGP 7.3–9.5, Python 3.14 y esas ABI; la licencia oficial declara que el SDK es libre y de código abierto desde 12.0.1. Esto permite reutilizar los módulos Python existentes sin instalar Termux. No convierte automáticamente todos los módulos en compatibles con Android: la app debe comprobar imports y capacidades del sistema.

La prueba de runtime importa los módulos principales y ejecuta una llamada fija a /system/bin/sh. AgentRuntime, Agent Bridge, scheduler y consola ya se inician en loopback dentro de la app; el smoke test exige comprobar esos servicios y la PTY Python integrada. La disponibilidad de subprocess en Android está sujeta a restricciones de plataforma: cada función que dependa de procesos, señales o IPC debe validarse en emulador y dispositivo real.

Referencias técnicas: https://chaquo.com/chaquopy/doc/current/android.html ; https://chaquo.com/chaquopy/license/ ; https://docs.python.org/3.14/using/android.html.


## Operations Studio dentro de Android — integración inicial

El workflow construye el bundle React/Vite y lo empaqueta en los assets de la APK. En el arranque, el runtime Python embebido inicializa AgentRuntime, LocalScheduler, Agent Bridge, ProjectRegistry, TerminalManager, DiagnosticStore, AgentRegistry y la API de Operations Studio; los servidores enlazan exclusivamente a 127.0.0.1 en puertos efímeros. WebView abre el mismo origen loopback y no depende de Termux ni Vercel. El workspace inicial se guarda en el sandbox privado de la aplicación.

La APK requiere permiso INTERNET para loopback y una Network Security Config que permite HTTP solo a 127.0.0.1/localhost; el backend no escucha en interfaces LAN. Las rutas API exigen token efímero por ejecución. Las acciones sensibles muestran un diálogo nativo de aprobación de un solo uso; el fingerprint permanece dentro del runtime Python. El ciclo de vida prolongado sigue pendiente.

La inicialización Android ejecuta una prueba funcional del TerminalManager Python: crea PTY, escribe un comando de prueba, verifica la salida y cierra la sesión. El smoke test de emulador exige además que Operations Studio se sirva y renderice desde el mismo origen local.

 
## Aprobaciones Android y WebView

Operations Studio muestra un control de aprobación solo cuando existe una operación pendiente. El control invoca el puente nativo Android, que obtiene los detalles directamente del runtime y presenta un diálogo de revisión; el fingerprint no se entrega a JavaScript. Al confirmar, el runtime ejecuta su método de aprobación con la huella exacta del paso y la política de un solo uso. WebView bloquea navegación fuera del origen 127.0.0.1:puerto asignado y del HTML local de recuperación.

 
### Protección de la API local Android

El servidor de consola embebido recibe un token aleatorio de 256 bits generado en memoria por MainActivity. Todas las rutas /api/ requieren la cabecera X-UMA-Local-Token, además de host loopback y validación de origen. El token se obtiene desde el puente JavaScript nativo de la WebView local y no se persiste ni se registra. Las ejecuciones Termux/desktop conservan su modo loopback/same-origin sin exigir este token adicional.


### Estado CI de la preview integrada

Run 53040527840: Build Operations Studio, Build debug APK, verificación del APK y subida del artefacto completados con éxito. El smoke test falló porque el script solo esperaba cinco segundos y no capturó registros de inicio; esto no permite concluir que el runtime Android fallara. Run 53041994829 repite la prueba con espera de hasta 90 segundos, verificación de la API/UI y captura de logcat completo si el arranque falla. No se marca Android como validado hasta su conclusión.
