# UMA — Hoja de ruta de 10 bloques grandes

Rama de trabajo actual: feat/uma-complete-dev-terminal-v1. La rama main permanece intacta.

## Principios
- El núcleo, la ejecución y la consola web viven en el dispositivo/equipo del usuario; Vercel no es requisito ni runtime.
- La consola web es un cliente local; no convierte el navegador en un servidor remoto de ejecución.
- Los agentes no heredan la terminal interactiva del operador.
- NOVA-ALERT-1 permanece independiente; no se modifican código, corpus ni pesos sin autorización explícita.
- Cada bloque incluye implementación, pruebas, documentación y auditoría de seguridad.

## Bloques
1. **Terminal inmersiva:** PTY local real, pantalla dedicada, entrada/salida, sesiones, límites, parada de procesos y controles loopback.
2. **Gestor de sesiones:** varias terminales, pestañas, historial, reconexión y persistencia segura de metadatos.
3. **Workspace de proyectos:** explorador, editor, búsqueda, creación y edición con diff, guardado y recuperación.
4. **Git/GitHub:** múltiples repositorios, ramas, estado, diff, commits y sincronización bajo aprobación.
5. **Agentes y adaptadores:** identidades separadas, registro de proveedores/modelos, capacidades declaradas y permisos por proyecto.
6. **Motor de trabajos:** colas, tareas largas, concurrencia acotada, logs, cancelación y reanudación.
7. **Seguridad y gobierno:** aprobaciones exactas, secretos, sandbox donde sea viable, auditoría, cuotas, backups y kill switch.
8. **MCP e integraciones:** servidor MCP local, catálogo de herramientas y conectores con permisos mínimos.
9. **Automatizaciones:** scheduler, flujos, eventos, disparadores, notificaciones y ejecución condicionada.
10. **Plataforma final:** estabilización del core, interfaz web, empaquetado Android y desktop Linux/Windows, actualizaciones y pruebas de compatibilidad.

## Estado de los bloques 1 y 2 — Terminal y sesiones

- PTY POSIX local con entrada/salida, redimensionamiento, parada de grupo de procesos y cierre de sesiones al detener el servicio.
- Hasta seis sesiones activas por defecto, máximo configurable de ocho, entrada acotada y buffer limitado por sesión.
- Pestañas independientes, creación, renombrado, detención, cierre y eliminación de registros.
- Historial de comandos ↑/↓ aislado por sesión durante la vida de la vista; no se guarda en disco.
- Metadatos mínimos persistentes en `~/.uma/terminal/sessions.json`, directorio `0700`, archivo `0600` y escritura atómica.
- Las sesiones que estaban activas tras una interrupción se recuperan como `interrupted`; no se simulan procesos vivos.
- Corregida la decodificación UTF-8 incremental por sesión y el renombrado de sesiones históricas.
- Agent Tests #547 pasó con Python 3.9, 3.11 y 3.14 (29 pruebas de terminal por versión). Operations Studio Build #336 pasó.
- Android APK #55 terminó con éxito: APK compilado y smoke test de runtime/PTY en emulador. Esto no equivale a validación en el Samsung real.

## Bloque 3 — Workspace multi-proyecto

### Base implementada

- `uma_projects.py` registra hasta 100 carpetas de proyecto con IDs estables, nombre, carpeta canónica y proyecto activo.
- Alta, activación y baja del registro desde el CLI local: `bash uma.sh projects add|list|activate|remove`. El navegador no puede registrar rutas arbitrarias.
- Registro en `~/.uma/projects.json`, directorio privado `0700`, archivo `0600` y escritura atómica. La API no revela rutas absolutas.
- Explorador independiente del Agent Bridge: cambia entre raíces registradas, lista y lee archivos UTF-8 de hasta 256 KiB; excluye secretos, carpetas protegidas, enlaces simbólicos y binarios.
- Las raíces registradas no pueden superponerse.
- Las nuevas terminales pueden iniciarse en la raíz del proyecto seleccionado; cada sesión conserva su ID y nombre de proyecto.
- El Agent Bridge permanece limitado a la raíz indicada en `agent-start`; seleccionar un proyecto en la UI no amplía los permisos del agente.

### Mejora de interfaz actual

- La vista Workspace incorpora filtro por nombre dentro de la carpeta actual.
- Los archivos UTF-8 permitidos se abren en un editor, con vista comparativa entre original y propuesta.
- El guardado envía una solicitud al endpoint local existente y verifica el SHA-256 original para detectar modificaciones concurrentes.
- El navegador no escribe directamente: el Agent Bridge crea un trabajo y la aprobación humana se mantiene en Termux. La UI comunica expresamente que la solicitud no significa que el archivo ya esté guardado.
- No se han añadido creación o borrado de archivos desde la web.
- Commit de interfaz: `8630ad49db66a5fed4bef7e2c942e2ec03ce5765`.
- Operations Studio Checks #337 está en ejecución para validar el cambio. La validación manual en Android/Brave sigue pendiente.

### Pendientes antes de aceptar el bloque

- Búsqueda recursiva por contenido con límites de recorrido, exclusión de secretos y cancelación.
- Creación controlada de archivos y carpetas con aprobación, comprobación de colisiones y rutas seguras.
- Diff de líneas más preciso y recuperación/restauración de versiones respaldadas.
- Pruebas automatizadas del flujo de guardado, conflicto SHA y permisos same-origin.
- Validación manual en Samsung/Brave del editor, aprobación en Termux y resultado final del trabajo.

## Bloque 4 — Git/GitHub: implementación inicial

- `uma_git.py` detecta repositorios Git cuya raíz coincide exactamente con un proyecto registrado. No permite que una carpeta registrada acceda al repositorio padre.
- Consultas disponibles: estado de rama/árbol de trabajo, conteo adelante/detrás del upstream, ramas locales/remotas, historial reciente y diff de una ruta concreta.
- La consulta de diffs bloquea rutas sensibles (`.env*`, credenciales, claves privadas, carpetas de configuración y secretos). Los resultados están limitados por tamaño.
- La consola web incorpora una vista Git de solo lectura. No ejecuta stage, commit, switch, pull ni push desde el navegador.
- Las operaciones que modifican el repositorio están disponibles desde el CLI local y requieren confirmación interactiva exacta.
- La reparación del supervisor y el gestor Git requieren validación en Android/Termux antes de declarar aceptado el bloque.

## Plataforma Android y puertas de aceptación

- Existe una aplicación Android nativa Gradle/Kotlin con runtime Python integrado, Operations Studio empaquetado, API local loopback y token efímero.
- Android APK #55 pasó en emulador, pero faltan instalación y pruebas reales en el Samsung: arranque, teclado, entrada/salida, orientación, varias sesiones, cierre, reinicio y modo sin conexión.
- Verificar la experiencia web en Brave Android.
- Ejecutar auditoría integrada de seguridad, límites de memoria/procesos y ciclo de vida Android antes de declarar aceptados los bloques 1 y 2.
- Ejecutar el segundo diagnóstico general del núcleo antes de integrar tecnologías o proveedores externos.
- No hacer merge a `main`, despliegue final ni publicación sin autorización.
