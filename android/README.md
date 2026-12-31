# UMA Mobile Preview (Android)

Este módulo introduce una aplicación Android nativa independiente de Termux. Se compila como APK debug mediante Gradle y usa únicamente APIs del SDK Android; no descarga runtimes ni instala paquetes en el dispositivo.

## Alcance implementado

- Aplicación Kotlin nativa, sandbox privado y workspace dentro de los archivos de UMA.
- Backend PTY POSIX nativo mediante JNI/C/NDK: `/dev/ptmx`, `fork`, `setsid`, `/system/bin/sh`, lectura/escritura no bloqueante, resize ioctl y cierre del grupo de procesos.
- No solicita root, acceso total a archivos, red ni permisos peligrosos. Requiere Android NDK 27.0.12077973 y CMake 3.22.1 para compilar.
- Compilación reproducible en CI con Android SDK y JDK 17.

## Límites explícitos de esta vista previa

Android no expone un PTY POSIX estándar a una aplicación ordinaria. Esta vista previa usa pipes, por lo que no ofrece TTY real, redimensionado PTY, control completo de señales, ANSI/TUI completo, múltiples sesiones persistentes, ni ejecución en segundo plano garantizada. Tampoco incluye todavía el núcleo Python Agent Runtime, el Operations Studio completo, el gestor de toolchains ni el acceso a carpetas elegidas por el usuario mediante Storage Access Framework.

Por tanto, **esta APK es una vista previa nativa funcional de shell, no la versión final de UMA**. No debe anunciarse como paridad completa con la consola web/Agent Bridge ni como sustituto de Termux. La integración completa requiere un backend Android/PTTY diseñado y probado para el sandbox, ciclo de vida/servicios, SAF, toolchains verificables y pruebas en dispositivos reales.

## Construcción

Desde esta carpeta, con JDK 17, Android SDK (platform 35 y build-tools instalados) y Gradle 8.9:

```bash
gradle assembleDebug
```

El APK de depuración se genera en `app/build/outputs/apk/debug/app-debug.apk`.
