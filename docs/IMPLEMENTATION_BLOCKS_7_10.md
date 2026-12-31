# UMA — Arquitectura y alcance integrado de los bloques 7–10

Este documento fija el contrato técnico antes de conectar proveedores externos o instalar dependencias. La prioridad es terminar y estabilizar el núcleo local, no definir todavía el diseño visual definitivo.

## Principios

- UMA funciona localmente sin ChatGPT, Gemini, Claude, NOVA, Vercel, ni relay.
- La terminal interactiva pertenece al operador local; los agentes usan trabajos declarativos autorizados.
- Tokens de agente, operador y relay son credenciales distintas. Ningún adaptador recibe el token humano.
- Escritura, borrado, ejecución, cambios Git y automatizaciones con efectos requieren aprobación humana exacta.
- La validación de rutas y la aprobación no constituyen un sandbox del sistema operativo.
- NOVA-ALERT-1 no se incorpora al registro ni se modifica como parte de UMA.
- No se despliega, instala una dependencia externa ni se abre un puerto público sin decisión explícita.

## Bloque 7 — Seguridad y gobierno

### Resultado requerido
- Política por identidad, proyecto, operación y capacidad.
- Aprobaciones de un solo uso ligadas al hash canónico de operación, proyecto, solicitante y vencimiento.
- Revocación de credenciales/capacidades y kill switch para detener nuevas ejecuciones y cancelar procesos activos.
- Cuotas por agente/proyecto: trabajos activos, concurrencia, duración, entrada/salida y frecuencia.
- Auditoría encadenada por hash, verificación de integridad, permisos privados y exportación redactada.
- Backups con manifiesto, hash, validación y restauración conservadora.
- Endurecimiento frente a symlinks y carreras TOCTOU; documentar límites del host.

### Aceptación
Pruebas negativas para tokens incorrectos, aprobaciones expiradas/reutilizadas/alteradas, proyecto no autorizado, cuota excedida, kill switch y manipulación/restauración corrupta del registro.

## Bloque 8 — MCP e integraciones

- Servidor MCP local desacoplado del runtime y contrato REST.
- Catálogo de herramientas con esquemas estrictos, nombres versionados y capacidades mínimas.
- Herramientas iniciales de lectura/estado; operaciones mutables crean trabajos y esperan aprobación local.
- Transporte stdio local primero; HTTP solo loopback hasta tener relay HTTPS auditado.
- Adaptadores independientes y desactivables; ningún secreto vuelve al modelo.
- No asumir que ChatGPT puede alcanzar localhost ni que todas las cuentas admiten conectores personalizados.

### Aceptación
Pruebas de inicialización, descubrimiento, validación, autorización por proyecto, errores MCP, cierre limpio y ausencia de credenciales en respuestas/logs.

## Bloque 9 — Automatización

- Scheduler local persistente, desactivado por defecto y con zona horaria explícita.
- Flujos declarativos versionados con límites de pasos, dependencias, condiciones y política de reintento.
- Clave de idempotencia para evitar duplicados tras reinicios; recuperación conservadora.
- Disparadores locales de horario/eventos; webhooks remotos desactivados hasta relay seguro.
- Cada paso pasa por el mismo motor de permisos/aprobaciones; sin bypass de automatización.
- Pausa global/por flujo, cancelación, historial y notificaciones locales.

### Aceptación
Pruebas de reinicio, DST, duplicación, reintentos, cancelación, errores parciales y re-aprobación de operaciones sensibles.

## Bloque 10 — Plataforma y estabilización

- Contratos de plataforma para PTY, procesos, rutas, almacenamiento seguro, notificaciones y actualizaciones.
- POSIX Termux/Linux como backend activo; Android nativo y Windows ConPTY como adaptadores separados.
- Compatibilidad Windows preparada mediante interfaces/pruebas simuladas, pero no declarada completa sin Windows real.
- Instalación, diagnóstico, actualización, migración y recuperación reproducibles.
- API local versionada, OpenAPI coherente, health/readiness y capacidades reales.
- La interfaz actual es una consola funcional temporal; el diseño definitivo se decide después de recibir la demostración visual del usuario.

### Aceptación
Matriz por plataforma, actualización desde versión previa, recuperación tras apagado, arranque sin red y ausencia de afirmaciones no verificadas.

## Primera base de plataforma

El módulo uma_platform.py declara capacidades reales del host. POSIX/Termux reporta posix-pty; Windows reporta windows-adapter-planned y no ofrece backend PTY hasta implementar y probar ConPTY. Es un contrato de arquitectura, no una implementación Windows.

## Orden de integración

1. Gobierno y auditoría del runtime.
2. API de capacidades y herramientas MCP locales.
3. Scheduler y flujos sobre el motor de trabajos existente.
4. Integración en CLI y consola funcional, sin rediseño visual.
5. Compatibilidad, recuperación, documentación y pruebas.
6. Dos diagnósticos generales separados antes de instalar conectores/tecnologías externas.

## Criterio de finalización

No se declara terminado solo por compilar. Se requiere CI, pruebas negativas, validación manual en Termux/Brave y ambos diagnósticos. Los adaptadores Windows/Android nativos y conexión ChatGPT se etiquetarán como pendientes hasta probarlos en sus plataformas y cuentas reales.

## Kill switch local — primera integración

