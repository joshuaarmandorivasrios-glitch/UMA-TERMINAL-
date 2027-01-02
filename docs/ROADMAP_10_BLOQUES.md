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

## Entrega del bloque 1 — Terminal inmersiva
- PTY POSIX local iniciado por la consola local.
- Hasta seis sesiones activas por defecto (configurable; máximo absoluto de ocho) y buffer de salida limitado.
- Entrada acotada, redimensionamiento del PTY y parada del grupo de procesos.
- Rutas API exclusivas de terminal, same-origin obligatorio para operaciones POST y loopback obligatorio.
- Sin endpoint de terminal en Agent Bridge; los agentes no pueden usar esta shell.
- La consola cierra los procesos PTY al apagarse.
- La UI ocupa la pantalla completa y oculta la navegación del dashboard.

## Límites conocidos
- POSIX cubre Termux/Android y Linux. Windows requiere un backend ConPTY propio en el bloque 10.
- La shell ejecuta con los permisos de la cuenta local. No es un sandbox; no expongas la consola a Internet ni a una LAN.
- La terminal es para el operador local. Los agentes seguirán pasando por trabajos validados y aprobación humana.


## Entrega del bloque 2 — Gestor de sesiones
- Hasta seis pseudo-terminales PTY activas e independientes en paralelo por defecto; el límite configurable no supera ocho.
- Pestañas para cambiar de sesión sin detener los procesos de las demás.
- Crear, renombrar, detener y cerrar sesiones desde la consola local.
- Historial de comandos ↑/↓ aislado por sesión durante la vida de la vista; no se guarda en disco para evitar persistir posibles secretos.
- Metadatos mínimos persistentes en `~/.uma/terminal/sessions.json`: identificador, nombre, fechas y estado. Directorio `0700`, archivo `0600`, escritura atómica.
- Al reiniciar la consola, las sesiones que estaban activas se recuperan como `interrupted`; los procesos PTY no se restauran ni se simula que siguen vivos.
- Se conserva el límite de buffer de salida por sesión; máximo de seis sesiones activas por defecto y ocho como tope configurable.
- CI validado en Python 3.9, 3.11 y 3.14, compilación TypeScript/Vite y prueba manual confirmada por el usuario en Android/Termux/Brave.

 
## Entrega del bloque 3 — Workspace multi-proyecto
- Se añadió `uma_projects.py`: registro local de hasta 100 carpetas de proyecto, con IDs estables, nombre, carpeta canónica y proyecto activo.
- Alta, activación y baja del registro solo desde el CLI local del operador: `bash uma.sh projects add|list|activate|remove`. La interfaz web no puede registrar rutas arbitrarias.
- Registro en `~/.uma/projects.json`, directorio privado `0700`, archivo `0600` y escritura atómica. La API web no revela rutas absolutas.
- Explorador web independiente del Agent Bridge: cambia entre raíces registradas, lista y lee archivos UTF-8 de hasta 256 KiB, excluyendo secretos, carpetas protegidas, enlaces simbólicos y binarios.
- Las raíces registradas no pueden superponerse, para evitar que un proyecto exponga a otro por accidente.
- Las nuevas terminales pueden iniciarse en la raíz del proyecto seleccionado; cada sesión conserva su ID y nombre de proyecto.
- El Agent Bridge permanece limitado a la raíz indicada en `agent-start`; seleccionar un proyecto en la UI no amplía permisos del agente ni cambia su raíz autorizada.
- La selección de proyecto es local y same-origin. El navegador no tiene endpoints para crear o eliminar proyectos ni para escribir archivos.
- GitHub Actions run 125: matriz completa Python 3.9/3.11/3.14 aprobada; Web Console Build run 113 aprobado.
- Pendiente: sincronización y prueba manual del bloque 3 en Termux/Brave.


## Bloque 4 — Git/GitHub: implementación inicial

- Se añadió `uma_git.py`: detecta repositorios Git cuya raíz coincide exactamente con un proyecto registrado. No permite que una carpeta registrada acceda al repositorio padre.
- Consultas disponibles: estado de rama/árbol de trabajo, conteo adelante/detrás del upstream, ramas locales/remotas, historial reciente y diff de una ruta concreta.
- La consulta de diffs bloquea rutas sensibles (`.env*`, credenciales, claves privadas, carpetas de configuración y secretos). Los resultados están limitados por tamaño.
- La consola web incorpora una vista Git de solo lectura. No ejecuta stage, commit, switch, pull ni push desde el navegador.
- Las operaciones que modifican el repositorio están disponibles desde el CLI local y requieren confirmación interactiva exacta: `STAGE`, `COMMIT`, `BRANCH`, `PULL` o `PUSH`. Pull exige árbol limpio y fast-forward; push exige árbol limpio y que no existan commits remotos pendientes.
- El gestor no crea repositorios ni remotos automáticamente, no muestra URLs de remotos y no gestiona credenciales Git.
- Se corrigió el supervisor de servicios en `uma.sh`: ya no confía solo en `kill -0`; valida que el PID siga ejecutando el script esperado y elimina PID obsoletos. Se añadieron `console-start` y `console-stop` para administrar la consola local en segundo plano.
- CI incorpora pruebas Git en Python 3.9, 3.11 y 3.14, además de las pruebas de API Git de solo lectura.
- Validación Android/Termux pendiente: la reparación del supervisor y el nuevo gestor deben probarse en el dispositivo antes de declarar el bloque aceptado.


