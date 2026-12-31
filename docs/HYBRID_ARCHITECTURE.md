# UMA — Arquitectura local-first

## Objetivo

UMA es un entorno local e independiente para operaciones y desarrollo. El runtime vive en el dispositivo del usuario. La consola web, la terminal, los proyectos, los agentes, las automatizaciones y los respaldos deben poder funcionar sin depender de Vercel, GitHub, ChatGPT ni de un relay remoto.

Termux es el entorno temporal de desarrollo y validación en Android. No será el producto final ni un requisito permanente para la aplicación Android.

## Capas

1. **UMA Core local:** procesos, PTY, sistema de archivos, proyectos, Git, permisos, aprobaciones, auditoría, agentes, scheduler y trabajos.
2. **Consola web local:** interfaz estática propia y API Python same-origin, enlazados a loopback. La consola administra y observa el runtime del dispositivo.
3. **Android nativo — pendiente:** aplicación instalable que empaquetará la interfaz y el núcleo/adaptadores Android con permisos explícitos. No hay todavía proyecto Gradle, AndroidManifest ni APK en esta rama.
4. **Desktop — pendiente:** misma experiencia y contratos, con adaptadores de Linux/Windows. Windows ConPTY no se declara implementado.
5. **ChatGPT Companion — pendiente:** integración opcional con herramientas reales. UMA no dependerá de ChatGPT y seguirá funcionando si no se conecta.

## Herramientas de proyectos

- El Project Runner descubre tareas de los manifiestos de proyectos registrados: Node.js, Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make.
- La detección no ejecuta scripts ni instala dependencias. La ejecución requiere una tarea elegida por el operador y se realiza con argv, límites de tiempo y sin shell=True.
- Los gestores de paquetes y entornos Linux son adaptadores al host disponible; no se consideran un sistema operativo o kernel propio.
- La terminal PTY permite usar comandos interactivos del dispositivo. La capa de tareas añade acciones comunes y consistentes para iniciar, probar y construir proyectos sin memorizar cada gestor.

## Ejecución local actual

- `uma-web.sh dev` inicia la consola y API local para pruebas en Brave/Chrome.
- La API de consola escucha en `127.0.0.1:4174`.
- La consola sirve interfaz y API en `127.0.0.1:4174`, sin servidor de desarrollo adicional.
- La terminal PTY es una función del operador local; el Agent Bridge no recibe una shell interactiva.
- El Agent Bridge es un servicio separado, limitado a su raíz autorizada y necesario para las funciones de agentes/trabajos.
- La consola distingue el estado de la interfaz, la respuesta de la API y la salud del Agent Bridge.
- Los procesos de ejecución no viven en GitHub Actions ni en un proveedor web.

## Dependencias externas

- GitHub puede alojar el repositorio y ejecutar CI, pero no es requisito de runtime.
- Vercel no forma parte de la arquitectura de ejecución ni es necesario para la vista previa.
- El relay remoto está experimental y no debe exponerse a Internet. No se despliega ni se abre un túnel sin auditoría y autorización explícitas.
- La integración de ChatGPT es opcional; no se le entregan credenciales humanas ni aprobación de operaciones sensibles.

## Seguridad

- Identidades y credenciales separadas para agente, operador y relay.
- Aprobaciones humanas exactas para escritura, borrado, ejecución y operaciones Git con efectos.
- Límites de tamaño, tiempo, concurrencia, historial y salida.
- Rechazo de rutas protegidas y enlaces simbólicos; las comprobaciones de ruta no sustituyen un sandbox del SO.
- Auditoría encadenada, kill switch y respaldos recuperables.
- Loopback por defecto, sin CORS abierto ni tokens en URL.
- La terminal ejecuta con los permisos locales del usuario; no se considera sandbox.

## Estado por superficie

| Superficie | Estado |
|---|---|
| Runtime POSIX/Termux | Implementación activa; CI aprobada |
| Consola web local | Consola local implementada; validación manual del dispositivo pendiente |
| Terminal PTY local | Implementada; CI aprobada |
| Agent Bridge y trabajos | Implementados; prueba real completa en Android pendiente |
| MCP stdio local | Adaptador implementado; integración ChatGPT no conectada |
| Relay remoto | Experimental, no desplegado |
| Android nativo/APK | Preview Kotlin/Gradle; shell sin PTY; APK debug pendiente de CI y prueba en Samsung |
| Desktop Windows/ConPTY | Pendiente |

La arquitectura de la aplicación Android independiente, su Toolchain Manager y las puertas de aceptación están especificadas en `docs/ANDROID_RUNTIME_PLAN.md`.

## Criterio de finalización

No se declara UMA terminada solo por compilar. Se requiere CI, pruebas negativas, validación manual en Termux/Brave, dos diagnósticos generales, recuperación y auditoría. El empaquetado Android y la integración ChatGPT solo se aceptarán después de existir artefactos y pruebas de extremo a extremo.
