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
