# UMA — Implementación integrada de los bloques 7–10

Rama de trabajo: `feat/uma-blocks-7-10`
Base: `1b4ed72c8040580f6a89bf6ac52b6c7b982bdc5e` de `feat/uma-real-workspace-v1`.
La rama anterior se conserva intacta. `main` no se modifica y no se despliega nada.

## Objetivo

Completar una plataforma local-first que pueda gobernar proyectos, herramientas, trabajos y automatizaciones sin convertir el navegador, Vercel, GitHub Actions o un proveedor de IA en el host de ejecución. Android/Termux es el primer entorno de validación; Termux no será el runtime final obligatorio.

## Bloque 7 — Seguridad y gobierno

- Un único modelo de política explícita por dispositivo/proyecto/agente, con denegación por defecto y capacidades mínimas.
- Aprobaciones humanas ligadas a huella de operación, proyecto, dispositivo, caducidad y uso único. Ningún adaptador de IA recibe el secreto humano.
- Registro de auditoría append-only, rotación acotada, redacción de secretos y exportación revisable.
- Gestor de secretos local: referencias/alias y permisos; nunca valores secretos en UI, eventos, backups ordinarios o logs.
- Cuotas de trabajos, concurrencia, tiempo, bytes y almacenamiento; kill switch que bloquea nuevas ejecuciones y cancela procesos administrados.
- Backups verificables con manifiesto SHA-256, restauración validada y exclusión de credenciales por defecto.
- No afirmar que el aislamiento de procesos es un sandbox. Los comandos aprobados siguen usando los permisos del usuario hasta que exista un sandbox real por plataforma.

## Bloque 8 — MCP e integraciones

- Mantener la API REST versionada de UMA como contrato de producto; MCP es un adaptador, no el núcleo.
- Herramientas MCP pequeñas y tipadas para estado, proyectos autorizados, lectura segura, trabajos, eventos y propuestas.
- El adaptador no expone terminal PTY del operador, tokens, secretos, aprobaciones humanas ni rutas fuera del proyecto.
- Operaciones mutables crean propuestas/trabajos y esperan aprobación local exacta.
- Transporte local primero. El acceso remoto requerirá un relay HTTPS real, emparejamiento, caducidad/revocación, aislamiento y pruebas end-to-end; no abrir puertos del teléfono.
- No afirmar compatibilidad nativa con ChatGPT hasta implementar y probar un endpoint/host MCP compatible con los requisitos vigentes de la plataforma.

## Bloque 9 — Automatizaciones

- Scheduler local persistente, zona horaria explícita, límites de concurrencia y protección contra ejecuciones duplicadas tras reinicio.
- Flujos declarativos versionados con disparadores manuales, intervalos y eventos permitidos.
- Idempotencia, ventanas de ejecución, reintentos acotados, cancelación y registro de cada disparo.
- Tareas de solo lectura pueden ejecutarse según política. Escritura, borrado, Git remoto y procesos quedan en estado de aprobación; el scheduler nunca autoaprueba.
- Notificaciones locales y cola de eventos sin filtrar secretos.

## Bloque 10 — Plataforma y distribución

- Separar contratos del core de los adaptadores de sistema operativo; Android/Linux primero, Windows mediante backend ConPTY y pruebas dedicadas.
- Preparar empaquetado reproducible, configuración exportable sin secretos, migraciones de estado, actualización segura y recuperación.
- Mantener una consola web responsive; una app Android y un escritorio son clientes del mismo core local, no servidores remotos de ejecución.
- No declarar soporte Android nativo, Windows, ConPTY, sandbox ni instalación autónoma hasta compilar y probar artefactos reales en cada plataforma.
- No introducir dependencias obligatorias de pago ni instalar runtimes globales sin confirmación del operador.

## Orden integrado de implementación

1. Inventariar contratos, rutas, permisos, estado persistido, dependencias y limitaciones reales del código actual.
2. Implementar el gobierno compartido antes de exponer nuevas herramientas o automatizaciones.
3. Conectar MCP y automatizaciones únicamente a operaciones del core ya autorizadas.
4. Añadir adaptadores de plataforma y empaquetado sin duplicar lógica de permisos.
5. Actualizar UI, CLI, documentación, migraciones y pruebas como una sola entrega coherente.
6. Ejecutar dos diagnósticos finales independientes:
   - **Diagnóstico A — código/arquitectura:** revisión estática, compilación, pruebas unitarias/integración, límites, rutas, concurrencia, persistencia, compatibilidad y regresiones.
   - **Diagnóstico B — seguridad/operación:** amenazas, secretos, aprobaciones, aislamiento, kill switch, backups/restauración, automatizaciones, exposición de red y recuperación ante fallos.
7. Corregir hallazgos antes de considerar la entrega candidata a validación manual en Android.

## Criterios de aceptación

- CI Python y frontend en verde; suite completa reproducible.
- Pruebas negativas para rutas, permisos, tokens, origen, caducidad, replay, concurrencia, cancelación y fallos.
- Ningún secreto en Git, frontend, logs o reportes exportados.
- La consola no puede aprobar operaciones ni ejecutar shell arbitraria.
- El scheduler no autoaprueba operaciones sensibles.
- Relay y conectores remotos no se publican ni se habilitan sin HTTPS y pruebas end-to-end.
- Documentación y limitaciones reflejan exactamente lo que se probó.
- La rama de trabajo no se fusiona a `main` ni se despliega sin autorización expresa.

## Estado inicial

Esta rama se creó desde el commit validado de la rama anterior. La recuperación reciente del endpoint `/v1/queue` fue una reparación operativa local: el Agent Bridge antiguo se reinició de forma controlada y la UI Trabajos mostró correctamente los contadores. Esa reparación no cambia el código base ni demuestra todavía los bloques 7–10.
