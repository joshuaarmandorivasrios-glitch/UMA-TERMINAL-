# Cambios
## Final
Proyectos separados con permisos por agente; stderr aparte; crear carpeta, renombrar, copiar y borrar en el panel; renombrar sesiones; uma.sh restart/status/restore; correcciones de SECURITY.md.
Cambio incompatible: se elimina la URL con token.
Pruebas: las esperas fijas se sustituyen por sondeo con límite; la prueba de URL con token ahora exige rechazo (401).


## Agent Workspace v4 (experimental)
- Added asynchronous, bounded multi-step agent jobs and persistent activity events.
- Added workspace list/read/search/write/mkdir/delete and argv-only process execution.
- Added exact-operation approvals, a separate human approval credential, and automatic file backups.
- Added authenticated local HTTP endpoints, OpenAPI contract, and a Termux CLI to inspect jobs and approve operations.
- Added runtime and HTTP integration tests plus GitHub Actions CI.
- ChatGPT direct connectivity, PTY/live terminal streaming, and Android device validation remain pending.


## Relay v1 — fundamento experimental
- Added a SQLite-backed authenticated relay queue, device enrollment, polling, command status and event records.
- Added control/device credential separation and argv-only command validation.
- Relay is loopback-only and not deployed to the public Internet; Vercel integration and node polling client remain pending.
- Added relay HTTP integration tests to the test suite.

## 0.2.1-preview — Bloque 6

- Motor de trabajos con cola acotada, concurrencia limitada, logs acotados, cancelación y reanudación protegida.
- Vista de Trabajos con métricas de cola, progreso, eventos y cancelación local.
- Diagnóstico ampliado para fallos API/red, recursos, React, consola y backend, con redacción reforzada.
- Refresco del registro de proyectos para sincronizar cambios CLI con la consola ya iniciada.


## Perfiles de desarrollo y diagnóstico de toolchain
- Añadidos perfiles `nova`, `python`, `web`, `native` y `full` para comprobar herramientas requeridas y opcionales.
- Añadido diagnóstico de versiones y generación de planes de instalación por familia de gestor, sin instalación automática ni elevación de privilegios.
- Añadidas pruebas, integración en `uma.sh test` y CI, y documentación de uso y límites.


## Terminal interactiva xterm — bloque de experiencia
- Sustituida la vista de texto por xterm.js con renderizado ANSI, cursor, scrollback y ajuste de tamaño PTY.
- Añadida barra táctil móvil para Ctrl, Esc, Tab, flechas y señales comunes.
- Añadido build web en la rama de terminal completa y dependencias fijadas en package-lock.
- La compatibilidad de aplicaciones TUI complejas aún requiere pruebas en Android real; el transporte de salida continúa basado en polling.
