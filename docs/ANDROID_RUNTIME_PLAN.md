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

Se añadió android/ con una aplicación Kotlin nativa independiente de Termux. La preview Android ahora incorpora backend PTY POSIX nativo JNI/C/NDK y xterm.js empaquetado offline en WebView. Ejecuta /system/bin/sh dentro del sandbox privado, transmite entrada/salida, redimensiona el PTY y cierra el grupo de procesos. El workflow instala JDK 17, Node 22, Android SDK 35, NDK 27.0.12077973 y CMake 3.22.1.

Esta entrega es una base ejecutable, no el runtime UMA completo. La vista ahora utiliza xterm.js local, conectado al PTY nativo mediante un puente JavaScript sin red. La preview mantiene una sola sesión visible y cierra procesos al cerrar la Activity. No conserva sesiones en segundo plano ni integra el Agent Runtime. Tampoco incorpora todavía Python Agent Runtime, Agent Bridge, gestor de toolchains, Storage Access Framework, notificaciones/ciclo de vida prolongado ni Operations Studio empaquetado.

### Pendientes obligatorios antes de declarar el bloque Android terminado

1. Validar el backend PTY y el renderer xterm.js en el Samsung físico, incluidos TUI, resize, señales y cierre de procesos.
2. Integrar el núcleo local y el motor de trabajos con runtime compatible con Android/Bionic, sin asumir que los módulos POSIX actuales funcionan dentro de una APK.
3. Implementar acceso a carpetas autorizadas por el usuario mediante Storage Access Framework, sin permisos amplios innecesarios.
4. Añadir lifecycle seguro, recuperación y política de procesos en segundo plano.
5. Integrar Operations Studio, Toolchain Manager, proyectos, agentes, scheduler, backups y auditoría en el runtime de la aplicación.
6. Construir, instalar y probar la APK en el Samsung Android del usuario; validar offline, reinicio, sesiones, archivos, seguridad y recuperación.

No anunciar la preview como UMA terminada ni como sustituto de Termux.

## Actualización de la validación Android — 31-12-2026

- El workflow se ejecuta ahora en Ubuntu 24.04 y Android API 34 para evitar el fallo de arranque de emulador observado en Ubuntu 26.04/API 35.
- El APK preview se publica como artifact antes de la prueba del emulador, para separar la disponibilidad del binario de la infraestructura de emulación.
- Maven Central respondió HTTP 429 durante el build de Ubuntu 24.04. Se añadió un mirror de Maven Central para reducir la dependencia del endpoint que limitó solicitudes; la ejecución siguiente debe confirmarlo.
- La prueba de emulador exige XTERM_READY, PTY_STARTED y PTY_IO_OK. Una compilación correcta por sí sola no acredita la PTY ejecutándose.

 
## Runtime Python embebido — decisión técnica y validación

Se incorporó Chaquopy 17.2.0 como integración Gradle del intérprete Python 3.14 dentro de la APK, con ABI arm64-v8a para dispositivos Android actuales y x86_64 para emulador. La documentación oficial confirma compatibilidad de Chaquopy 17.2 con AGP 7.3–9.5, Python 3.14 y esas ABI; la licencia oficial declara que el SDK es libre y de código abierto desde 12.0.1. Esto permite reutilizar los módulos Python existentes sin instalar Termux. No convierte automáticamente todos los módulos en compatibles con Android: la app debe comprobar imports y capacidades del sistema.

La primera prueba de runtime importa los módulos principales (runtime, bridge, consola, proyectos, Git, seguridad, backups, scheduler, toolchain y diagnósticos) y ejecuta una llamada fija de prueba a /system/bin/sh. La disponibilidad de subprocess en Android está sujeta a restricciones de plataforma; se debe probar cada función que dependa de procesos, señales o IPC y sustituir las rutas incompatibles por adaptadores Android nativos. No se habilitan aún Agent Bridge ni servicios de red hasta terminar la integración y el control de ciclo de vida.

Referencias técnicas: https://chaquo.com/chaquopy/doc/current/android.html ; https://chaquo.com/chaquopy/license/ ; https://docs.python.org/3.14/using/android.html.


## Operations Studio dentro de Android — integración inicial

El workflow construye el bundle React/Vite y lo empaqueta en los assets de la APK. En el arranque, el runtime Python embebido inicializa AgentRuntime, LocalScheduler, Agent Bridge, ProjectRegistry, TerminalManager, DiagnosticStore, AgentRegistry y la API de Operations Studio; los servidores enlazan exclusivamente a 127.0.0.1 en puertos efímeros. WebView abre el mismo origen loopback y no depende de Termux ni Vercel. El workspace inicial se guarda en el sandbox privado de la aplicación.

La APK requiere permiso INTERNET para loopback y una Network Security Config que permite HTTP solo a 127.0.0.1/localhost; el backend no escucha en interfaces LAN. Las acciones de aprobación humana se integrarán con un diálogo nativo antes de habilitar escrituras y ejecución desde la UI Android. La persistencia de servicios y el ciclo de vida prolongado siguen sujetos a pruebas del dispositivo.

La inicialización Android ejecuta una prueba funcional del TerminalManager Python: crea PTY, escribe un comando de prueba, verifica la salida y cierra la sesión. El smoke test de emulador exige además que Operations Studio se sirva y renderice desde el mismo origen local.

 
## Aprobaciones Android y WebView

Operations Studio muestra un control de aprobación solo cuando existe una operación pendiente. El control invoca el puente nativo Android, que obtiene los detalles directamente del runtime y presenta un diálogo de revisión; el fingerprint no se entrega a JavaScript. Al confirmar, el runtime ejecuta su método de aprobación con la huella exacta del paso y la política de un solo uso. WebView bloquea navegación fuera del origen 127.0.0.1:puerto asignado y del HTML local de recuperación.

 
### Protección de la API local Android

El servidor de consola embebido recibe un token aleatorio de 256 bits generado en memoria por MainActivity. Todas las rutas /api/ requieren la cabecera X-UMA-Local-Token, además de host loopback y validación de origen. El token se obtiene desde el puente JavaScript nativo de la WebView local y no se persiste ni se registra. Las ejecuciones Termux/desktop conservan su modo loopback/same-origin sin exigir este token adicional.