El AgentRuntime ahora ofrece un kill switch persistente en el directorio de estado. Mientras esté activo, rechaza nuevos trabajos y solicita cancelar los trabajos activos. Solo las rutas locales protegidas por el token humano permiten activarlo o liberarlo. CLI: `python agentctl.py safety status`, `python agentctl.py safety stop` y `python agentctl.py safety start`. La liberación verifica primero la integridad de la auditoría. No es un mecanismo de aislamiento de procesos ni sustituye los permisos del sistema operativo.


## Estado técnico real al 30-12-2026

### Implementado en esta rama
- Auditoría local encadenada por SHA-256, verificación de integridad y rechazo de operaciones cuando no puede verificarse.
- Kill switch persistente, separado del token de agente y protegido por aprobación humana local; su archivo se escribe con descriptor de directorio, temporal exclusivo aleatorio, rechazo de symlinks y reemplazo atómico. Una prueba confirma que no sigue el antiguo destino temporal simbólico.
- Rechazo de symlinks en la validación de rutas; esto reduce exposición, pero no elimina carreras TOCTOU ni crea un sandbox.
- MCP stdio local con catálogo limitado de herramientas, validación de parámetros y pruebas JSON-RPC propias.
- Scheduler de intervalos fijos, desactivado por defecto, con reclamación auditada antes del despacho y recuperación conservadora.
- Capacidades reales del host, identificando POSIX como backend activo y Windows ConPTY como pendiente.
- Restauración de respaldos con checksum, staging, límites de tamaño y rechazo de traversal, symlinks, hardlinks y archivos especiales.

### Pendiente antes de declarar completos los bloques 7–10
- Identidad criptográfica por agente, scopes por operación y cuotas independientes por agente/proyecto. Hoy existe un token de agente por instancia/proyecto y límites compartidos del runtime.
- Identidad independiente del solicitante y cuotas por agente: las aprobaciones ya son de un solo uso, caducan a los cinco minutos y se ligan a job, proyecto, índice y huella; todavía no incorporan una identidad criptográfica separada del agente solicitante.
- Manifiesto firmado/autenticado de respaldos, cifrado opcional y pruebas de recuperación completa en Termux. El comando de backup exige detener los servicios. La restauración ahora abre archivo/checksum y destino con descriptores, verifica una instantánea exacta del respaldo, extrae en staging privado, limita rutas/entradas/tamaño y cambia el estado mediante rename relativo con rollback.
- MCP validado con un cliente/SDK real; el adaptador actual tiene pruebas internas y solo transporte stdio local.
- Flujos declarativos con zona horaria, calendario/DST, condiciones, reintentos e idempotencia durable de extremo a extremo. El scheduler actual es de intervalos fijos y política at-most-once conservadora.
- Los dos diagnósticos generales estáticos están actualizados en `docs/DIAGNOSTICS_7_10.md`. La matriz CI 52995620648 terminó en success en Python 3.9, 3.11 y 3.14; la build web 52979284877 también terminó en success. Sigue pendiente la validación manual en Termux/Android/Brave.
- Validación automatizada completa en GitHub Actions; la suite local en Termux y la validación manual en Android/Brave siguen pendientes. Los dos diagnósticos estáticos actualizados están en `docs/DIAGNOSTICS_7_10.md`.
- Backend ConPTY y aplicación Android nativa quedan fuera de la validación actual; no se declaran implementados.

El checksum SHA-256 detecta corrupción accidental, pero no demuestra autenticidad frente a alguien que puede reemplazar el respaldo y su archivo .sha256. La restauración segura no equivale a un backup cifrado o firmado.


## Estado actualizado al 31-12-2026

### Validación automatizada verificada
- Agent Bridge Tests run 52995620648: éxito completo en Python 3.9, 3.11 y 3.14.
- Incluye compilación de módulos, runtime, Agent Bridge, registro de proyectos, Git workspace, agentes, diagnósticos, consola local, PTY, relay, capacidades, auditoría con bloqueo entre instancias, restauración de respaldos, MCP, scheduler, Project Runner multi-lenguaje y sintaxis Bash.
- Web Console Build run 52978379143: TypeScript y Vite build aprobados.
- La rama de trabajo permanece separada de main; no se ha hecho merge ni despliegue.

### Estado de las superficies
- Consola web local y terminal PTY: implementadas y con CI aprobada; falta la validación manual del usuario en Termux/Brave.
- Agent Bridge, runtime y scheduler: pruebas automatizadas aprobadas; falta prueba integral en el Samsung Android.
- ChatGPT Companion: existe el plugin privado UMA Companion v0.1.0 (plugins_6b35cbb243948191a1dac70932c60331), con cuatro Skills; sigue siendo Skills-only y aún no expone herramientas operativas ni está conectado al dispositivo. Se actualizará el mismo plugin después de la validación del núcleo Android.
- Project Runner: detecta y ejecuta tareas seleccionadas de Node.js, Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make; usa argv sin shell y no instala dependencias automáticamente.
- Android: el árbol del repositorio no contiene proyecto Gradle, AndroidManifest ni APK. El empaquetado nativo no está implementado.
- Vercel y relay remoto: no forman parte del runtime local ni están desplegados.

### Siguiente criterio de aceptación
Terminar la auditoría integrada, ejecutar los dos diagnósticos generales y validar en el dispositivo. Solo después se decide la integración operativa de ChatGPT y el empaquetado Android. No declarar finalizados los bloques 7–10 hasta completar esas validaciones.
