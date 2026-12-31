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


## Estado verificado al 31-12-2026

- La consola web local y la terminal PTY están implementadas; la build web y la matriz completa CI están aprobadas.
- Agent Bridge Tests run 52997013179: success en Python 3.9, 3.11 y 3.14.
- Web Console Build run 52979284877: success.
- El runtime local no depende de Vercel ni de GitHub; GitHub es repositorio y CI opcional.
- La validación manual del dispositivo Android/Termux/Brave continúa pendiente.
- El complemento privado UMA Companion sigue siendo Skills-only; faltan herramientas reales y conexión autorizada.
- No hay proyecto Android nativo, archivos Gradle ni APK en la rama. El empaquetado queda pendiente.
- No se ha hecho merge a main ni despliegue.

### Actualización de capacidades — Project Runner y auditoría

- Se añadió uma_run.py y los comandos bash uma.sh inspect ID, tasks ID, run ID TAREA y exec ID -- PROGRAMA ARG....
- El Project Runner detecta tareas comunes de Node.js (npm/pnpm/Yarn/Bun), Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make.
- La detección no ejecuta código ni instala paquetes; ejecutar una tarea requiere elegirla explícitamente. Los procesos usan argv y shell=False, con timeout para run.
- La restauración de respaldos usa una instantánea verificada, staging privado, descriptores relativos y cambio atómico con rollback.
- La auditoría serializa escrituras entre instancias mediante bloqueo de archivo privado; los backups del runtime se guardan mediante descriptor.
- La suite completa pasó en Python 3.9, 3.11 y 3.14 (run 52997013179).

### Puertas aún abiertas

- Suite local completa y validación manual en el Samsung Android/Brave.
- Segundo diagnóstico general después de la prueba física del dispositivo.
- Proyecto Android nativo, runtime integrado y APK; el plan de independencia de Termux está documentado en docs/ANDROID_RUNTIME_PLAN.md.
- Actualización del plugin privado existente UMA Companion (v0.1.0, ID plugins_6b35cbb243948191a1dac70932c60331) para exponer herramientas reales, después de estabilizar y validar el núcleo.
- Diseño definitivo y logo, después de que el usuario revise la experiencia funcional.
