# UMA Mobile Preview (Android)

Este módulo es una aplicación Kotlin nativa e independiente de Termux. Incluye un backend PTY POSIX nativo mediante JNI/C/NDK y un emulador xterm.js empaquetado localmente. No necesita descargar la interfaz desde Internet ni solicita root.

## Alcance implementado

- APK Android debug con Gradle, Kotlin, Android SDK 35, NDK 27.0.12077973 y CMake 3.22.1.
- Shell /system/bin/sh dentro del sandbox privado de UMA.
- PTY nativa: /dev/ptmx, fork/setsid/execve, entrada/salida no bloqueante, resize ioctl y cierre del grupo de procesos.
- xterm.js y addon-fit incluidos como assets offline desde dependencias fijadas del proyecto web.
- Puente JavaScript limitado a entrada/salida y redimensionado PTY; Content Security Policy sin conexiones de red.
- Smoke test Android Emulator: verifica que xterm.js cargue y que la PTY arranque y complete una prueba de entrada/salida.

## Límites explícitos de esta vista previa

- Es una sola sesión visible; todavía no hay administrador multi-sesión persistente ni procesos garantizados en segundo plano.
- El shell es /system/bin/sh y solo puede ejecutar herramientas que Android o el sandbox de UMA tengan disponibles. No incluye aún un gestor de toolchains con runtimes Node/Python/Git instalables.
- No integra todavía Python Agent Runtime, Agent Bridge, scheduler, backup/restore, auditoría, proyectos/Git ni Operations Studio completo dentro de la APK.
- No integra Storage Access Framework para abrir carpetas seleccionadas por el usuario.
- xterm.js interpreta ANSI y resize PTY, pero la compatibilidad con todas las aplicaciones TUI, señales y procesos desacoplados requiere pruebas en dispositivo real.
- La Activity cierra la PTY al salir; no conserva sesiones tras cerrar la aplicación o reiniciar Android.

Por tanto, **esta APK es una terminal Android nativa funcional de vista previa, no la versión final de UMA ni una sustitución completa de Termux**. La integración del núcleo UMA, herramientas, proyectos, agentes, automatizaciones, seguridad y ciclo de vida Android sigue siendo obligatoria.

## Construcción

Con JDK 17, Node.js 22, npm, Android SDK platform 35, NDK 27.0.12077973, CMake 3.22.1 y Gradle 8.9:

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