### Bloque 4 — CI aprobada

- Commit: `d8265f26e0b21a40bf130cef3a535f0b59728135`.
- Agent Bridge Tests run 141: éxito en Python 3.9, 3.11 y 3.14; incluye Git, consola, terminal, relay y sintaxis Bash.
- Web Console Build run 129: éxito; TypeScript y Vite.
- Falta únicamente validación manual en Android/Termux/Brave para cerrar la aceptación en el dispositivo.


## Bloque 5 — Centro de agentes y diagnóstico local

- Se añadió `uma_agents.py`: catálogo independiente de UMA Runtime, NOVA, Claude CLI y Codex CLI. Los adaptadores externos se registran por ejecutable local desde Termux; no se guardan claves API, contraseñas ni tokens.
- El estado distingue el Runtime conectado, adaptador ejecutable detectado y perfil sin configurar. Detectar un ejecutable NO se presenta como sesión autenticada ni como agente listo para conversar. El catálogo y los permisos son independientes por perfil.
- CLI: `bash uma.sh agents list`, `agents set nova /ruta/al/ejecutable`, `agents set claude claude`, `agents set codex codex`, `agents remove ID`.
- La vista Agentes muestra catálogo, capacidades y límites. La consola no ejecuta adaptadores ni comparte credenciales; la ejecución conversacional y el enrutamiento multiagente quedan para una etapa posterior con contratos de entrada/salida y permisos por adaptador.
- Se añadió `uma_diagnostics.py`: identificadores `UMA-AAAAMMDD-XXXXXX`, registro persistente local con máximo 200 reportes, deduplicación, límites de tamaño y redacción de patrones de tokens/contraseñas, URLs con credenciales y parámetros sensibles.
- La vista Diagnóstico captura errores JavaScript globales, promesas rechazadas, errores de renderizado React y excepciones no controladas del servidor local; permite generar un reporte manual, ver la traza y copiar un reporte completo mediante un botón. El reporte se conserva en `~/.uma/diagnostics.json` con permisos privados; solo se expone mediante API same-origin/loopback.
- El identificador es temporal de desarrollo. El reporte debe revisarse antes de compartirlo; la redacción reduce exposición accidental pero no garantiza eliminar todo dato privado de cualquier stack trace.
- API: `GET /api/agents`, `GET /api/diagnostics`, `POST /api/diagnostics/report` con validación de origen local. No se añade endpoint de aprobación ni de ejecución de agentes.
- CI añade pruebas específicas para registro de agentes, almacenamiento/redacción de diagnósticos y API.
- Validación Android/Termux/Brave y GitHub Actions pendiente; no declarar aceptado hasta comprobar ambos.


### Bloque 5 — CI aprobada

- Agent Bridge Tests run 141+1 (ID `52685128287`): **success** en Python 3.9, 3.11 y 3.14. Compilación, módulos base, runtime, bridge, proyectos, Git, adaptadores, diagnósticos, consola, PTY, relay y shell syntax aprobados.
- Web Console Build run 141+1 (ID `52685128257`): **success**; TypeScript y Vite.
- El último commit probado es `1c19f43c1de8507b6e97fbd9640a7686ff37cc2b`.
- Pendiente: sincronización y validación manual en Android/Termux/Brave.

## Bloque 6 — Motor de trabajos (implementación en rama)

- Se amplió el runtime con una cola limitada a 100 trabajos activos y un máximo configurable de 1–4 trabajadores concurrentes (2 por defecto). El historial local se conserva hasta 500 trabajos, eliminando primero los terminales más antiguos.
- Cada trabajo mantiene un registro acotado de hasta 200 eventos; el registro global JSONL se rota al superar 5 MB y conserva una ventana reciente.
- Se añadieron cancelación de trabajos en cola/en espera y cancelación cooperativa de procesos activos. Los procesos se terminan y se fuerza su cierre si no responden.
- Se añadió reanudación de trabajos fallidos/cancelados desde el paso pendiente. Las aprobaciones anteriores se invalidan: cualquier operación sensible vuelve a requerir la aprobación humana exacta.
- La salida de procesos se drena en streaming y se corta al superar 2 MB combinados; el resultado devuelto conserva solo la cola de hasta 64 KiB por canal. Se mantiene `shell=False`, argv y timeout máximo.
- Agent Bridge expone métricas de cola, cancelación autenticada y reanudación protegida por el token de aprobación humana. CLI: `bash uma.sh agentctl list|queue|show|events|cancel|resume|approve`. `bash uma.sh agent-restart` conserva la raíz y el puerto actuales al cargar una nueva versión del puente; el comando consulta los trabajos y se niega a reiniciar si detecta estados activos.
- La consola local añade una vista Trabajos con estado de cola, progreso, eventos recientes y cancelación same-origin. La web no puede reanudar ni aprobar operaciones.
- Se corrigió una causa de «Sin proyecto activo»: la consola mantenía una copia del registro cargada al arrancar y no veía altas/activaciones realizadas luego desde Termux. Ahora refresca el registro local antes de listar, abrir workspace, consultar Git o crear una terminal.
- Diagnóstico ampliado: captura de fallos de API HTTP y de red, errores JavaScript, rechazos de promesas, errores de recursos, errores `console.error` con objeto Error, errores de renderizado React y respuestas backend 5xx con identificador. Se amplió la redacción de claves API, cookies, credenciales y JWT.
- Los IDs siguen siendo locales/temporales; el informe se conserva en `~/.uma/diagnostics.json` con permisos privados y el usuario decide si lo copia/compartte. La captura no registra deliberadamente cuerpos de terminal ni contenido de archivos. La vista Diagnóstico incluye un botón de autoprueba que emite un ErrorEvent controlado y verifica el recorrido hasta el registro local sin romper la interfaz.
- Seguridad: cancelación web solo loopback + same-origin; reanudación y aprobación siguen en Termux con token humano. No se abre ningún puerto ni se añade ejecución remota directa.

