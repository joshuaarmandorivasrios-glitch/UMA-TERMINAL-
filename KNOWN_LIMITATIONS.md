# Limitaciones y pendiente
- ChatGPT: su conector admite OAuth o sin autenticación; UMA exige cabecera Bearer y no tiene OAuth,
  así que **ChatGPT no puede conectarse directamente** a esta versión.
- MCP escrito a mano: sin recursos, prompts, sesiones ni cancelación; no probado con el SDK oficial
  (no estaba disponible). Claude Code no probado.
- Sin API de GitHub, cambio de rama, stash, remotos ni resolución de conflictos.
- Sin delegación entre agentes, notificaciones, reintentos, edición o fechas en tareas.
- Sin PTY: no hay shell, programas interactivos, Ctrl/Alt/Shift ni señal de interrupción
  (Ctrl+C del panel mata el proceso).
- Editor sin números de línea, resaltado ni buscar/reemplazar. Sin árbol ni paneles redimensionables.
- NOVA: solo listado de archivos y ejecución aprobada; probado sin el repositorio real.
- Sin exportar/importar configuración. Sin probar en Android, Termux, ARM64 ni Windows.
- Las tareas programadas se guardan en el proyecto `principal` y solo corren con el servidor encendido.