**Validación CI:** GitHub Actions pasó en el commit `072460d10503fea4f402ed6971a58aba680b936d`: matriz Python 3.9/3.11/3.14 (run 231) y build TypeScript/Vite (run 219), ambos exitosos. **Pendiente:** sincronización y prueba manual en Android/Termux/Brave; no declarar aceptación final hasta esa validación.


## Estado verificado al 01-01-2027

### Bloques 1 y 2 — Terminal y gestor de sesiones

- El núcleo de terminal está implementado en `uma_terminal.py` con PTY POSIX real, entrada/salida, redimensionamiento, lectura continua, parada del grupo de procesos y cierre de todas las sesiones al detener el servicio.
- Límites actuales: seis sesiones activas por defecto, máximo configurable de ocho, entrada de hasta 16 KiB y buffer de salida de 256 KiB por sesión.
- La consola React utiliza xterm.js y FitAddon, ajusta el tamaño al contenedor/orientación, conserva el buffer visible por sesión durante la vista y ofrece pestañas, crear, renombrar, detener, cerrar y borrar registros.
- Los metadatos mínimos se guardan en `~/.uma/terminal/sessions.json` con directorio privado, archivo `0600`, escritura atómica y rechazo de enlaces simbólicos. No se guardan comandos, salida ni variables de entorno.
- Al recuperar metadatos de sesiones que seguían marcadas como activas tras una interrupción, se muestran como `interrupted`; no se reconstruyen procesos que ya no existen.
- La API de terminal es independiente del Agent Bridge. La shell interactiva pertenece al operador y no se comparte con agentes.
- Se añadieron pruebas reales de redimensionamiento PTY y privacidad del historial de metadatos. La compilación Android ahora también se dispara cuando cambia cualquier módulo Python raíz o el runtime Python empaquetado.
- La UI usa decodificación UTF-8 incremental por sesión para evitar corromper caracteres cuando un carácter multibyte queda dividido entre lecturas PTY; al borrar una sesión limpia su buffer, cursor y decodificador en memoria.
- El renombrado también admite sesiones históricas o interrumpidas después de reiniciar el gestor, sin reabrir ni simular sus procesos. La suite `test_uma_terminal.py` contiene 29 pruebas y pasó completa en Python 3.9, 3.11 y 3.14 (Agent Tests #547, commit `dd40259ff98ae3d0f0bf3787ffff049f82b6fbb3`). La compilación web #336 también pasó.
- El flujo Android #49 (commit `b01dd0eb8cf50d1e19a5da871e9093192a6a2e23`) terminó correctamente: APK generado, runtime Python 3.14, imports del núcleo, subprocess, PTY Python y servidor Operations Studio listos en emulador.
- El smoke test Android #51 terminó correctamente en emulador: runtime Python 3.14.8, imports del núcleo, subprocess, PTY Python y servidor Operations Studio listos. El resultado corresponde a emulador, no a una validación en hardware Samsung.

### Plataforma Android

- Existe una aplicación Android nativa Gradle/Kotlin con runtime Python 3.14 integrado mediante Chaquopy, Operations Studio empaquetado, API local loopback y token efímero.
- La inicialización Android ejecuta una prueba de entrada/salida con el TerminalManager Python y cierra la sesión de prueba.
- También existe un backend PTY JNI de recuperación para la vista local empaquetada. El smoke test #49 valida el PTY Python integrado; no debe interpretarse como prueba completa de todas las rutas JNI ni como validación en hardware Samsung.
- La app no depende de Termux para ejecutar el runtime empaquetado. Termux continúa siendo un entorno temporal de desarrollo y sincronización.

### Puertas de aceptación pendientes

- Instalar y probar el APK en el Samsung real: arranque, teclado, xterm, entrada/salida interactiva, cambio de orientación, redimensionamiento, varias sesiones, detener/cerrar, reinicio y comportamiento sin conexión.
- Verificar la experiencia web en Brave Android y corregir cualquier fallo visual o de interacción encontrado.
- Verificar el resultado final de Android APK #55, que incluye los últimos cambios de terminal y gestor de sesiones.
- Completar una auditoría integrada de seguridad, límites de memoria/procesos, ciclo de vida Android y recuperación antes de declarar aceptados los bloques 1 y 2.
- Validar en el Samsung real la decodificación de salida UTF-8, renombrado de sesiones recuperadas y gestión de varias terminales.
- Ejecutar el segundo diagnóstico general del núcleo antes de instalar o conectar tecnologías y proveedores externos.
- Mantener UMA Companion como integración opcional; no exponer herramientas reales hasta terminar la auditoría y el emparejamiento autorizado.
- No se ha hecho merge a `main`, no se ha desplegado una versión final y el diseño/logo definitivo siguen pendientes de revisión con el usuario.

### Estado de los demás bloques

Los módulos de proyectos, Git, agentes, trabajos, diagnósticos, auditoría, backups, scheduler, paquetes, entornos Linux, MCP y Project Runner ya existen en la rama en distintos niveles de implementación. Su presencia en el repositorio no equivale a aceptación final: cada bloque debe superar sus pruebas, revisión de seguridad y validación en el dispositivo/plataforma que corresponda.

## Actualización de Workspace — 01-01-2027

- La vista web ahora incorpora filtro por nombre dentro de la carpeta actual.
- Los archivos UTF-8 permitidos se abren en un editor con comparación entre original y propuesta.
- El guardado solicita un trabajo al Agent Bridge y envía el SHA-256 original para detectar cambios concurrentes.
- La escritura no se aplica directamente desde el navegador: queda pendiente de aprobación humana desde Termux. La UI indica que la solicitud no equivale a un guardado completado.
- No se han añadido operaciones web para crear o borrar archivos.
- Commit de interfaz: `8630ad49db66a5fed4bef7e2c942e2ec03ce5765`.
- Operations Studio Checks #337 está en ejecución; la validación manual en Samsung/Brave y el flujo real de aprobación siguen pendientes.
- Pendientes del bloque 3: búsqueda recursiva de contenido con límites; creación segura de archivos/carpetas; diff de líneas más preciso; recuperación/restauración de versiones; pruebas automatizadas de guardado y conflicto SHA.

## Estado de Android — APK #55

- GitHub Actions run #55 terminó correctamente con APK compilado y smoke test de runtime/PTY aprobado en emulador.
- Este resultado no sustituye la instalación y validación manual en el Samsung real.

## Actualización de búsqueda del Workspace — 01-01-2027

- Se añadió búsqueda recursiva de texto UTF-8 desde la carpeta seleccionada, con exclusión de rutas protegidas, enlaces simbólicos y archivos no legibles.
- Límites por consulta: 200 directorios, 500 archivos, 8 MiB leídos, 100 coincidencias y 200 caracteres de consulta. La respuesta informa los contadores y si el recorrido quedó limitado.
- La API expone `GET /api/workspace/search`; la interfaz presenta archivo, línea y fragmento de coincidencia, y permite abrir el resultado en el editor.
- Se añadieron pruebas para coincidencias UTF-8 anidadas, exclusión de archivos protegidos y rechazo de consultas vacías, demasiado largas o con NUL.
- Operations Studio Checks #339 aprobó compilación Vite/TypeScript y validaciones JS/Python/shell para la interfaz del editor y búsqueda.
- Agent Tests #553/#554 y Android APK #61/#62 están en cola o ejecución para la versión completa del backend. No declarar la búsqueda aceptada hasta que pasen.


## Actualización de Workspace — creación segura — 01-01-2027

Esta actualización complementa los pendientes históricos anteriores: la creación controlada de elementos ya está implementada en la rama.

- API `POST /api/workspace/create`: permite solicitar un archivo UTF-8 de hasta 256 KiB o una carpeta dentro de una raíz de proyecto registrada.
- La ruta padre debe existir y ser accesible; se rechazan nombres ocultos, rutas con separadores, nombres reservados/protegidos y elementos existentes.
- Se comprueba que el Agent Bridge activo esté vinculado a la huella de la raíz del proyecto seleccionado.
- La operación se envía como trabajo `write` con `expected_sha256` vacío (archivo nuevo) o `mkdir` (carpeta). No se escribe directamente desde el navegador.
- La interfaz Workspace expone las acciones **Solicitar archivo** y **Solicitar carpeta**. La solicitud requiere aprobación local desde Termux; después se actualiza el explorador.
- Se añadieron pruebas de API para archivo, carpeta, colisiones, nombres protegidos, same-origin y vínculo de proyecto.
- Agent Bridge Tests #557: éxito en Python 3.9, 3.11 y 3.14, commit `cf5937bd9dc477c4ba65e813e54ecd457ccc4ebd`.
- Operations Studio Checks #342: éxito, commit `0a677620cc79ee8d11b31f1d2ad778821158ee41`.
- Android APK #65: APK construido y verificado; smoke test de PTY en emulador aún estaba ejecutándose en la última consulta. Esta ejecución usa el commit `cf5937bd9dc477c4ba65e813e54ecd457ccc4ebd`, anterior al último ajuste de interfaz de creación; no equivale a validación en Samsung real.
- La documentación detallada está en `docs/WORKSPACE_CREATION_01.md`.

### Puertas que siguen abiertas

1. Esperar el resultado final del smoke test Android #65 y generar/verificar un APK que incluya el último cambio de interfaz si el flujo de CI no lo ha hecho.
2. Instalar y validar en Samsung real: arranque, creación aprobada de archivo/carpeta, rechazo de colisiones, edición/guardado aprobado, búsqueda y persistencia.
3. Completar restauración de versiones/backups desde el Workspace con selección y aprobación explícitas.
4. Ejecutar auditoría integrada de los bloques 1–3 antes de marcar Workspace como aceptado.

La existencia de módulos Git, agentes, motor de trabajos, auditoría, backups, MCP y scheduler tampoco significa que todos estén listos para uso general: cada uno conserva sus propias pruebas y puertas de aceptación.


## Expansión integral — 01-01-2027

Se incorpora `docs/UMA_ADVANCED_TERMINAL_BLOCK.md` como especificación integrada para ampliar UMA más allá de una terminal básica: recuperación segura del Workspace, centro de herramientas, Git, agentes/trabajos, seguridad, MCP, runtime Android independiente y preparación de escritorio. El documento conserva las puertas de aceptación existentes y no declara bloques terminados. Se mantiene como entrega posterior la actualización del plugin privado existente **UMA Companion** v0.1.1 (ID `plugins_6b35cbb243948191a1dac70932c60331`); no se creará otro plugin. La actualización dependerá de estabilizar y validar primero la API/MCP y el emparejamiento seguro.


## Implementación del historial verificable — 01-01-2027

Se implementó en la rama la primera parte del bloque integral:

- Nuevo módulo `uma_backup_history.py`: manifiesto versionado con huella de raíz del proyecto, ruta relativa exacta, operación, timestamp, tamaño, SHA-256 e identificador opaco del blob.
- Los blobs se almacenan con nombres opacos, permisos privados y escritura protegida; el índice se escribe de forma atómica. Los backups antiguos sin metadatos no se asocian automáticamente a rutas y no son restaurables.
- `AgentRuntime` registra metadatos al sobrescribir o eliminar archivos y expone consulta acotada del historial. La consulta verifica tamaño y SHA-256 del blob y filtra por proyecto/ruta.
- Agent Bridge: `GET /v1/workspace/history`, autenticado.
- Consola local: `GET /api/workspace/history`, comprueba que el Agent Bridge corresponda al proyecto seleccionado.
- MCP: nueva herramienta de solo lectura `uma_workspace_history`; valida rutas antes de enviar la consulta. No restaura ni recibe token humano.
- Operations Studio: panel Detalles permite consultar versiones e integridad. La restauración sigue deliberadamente deshabilitada hasta implementar y probar el trabajo de restauración aprobado.
- Android runtime incluye el módulo en su autodiagnóstico; Gradle empaqueta automáticamente los módulos Python de la raíz.

Validación observada:
- Agent Bridge Tests #572: `completed/success` en Python 3.9, 3.11 y 3.14, commit `36f779c274549eaccb2cb262bf214ed150065fe0`.
- Operations Studio Checks #344: `completed/success`, commit `ce7359d0a4f318db57c2f7b43eae14d02a0e11e7`.
- Android Debug APK #80: compilación y smoke test de emulador todavía en curso al redactar esta actualización. No equivale a prueba en Samsung físico.

La implementación no habilita todavía restauración, limpieza automática de blobs, ni historial de archivos eliminados desde una vista global. Estas son tareas pendientes explícitas.


## Restauración de versiones del Workspace — implementación en validación — 01-01-2027

Se añadió el flujo de restauración como trabajo local aprobable:

- BackupHistory.restore_data() solo devuelve bytes cuando el identificador opaco coincide exactamente con un único registro del proyecto y ruta actuales, la operación original fue overwrite o delete, y el blob supera la comprobación de tamaño y SHA-256. Los backups legacy sin asociación quedan excluidos.
- AgentRuntime admite restore como operación mutante; exige aprobación local de un solo uso, valida ruta/identificador/hash esperado y escribe mediante el reemplazo atómico ya usado por el Workspace.
- Si el archivo existe, se exige su SHA-256 actual y se crea un backup de la versión reemplazada antes de restaurar. Si fue eliminado, solo se permite recrearlo con expected_sha256 vacío y carpeta padre existente.
- Agent Bridge conserva el flujo genérico de trabajos; la consola POST /api/workspace/restore solo crea una solicitud y verifica proyecto, origen local, ruta y estado del archivo. El navegador nunca recibe el token de aprobación ni escribe directamente.
- Operations Studio muestra la acción Restaurar esta versión solo para copias íntegras; bloquea la acción si el editor tiene cambios sin guardar o hay otro trabajo pendiente. Tras completar el trabajo, vuelve a leer el archivo y refresca el historial.
- Se añadieron pruebas de restauración vinculada a proyecto/ruta, corrupción de blobs, exclusión de legacy, aprobación obligatoria, hash obsoleto, respaldo de la versión actual y recuperación de archivo eliminado.

Validación en curso para el commit candidato 64fe8a10b5a58ee0a710de6dc73ba0416013b3c6:
- Operations Studio Checks #347: éxito.
- Agent Bridge Tests #579: matriz Python 3.9/3.11/3.14 en ejecución; Python 3.11 ya pasó runtime, consola, backup e historial.
- Android Debug APK #88: compilación en ejecución. La prueba de emulador aún no ha concluido.
- No se ha validado todavía en el Samsung físico. La restauración no se considera aceptada hasta completar CI y prueba real.

Pendientes explícitos: recuperación global de archivos eliminados sin seleccionarlos desde el explorador, política de retención/limpieza segura, revisión de concurrencia y auditoría integrada, y prueba física en Samsung.


## Catálogo global de recuperación y salud del almacén — 01-01-2027

La ampliación del Workspace incorpora un catálogo paginado por proyecto para localizar copias de archivos sobrescritos o eliminados sin conocer previamente la ruta. Cada registro muestra ruta original, operación, fecha, tamaño, SHA-256, integridad y estado actual de la ruta. Los backups legacy/no asociados se muestran como no recuperables; rutas con symlinks, destinos no regulares o carpetas padre ausentes se marcan no disponibles.

El catálogo se expone como GET /v1/workspace/recovery y GET /api/workspace/recovery, con validación de proyecto y huella del Agent Bridge. MCP incluye la herramienta de solo lectura uma_workspace_recovery. Operations Studio incorpora una vista del catálogo y una acción de recuperación que crea un trabajo restore; la aprobación continúa siendo exclusivamente local.

El inventario de almacenamiento informa copias indexadas, blobs faltantes/no regulares, archivos huérfanos y entradas no regulares, sin seguir enlaces simbólicos. No borra ni modifica nada. La limpieza automática permanece desactivada hasta definir retención, preservación de últimas versiones, previsualización de candidatos, confirmación local y auditoría de cada eliminación.

Validación del commit de código 961a4d55f036b244d5bca133ed127556821cf56d:
- Agent Bridge Tests #596: éxito en Python 3.9, 3.11 y 3.14.
- Operations Studio Checks #351: éxito.
- Android Debug APK #108: APK generado y artefacto subido; smoke test PTY del emulador aún en ejecución al actualizar este documento.
- Prueba en Samsung físico pendiente. Ningún bloque se declara aceptado solo por CI.


## Gobierno de retención de backups — implementación en validación — 01-01-2027

- El bloqueo de historial entre procesos mantiene `fcntl.flock` en POSIX y `msvcrt.locking` en Windows. El ajuste de permisos usa `os.fchmod` solo cuando la plataforma lo ofrece; se valida el descriptor contra `lstat` para rechazar symlinks/cambios de archivo.
- Se añadió una vista previa determinista y de solo lectura: conserva las últimas 5 versiones por ruta y evalúa copias con más de 30 días por defecto. Los parámetros son configurables y acotados.
- Solo aparecen como candidatas las copias asociadas al proyecto/ruta, antiguas y verificadas por SHA-256. Las últimas versiones se protegen incluso si son antiguas o están dañadas; las copias legacy/no asociadas, ausentes, no regulares y corruptas quedan excluidas.
- API: `GET /v1/workspace/retention/preview` y `GET /api/workspace/retention/preview`; MCP: `uma_workspace_retention_preview`. Operations Studio presenta candidatas, bytes, versiones protegidas y exclusiones.
- No se borran, mueven ni modifican backups. No existe endpoint de borrado, no se activa limpieza automática y el navegador/MCP no puede aprobar ni ejecutar retención.
- Se añadió plan de implementación y pruebas a `docs/superpowers/plans/2027-01-01-uma-backup-retention-governance.md`. Validación confirmada: Agent Bridge Tests #612 (run `53214693872`) pasó en Python 3.9/3.11/3.14 sobre `306eb8e98f09f2181b18d27de21e714842d474ce`; Operations Studio Checks #355 (run `53214919984`) pasó sobre `2f1a60de1429a759af8ae516947c5a2f73dfdedb`. Android Debug APK #127 (run `53214920008`) está ejecutándose sobre el mismo SHA de interfaz; esperar build y smoke test de emulador. La validación física en Samsung sigue pendiente.

## Auditoría de divergencia GitHub — 01-01-2027

- `main`: `557e3a8b5fa9e8ff5f540cee16fbbb84ae401675`; rama de trabajo: `feat/uma-complete-dev-terminal-v1`.
- Comparación: 900 commits por delante y 8 por detrás; no se ha hecho merge, rebase ni cherry-pick.
- Cuatro commits de `main` revierten/eliminan `TerminalView.tsx`, `MainActivity.kt`, `uma_pty.c` y el workflow Android. Los otros cuatro aportan ajustes de NDK/CMake, declaraciones POSIX PTY, límite de sesiones y cierre de procesos.
- La rama de trabajo conserva los componentes nativos y los ajustes funcionales en versiones más completas. Por seguridad se mantiene `main` intacta y se continúa solo en la rama de trabajo.


## Indicador acumulado

La cobertura estimada de la hoja de ruta se registra en `docs/UMA_PROGRESS_SCORE.md`. El corte actual es 57.5% (antes de este bloque: 57.0%); se incrementa solo cuando un bloque entrega hitos integrados y verificados. No representa aceptación final ni sustituye la prueba física en Samsung.


## Catálogo local de herramientas — bloque 8 ampliado — 01-01-2027

- El inventario local ahora muestra versiones, categorías, nombres de ejecutables sin rutas, entorno de ejecución y arquitectura.
- Los perfiles `nova`, `python`, `web`, `native` y `full` informan requisitos obligatorios/opcionales ausentes y estado de preparación.
- Las consultas de versión usan catálogo fijo, argumentos separados, `shell=False`, timeout de 0.5 s y hasta cuatro sondeos simultáneos.
- API local `GET /api/tools`, esquema v2; Operations Studio presenta resumen, perfiles, herramientas y gestores.
- No se ejecutan operaciones de instalación/actualización/eliminación. NOVA permanece independiente.
- Agent Bridge Tests run `53226579866` pasó en Python 3.9/3.11/3.14; Operations Studio Checks run `53226602663` pasó en el commit `295533ae65d79ec9740c3c4c9135888d5eeca12c`. Android Debug APK run `53226602687` compiló y subió el artefacto; su smoke test PTY de emulador sigue en ejecución. La prueba física en Samsung permanece pendiente.


## Compatibilidad de gestores por sistema y arquitectura — implementación inicial — 01-01-2027

- Se añadió `uma_package_policy.py` para normalizar arquitecturas comunes y evaluar gestores conocidos contra el sistema anfitrión: Termux/pkg, Linux, Windows y Homebrew en Linux/macOS.
- La API local `GET /api/tools` incorpora `manager_compatibility`; Operations Studio muestra el resultado y explica por qué un gestor requiere revisión.
- La política es de solo lectura. No ejecuta búsquedas ni instala, actualiza o elimina paquetes. Marca explícitamente que la validación del repositorio no se realizó; compatibilidad del host no equivale a disponibilidad de un paquete.
- Se añadieron pruebas unitarias de alias de arquitectura, separación Android/Termux, gestores Windows/Linux, Homebrew, arquitecturas desconocidas y API de solo lectura.
- La nueva integración queda pendiente de CI Python y build web antes de aumentar el indicador de progreso. La validación en Samsung físico sigue pendiente.


## Planificador de operaciones de paquetes — implementación inicial — 01-01-2027

- Se añadió `uma_package_plan.py` para generar planes de instalación/eliminación de un solo paquete, con validación de nombre, compatibilidad del host, disponibilidad del ejecutable, fingerprint SHA-256 y checks previos.
- `POST /api/packages/plan` requiere origen local permitido y solo devuelve una vista previa. Operations Studio incorpora selección de gestor/acción/paquete y muestra comando y checks.
- El plan declara `dry_run=true`, `execution_enabled=false`, `approval_required=true`, repositorio no verificado, postflight no ejecutado y rollback automático no soportado. No hay ejecutor ni aprobación conectada en esta versión.
- Se añadieron pruebas del planificador y de la API al conjunto de pruebas existente de gestores y consola.
- El workflow de Agent Bridge y el APK deben completar CI con el último commit para considerar validada esta integración. La prueba física en Samsung sigue pendiente.

## Nota de diagnóstico del APK — 01-01-2027

El run `53229477669` no demuestra un fallo funcional del PTY: el log del job muestra que el workflow fue cancelado durante la preparación/build de Gradle, antes de ejecutar el paso `Smoke-test native PTY on Android emulator`. El siguiente run del APK debe completar ese paso para confirmar el resultado.


### Validación CI del planificador — actualización

- Agent Bridge Tests run `53236227032`: SUCCESS en Python 3.9, 3.11 y 3.14; las pruebas de planificador/API quedaron incluidas en la matriz.
- Operations Studio Checks run `53236288187`: SUCCESS; TypeScript y Vite compilan con el panel nuevo.
- Android Debug APK run `53236288099`: pendiente al último corte; no se cuenta como validado hasta que compile y ejecute el smoke test PTY.
- La rama mantiene `main` sin cambios; el merge/rebase de los ocho commits divergentes no forma parte de esta integración.


## Capa de metadatos locales de paquetes — 02-01-2027

Se integró una primera capa de consulta de índices de paquetes existentes, conectada al backend local y a Operations Studio.

- Módulo: `uma_package_metadata.py`.
- API: `GET /api/packages/metadata?manager=...&package=...&detail=0|1`.
- UI: búsqueda de metadatos desde el panel de herramientas y opción de información detallada.
- Adaptadores con comportamiento local/cache-only: Termux/pkg y apt (`apt-cache`), pacman, dnf (`--cacheonly`), apk y zypper (`--no-refresh`).
- Los gestores sin adaptador explícito responden `unsupported`; no se intenta una alternativa de red.
- Identificadores validados, argumentos fijos, `shell=False`, stdin cerrado, timeout acotado y salida limitada.
- Pruebas nuevas: `test_uma_package_metadata.py` y cobertura API en `test_uma_console.py`; el workflow ejecuta expresamente la nueva suite.
- Estado CI: matriz Agent Bridge Tests en Python 3.9/3.11/3.14 aprobada; Operations Studio Checks aprobada. APK Android actualizado aún en build/validación de emulador al redactar esta nota.
- Límites: la salida de metadatos se muestra como texto no confiable; todavía no se normaliza a un esquema común de versiones/dependencias ni se calcula un grafo. No se refrescan índices. El planificador de instalación continúa en dry-run y la ejecución de paquetes permanece deshabilitada.


## Resolución local de dependencias — 02-01-2027

Nuevo componente de análisis previo de paquetes:

- `uma_package_resolver.py`: normalización de metadatos, dependencias requeridas/opcionales, alternativas, restricciones, conflictos declarados y grafo dirigido.
- Recorrido recortado a 16 nodos, 20 consultas y profundidad 6; consultas con timeout individual de 0.8 segundos.
- Reporta ciclos, dependencias ausentes y expresiones que no puede interpretar. No elige una versión ni evalúa restricciones de versión.
- `POST /api/packages/resolve` está limitado al origen local y exige un gestor detectado.
- Operations Studio presenta nodos, relaciones, pendientes, conflictos y ciclos.
- La capa permanece estrictamente informativa: no red, no refresh, no descarga, no mutación, no ejecución.
- CI: matriz Python 3.9/3.11/3.14 aprobada (run `53239792187`); build web aprobado (run `53239398287`); APK compilado y artefacto subido. Smoke test PTY del emulador aún en ejecución (run `53239792178`). No aumentar el indicador hasta que finalice.


## Integración — auditoría de dependencias instaladas — 01-01-2027

Se completa la conexión entre grafo de dependencias, estado instalado del host y Operations Studio:

- `uma_package_audit.py` consulta el estado de cada paquete del grafo mediante adaptadores locales específicos del gestor.
- Distingue `installed`, `missing` y `unknown`; consulta además los conflictos declarados y reporta los que están instalados.
- API local `POST /api/packages/audit`, validación de gestor detectado y protección de origen loopback.
- UI añade la acción **Auditar instaladas** y una vista de resultados responsive.
- La consulta está limitada a 32 paquetes y 1 segundo por comando; no usa red ni modifica el host.
- La auditoría evalúa restricciones de versión Debian/RPM-like cuando el comparador es compatible; casos desconocidos no se presentan como satisfechos. Arquitectura y condiciones de perfil aún no se evalúan. Sigue siendo informativa, no un solucionador integral ni un instalador.
- Se agregaron pruebas unitarias y ejecución en la matriz Python de GitHub Actions.


La auditoría de dependencias instaladas quedó validada en CI: Agent Bridge run `53243908763` (Python 3.9/3.11/3.14), Operations Studio run `53243531226` y Android run `53243908743` con smoke test PTY exitoso en emulador. Indicador global actualizado a 58.7%; bloque 8 a 54%. Samsung físico pendiente.


## Evaluación de restricciones de versión — en validación

- Nuevo módulo `uma_version_constraints.py`: comparación Debian y RPM-like con evaluación explícita de operadores.
- El resolvedor contrasta la versión candidata disponible en caché y evita alternativas que resulten incompatibles.
- La auditoría compara la versión realmente instalada con la restricción de cada arista del grafo; separa incumplimientos y casos desconocidos.
- Las expresiones o gestores sin comparador confiable no se marcan como satisfechos.
- Pruebas dedicadas y matriz CI ampliada; pendiente confirmar los nuevos workflows antes de contabilizar avance.


**Indicador actualizado:** bloque 8 = 54%, bloque 10 = 38%, promedio general = 58.7%, según `docs/UMA_PROGRESS_SCORE.md`. El smoke test PTY Android del run `53243908743` pasó; aceptación física Samsung pendiente.


La matriz Agent Bridge run `53246970412` terminó SUCCESS en Python 3.9/3.11/3.14; Operations Studio run `53246680410` terminó SUCCESS. Android run `53246970356` compiló y subió el APK; el smoke test PTY del emulador sigue en ejecución. No se contabiliza aún este incremento.


## Evaluación de restricciones de versión — validada en CI

- Agent Bridge Tests `53246970412`: SUCCESS en Python 3.9/3.11/3.14.
- Operations Studio Checks `53246680410`: SUCCESS.
- Android Debug APK `53246970356`: SUCCESS; build, verificación, artefacto y smoke test PTY de emulador completados.
- Se contabiliza el hito: bloque 8 = 55%; global = 58.8%. Samsung físico continúa pendiente.


## Condiciones de arquitectura y perfil en el resolvedor — implementación en validación — 02-01-2027

Se amplió el análisis de dependencias Debian/APT/Termux para evaluar calificadores de arquitectura conocidos contra la arquitectura anfitriona. Se normalizan alias comunes, se excluyen dependencias que no corresponden al host y se descartan candidatos cuyos metadatos declaran otra arquitectura. Los perfiles de compilación se conservan como desconocidos, ya que UMA no está actuando como constructor de paquetes; tampoco se adivinan patrones de arquitectura no reconocidos. Operations Studio presenta los estados de versión, arquitectura y perfil. La ejecución permanece deshabilitada y el análisis usa únicamente caché local.

La integración incluye pruebas de arquitectura y perfiles; queda pendiente validar la matriz Python, Operations Studio y APK Android con smoke test PTY. No se modifica el indicador hasta que los workflows concluyan. La prueba física en Samsung sigue siendo una puerta independiente.


## Cierre de evaluación de arquitectura y perfiles del resolvedor — 01-01-2027

- Commit: `350e42ff1c1af1b2ce07817494e77905006e97bb`.
- Agent Bridge Tests run `53254775572`: **SUCCESS** en Python 3.9, 3.11 y 3.14.
- Android Debug APK run `53254775577`: **SUCCESS**; compilación de Operations Studio Android, APK, verificación, artefacto y smoke test PTY nativo en emulador completados.
- El cambio del commit se limitó al resolvedor; no se modificaron la API ni los componentes web. Por ello no se generó un run independiente de Operations Studio Checks para este commit. La compilación Android de Operations Studio sí pasó en el workflow actual.
- La ampliación de arquitectura y perfiles queda validada por las suites backend y Android. La aceptación física en Samsung sigue pendiente.
- No se modificó `main`, ni se hizo merge, rebase, cherry-pick o deploy.
