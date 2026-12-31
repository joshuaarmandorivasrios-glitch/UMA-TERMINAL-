# Informe de pruebas y compatibilidad
Solo Linux (contenedor) y Chromium a 390x800.
Base 3.0 antes de cambiar: 10/10.
```
.........
----------------------------------------------------------------------
Ran 9 tests in 0.576s

OK
...
----------------------------------------------------------------------
Ran 3 tests in 5.176s

OK
OK terminal
OK editor
OK control
OK sin errores JS (Chromium, 390x800)
setup ok
Ya configurado; no cambio las claves
Encendido
Encendido
Detenido
Apagado
restore ok
MCP repetido: 5/5
```
Los botones nuevos del panel (proyecto, renombrar, copiar, borrar) no se probaron en navegador.
Sin probar: Termux, Android, Windows, ChatGPT, Claude Code, pull, push, NOVA real.


## Agente local v4 — CI Linux (2026-12-29)

Commit validado: `f11dee7bfb16ea5393b74dca563a5b885f9dd726`.

GitHub Actions ejecutó correctamente:
- 9 pruebas del núcleo existente.
- 3 pruebas MCP existentes.
- 9 pruebas del nuevo motor de agente.
- 1 prueba de integración HTTP y separación de credenciales.
- Compilación de módulos Python y sintaxis de `uma.sh`.

Resultado: **22 pruebas aprobadas** en Linux/Python 3.11.18. Esta validación no sustituye las pruebas en Android/Termux ni acredita todavía una conexión directa con ChatGPT.


## Agente local v4 — ampliación de seguridad (2026-12-29)

Commit validado: `b0ee12c58712663c4380fa8b3583a25d77d6889e`.
GitHub Actions en Linux/Python 3.11.18: **23 pruebas aprobadas** (9 núcleo, 3 MCP, 10 motor de agente y 1 integración HTTP). También pasaron compilación Python y sintaxis Bash.

La matriz adicional de compatibilidad Python 3.9/3.11/3.14 está en curso; no se considera validada hasta que terminen sus ejecuciones.


## Plataforma híbrida — validación inicial (2026-12-29)

### Consola web
- Aplicación Vite + React + TypeScript en `apps/web`.
- GitHub Actions: type-check y build correctos.
- Vercel Hobby: despliegue `READY` para la rama `feat/uma-hybrid-platform-foundation`.
- Build de producción: 1,577 módulos transformados; artefactos estáticos generados correctamente.
- La interfaz es una vista previa con datos demostrativos. No se ha conectado a un nodo UMA ni ejecuta comandos.

### Núcleo / matriz Python
GitHub Actions completó correctamente los jobs en:
- Python 3.9 / Ubuntu 22.04.
- Python 3.11 / Ubuntu latest.
- Python 3.14 / Ubuntu latest.

En las tres versiones pasaron compilación, pruebas del núcleo, MCP existente, motor de agente, integración HTTP y sintaxis Bash. La matriz acredita compatibilidad en esos runners Linux; no acredita todavía compatibilidad Android/Termux, Windows, PTY ni aislamiento sandbox.

### Pendientes explícitos
- Relay HTTPS con emparejamiento/revocación de nodos y estado persistente.
- Integración de telemetría real en la consola.
- Terminal PTY real, streaming y cancelación segura.
- Auditoría de aislamiento de procesos y rutas antes de ejecutar comandos sensibles.
- Aplicación Android y empaquetado desktop.
- Adaptador opcional de ChatGPT y pruebas de extremo a extremo.


## Relay v1 y nodo local — implementación añadida (2026-12-29)

- Se añadió `relay/uma_relay.py`: cola SQLite, credencial de emparejamiento, token único por dispositivo, credencial de control separada, consulta de trabajos, resultados, eventos y revocación.
- Se añadió `relay_node.py`: el dispositivo consulta el relay y entrega trabajos al Agent Bridge local. El cliente exige HTTPS para relay remoto y solo permite HTTP en loopback.
- Se añadió resumen de resultados con minimización de datos: el relay no recibe contenido de archivos ni stdout/stderr completos.
- Las operaciones de escritura, borrado y ejecución continúan requiriendo aprobación local mediante `agentctl.py`.
- Se añadieron pruebas para autenticación, aislamiento, reintento de entrega, revocación, privacidad del resumen y validación HTTPS.

**Estado de validación:** GitHub Actions terminó correctamente en el commit `c89b8fa0fa0710409a77f173e9adbf907d3f51c5`. El workflow `UMA Agent Bridge Tests` (run 43) pasó en Python 3.9, 3.11 y 3.14; en las tres versiones pasaron compilación, núcleo, MCP, motor de agente, puente HTTP, relay, nodo y sintaxis Bash. El workflow `UMA Web Console Build` (run 32) también terminó correctamente con type-check y build. Esta validación es Linux/CI; aún falta ejecutar el bloque en Termux/Android.

**Límites:** relay v1 es local y experimental; no está publicado en Internet, no está conectado a Vercel, no tiene cuentas multiusuario ni TLS propio, y no es todavía una solución de producción. No se reutilizó la base Supabase de RIWIRDS ni se creó infraestructura que pueda generar cargos.


### Ejecuciones CI del bloque Relay v1
- Commit: `c89b8fa0fa0710409a77f173e9adbf907d3f51c5`.
- Python matrix run 43: 3.9, 3.11 y 3.14 — todos `success`.
- Web build run 32 — `success`.
- No se desplegó el relay en la nube; la consola web sigue siendo una vista de demostración.


## Consola Web Workspace 0.2 — implementación de interfaz (2026-12-29)

- Nueva identidad visual azul petróleo/turquesa/índigo, tipografías diferenciadas y animaciones suaves con soporte de reducción de movimiento.
- Layout más amplio con navegación agrupada y responsive.
- Nuevo Espacio de código con árbol de archivos de referencia, pestañas, visor de código de solo lectura y panel terminal informativo.
- Búsqueda local de proyectos, panel de capacidades del agente, actividad documental y resumen de estado.
- Los fragmentos y eventos se identifican como demostrativos; no se simula una conexión real con el teléfono.
- No se expone token de control en el navegador. La integración real del relay queda bloqueada hasta disponer de una API BFF autenticada y persistencia cloud.

**Pendiente de validación:** GitHub Actions type-check/build, y revisión visual manual en Android/Chrome. Esta entrega no añade ejecución de comandos web ni edición de archivos del dispositivo.

- Corrección posterior: se repararon los delimitadores de template literals JSX detectados por el primer build. GitHub no devolvió una nueva ejecución de Actions para el HEAD corregido; el build queda PENDIENTE de repetición desde un push normal o validación local. No considerar el build aprobado.


## Consola local conectada v1 — implementación (2026-12-29)

- Se añadió \`uma_console.py\`, servidor local que sirve el build de Vite y consulta el Agent Bridge en loopback.
- La web consume \`/api/status\`, \`/api/jobs\` y \`/api/events\` en el mismo origen.
- La interfaz actualiza estado del nodo, trabajos pendientes y actividad del Agent Bridge.
- La API devuelve proyecciones minimizadas: omite rutas, pasos, contenido de archivos, resultados, stdout/stderr y texto libre de eventos.
- La consola no entrega tokens al navegador y rechaza POST/PUT/DELETE. No implementa aprobación ni ejecución desde web.
- Se restringe bind a loopback, Host/Origin, destino del puente, listado de directorios y rutas estáticas; se agregan cabeceras de seguridad.
- Se añadió \`test_uma_console.py\` con pruebas de URL loopback, minimización de datos, métodos de solo lectura, Host/Origin y servicio estático.
- Se integró la prueba al workflow Python 3.9/3.11/3.14 y a \`bash uma.sh test\`. Se añadió \`bash uma.sh console\`.

**Estado:** implementación publicada en la rama \`feat/uma-hybrid-platform-foundation\`. La validación GitHub Actions y la prueba real Android/Termux quedan pendientes de resultado; no considerar esta integración aprobada hasta que ambas se revisen.

**Límites explícitos:** la consola consulta estado/trabajos/eventos reales del Agent Bridge local cuando está encendido. El explorador de código todavía muestra fragmentos de referencia, no archivos reales. No hay PTY web, edición de archivos, relay público, HTTPS remoto ni conexión ChatGPT. El Agent Bridge sigue sin ser un sandbox.


## Real Workspace v1 — implementación publicada en rama de trabajo (2026-12-29)

- Rama: `feat/uma-real-workspace-v1` (separada de la rama híbrida anterior; `main` no se modifica).
- Agent Runtime: listado de metadatos y lectura de texto UTF-8 dentro de la raíz autorizada.
- Seguridad: rutas protegidas, escapes fuera de raíz, enlaces simbólicos directos, binarios y archivos superiores a 256 KiB rechazados; listados limitados a 300 entradas.
- Agent Bridge: nuevas rutas GET autenticadas para listado y lectura; sin nuevas rutas de escritura o aprobación.
- Consola local: API same-origin de solo lectura y proyección validada de respuestas.
- Web: explorador conectado al proyecto autorizado cuando el Agent Bridge está activo; modo demostración claramente separado cuando está desconectado.
- CI: workflows de agente y build web habilitados para esta rama.

**Validación pendiente:** GitHub Actions y prueba Android/Termux de esta rama. No considerar el bloque aprobado hasta revisar ambos resultados. No hay escritura web, terminal PTY, ejecución desde navegador ni relay público.


### CI — Real Workspace v1

Commit de código validado: `e1ad53ac32974adf182267c705a961d5517a7308`.
- UMA Web Console Build, run 61 (`52655605984`): **success**; TypeScript y Vite build correctos.
- UMA Agent Bridge Tests, run 73 (`52655606066`): **success** en Python 3.9, 3.11 y 3.14; compilación, pruebas del núcleo, MCP, runtime, bridge, consola, relay, relay node y sintaxis Bash completadas.
- Validación Android/Termux aún pendiente.
- Vercel no se desplegó: el estado separado de Vercel reportó límite de builds del plan; no afecta el resultado de GitHub Actions.


## Bloque 1 — Terminal inmersiva (implementación inicial)

- Añadido gestor PTY POSIX local con máximo de 3 sesiones activas, buffer de salida limitado, entrada acotada, redimensionamiento de PTY y parada de grupos de procesos.
- API de terminal añadida exclusivamente a la consola loopback; exige origen local coincidente para operaciones POST.
- No se añade endpoint de terminal al Agent Bridge: los agentes no pueden usar la shell interactiva del operador.
- Nueva vista de terminal de pantalla completa; oculta navegación y dashboard mientras está abierta.
- Pruebas nuevas: ejecución real de un comando en PTY, límites de entrada, rechazo de ID inválido y parada de sesión.
- Cobertura CI actualizada para Python 3.9, 3.11 y 3.14.
- Compatibilidad declarada: Termux/Android y Linux POSIX. Windows requiere backend ConPTY en el bloque 10.
- Pendiente de validación manual del usuario en Termux/Brave; no declarar el bloque aceptado hasta completar esa prueba.


## Bloque 2 — Gestor de sesiones PTY (implementación)
- Se amplió el gestor local para mantener hasta tres shells PTY independientes.
- La consola permite crear, seleccionar, renombrar, detener y cerrar terminales mediante pestañas.
- La salida y el cursor se mantienen separados por sesión en la interfaz; cada sesión conserva su propio historial de comandos en memoria mientras la vista permanece abierta.
- Se guardan únicamente metadatos mínimos de sesión en `~/.uma/terminal/sessions.json`, con permisos privados y reemplazo atómico. No se persisten comandos, salida, tokens ni variables de entorno.
- Las sesiones que estaban activas cuando se reinicia la consola se marcan `interrupted`. El PTY no es persistente entre reinicios y debe crearse una sesión nueva.
- Se añadieron pruebas de límite de concurrencia, aislamiento, renombrado, cierre, permisos del archivo de metadatos, recuperación de estado y API same-origin.
- GitHub Actions, run 95: **success** en Python 3.9, 3.11 y 3.14; pasaron las pruebas de núcleo, MCP, runtime, bridge, consola, PTY, relay y relay node.
- GitHub Actions, UMA Web Console Build run 83: **success**; type-check y build Vite completados.
- La primera ejecución detectó una carrera de apagado/escritura de metadatos en la prueba Python 3.9. Se corrigió el cierre esperando al hilo lector y usando archivos temporales únicos; la matriz posterior pasó en las tres versiones.
- Se corrigió además el arranque de sesiones bajo React StrictMode para evitar crear sesiones duplicadas durante el ciclo de efectos de desarrollo.
- Validación manual confirmada por el usuario en Android/Termux/Brave: sesiones, cambio entre pestañas, comandos, renombrado, parada y cierre funcionaron correctamente. La CI Linux no sustituye pruebas futuras de compatibilidad.


## Bloque 3 — Workspace multi-proyecto (implementación)
- Nuevo registro local `uma_projects.py` con comandos `list`, `add`, `activate` y `remove`, respaldado por `~/.uma/projects.json`.
- Registro limitado a 100 carpetas, con rutas canónicas, nombres únicos, raíces no superpuestas y permisos privados (directorio 0700 / archivo 0600).
- El navegador solo ve ID, nombre y ubicación relativa/abreviada; el alta y la baja son operaciones del CLI local.
- API local `GET /api/projects`, `POST /api/projects/active`, `GET /api/workspace/list` y `GET /api/workspace/read` con selección de proyecto.
- El explorador ya no depende de Agent Bridge para mostrar archivos; lee directamente la raíz del proyecto registrado y conserva solo lectura.
- Las nuevas sesiones PTY pueden recibir un `project_id` registrado para iniciar su shell en la carpeta elegida.
- Se añadieron pruebas para persistencia/permisos, rutas protegidas, solapamiento, traversal, symlinks, listado/lectura, cambio de proyecto y contexto PTY.
- El Agent Bridge sigue limitado a su raíz de arranque; el selector de proyecto no modifica las autorizaciones del agente.
- CI y prueba manual en Termux/Brave pendientes de ejecución.


## Bloque 3 — Workspace multi-proyecto: CI completada
Commit validado: `9433b7642ec85879e7c6d820f154b221d13c21cd`.
- UMA Web Console Build, run 113: **success** (TypeScript y Vite).
- UMA Agent Bridge Tests, run 125: **success** en Python 3.9, 3.11 y 3.14.
- En cada versión pasaron compilación Python, núcleo, MCP, Agent Runtime, Agent Bridge, registro de proyectos (6 pruebas), consola local (14), terminal PTY (7), relay, relay node y sintaxis Bash.
- Comparación GitHub: rama `feat/uma-real-workspace-v1` 177 commits por delante y 0 por detrás de `main`; no se modificó `main`.
- Prueba manual Android/Termux pendiente para este bloque. Los resultados CI corresponden a Linux y no demuestran todavía el funcionamiento en el teléfono.


## Bloque 4 — Git/GitHub y reparación del supervisor (implementación publicada)

- Se añadió `uma_git.py` con estado, ramas, historial, diff acotado y operaciones de operador confirmadas desde CLI.
- Se añadieron endpoints locales de solo lectura para Git y una vista web Git/GitHub.
- Se amplió CI con `test_uma_git.py` y pruebas de la API Git.
- `uma.sh` valida la identidad del proceso antes de considerar un servicio encendido; limpia PID obsoletos y permite iniciar/detener la consola con `console-start` / `console-stop`.
- Estado: cambios publicados en la rama `feat/uma-real-workspace-v1`. La validación GitHub Actions y las pruebas de dispositivo Termux/Brave quedan pendientes de resultado. No se declara el bloque aprobado todavía.


### Bloque 4 — CI de Git/GitHub y supervisor

Commit validado: `d8265f26e0b21a40bf130cef3a535f0b59728135`.
- UMA Agent Bridge Tests, run 141 (ID `52682806434`): **success** en Python 3.9, 3.11 y 3.14. Pasaron compilación, núcleo, MCP, Agent Runtime, Agent Bridge, proyectos, Git (6 pruebas), consola (16 pruebas), PTY, relay, relay node y sintaxis Bash.
- UMA Web Console Build, run 129 (ID `52682806467`): **success**; TypeScript y Vite build.
- Se corrigió también la prueba PTY del proyecto para enviar Enter real (`\\r` como carácter de retorno, no una barra invertida literal).
- Validación manual Android/Termux/Brave: pendiente. CI Linux no certifica el arranque real en el teléfono.


## Bloque 5 — agentes y diagnóstico (implementación publicada)

- Se añadieron los perfiles UMA Runtime, NOVA, Claude CLI y Codex CLI con registro local de ejecutables, sin almacenar credenciales.
- Se añadieron API y vista de catálogo; los adaptadores detectados no se presentan falsamente como sesiones conectadas.
- Se añadió el identificador de errores `UMA-AAAAMMDD-XXXXXX`, captura de errores globales del navegador, almacenamiento local privado, límite de 200 reportes y botón de copiar.
- Se añadieron pruebas de módulos y API, y se extendió la matriz CI.
- Estado de aceptación: pendiente de GitHub Actions y prueba manual en Android/Termux/Brave.


### Bloque 5 — CI aprobada

- Agent Bridge Tests run 141+1 (`52685128287`): éxito en Python 3.9, 3.11 y 3.14.
- Web Console Build run 141+1 (`52685128257`): éxito.
- Validación cubre módulos de agentes/diagnósticos, APIs same-origin, seguridad de origen, consola, PTY, relay y compilación TypeScript/Vite.
- Último commit de código validado: `1c19f43c1de8507b6e97fbd9640a7686ff37cc2b`.
- Prueba manual en Android/Termux/Brave: pendiente.

## Bloque 6 — Motor de trabajos y diagnóstico ampliado (implementación publicada en rama)

- Cola acotada a 100 trabajos activos; 2 trabajadores por defecto; historial de hasta 500 trabajos.
- Logs por trabajo limitados a 200 eventos; log global limitado a 5 MB; salida de procesos limitada en streaming a 2 MB combinados y respuesta a 64 KiB por canal.
- Cancelación cooperativa de trabajos y procesos; reanudación desde el paso pendiente con invalidación de aprobaciones previas.
- API de cola, cancelación same-origin en consola y reanudación protegida por token humano desde CLI. Se añadió `agent-restart` para recargar el puente conservando raíz/puerto y rechazar el reinicio si quedan trabajos activos.
- Vista Trabajos con métricas, progreso, eventos recientes y cancelación local.
- Se añadió recarga del registro de proyectos desde el disco para reflejar cambios hechos por el CLI mientras la consola permanece encendida.
- Diagnóstico captura fallos HTTP/API/red, recursos, `console.error` con Error, errores React y fallos backend 5xx con ID. El panel incluye una autoprueba controlada del evento JavaScript para comprobar la captura sin provocar un fallo real.
- Pruebas nuevas cubren reanudación, cancelación, límite de salida, endpoints de cola y control humano, diagnóstico backend y refresco de proyectos.

**Estado:** GitHub Actions aprobó el commit `072460d10503fea4f402ed6971a58aba680b936d`: Python 3.9/3.11/3.14 (run 231, ID `52689534333`) y build web (run 219, ID `52689534290`) exitosos. Pendiente sincronización y validación manual en Android/Termux/Brave.


## Gestión de sesiones PTY — borrado permanente añadido (2026-12-30)

- Se añadió `TerminalManager.delete(session_id)`: detiene la sesión si sigue activa y elimina su metadato persistido, sin tocar archivos del proyecto.
- Se añadió `POST /api/terminal/delete`, protegido por la misma validación de origen local que el resto de las operaciones PTY.
- La interfaz ofrece una acción explícita de borrado separada de cerrar; requiere confirmación y elimina la sesión de la lista visible.
- Se añadieron pruebas unitarias del borrado persistente y de la ruta HTTP local.
- Commits de implementación: `c8246eacac05bccdf95f03c5442f45aaf4f31350`, `e07394beb4e203d349051ce91713b95d4b5050a4`, `e0a9ff9d7e33216263b098402b89e6578d706a4d`, `a86360560685f22ab53ff0f1253cdc1612db97c7`, `76052d4770dc1dce77aad507f218e59ef2b6252d`.
- **Validación pendiente:** no se obtuvo una ejecución CI satisfactoria para el último commit. El estado Vercel reportó `failure` con destino de build-rate-limit; el workflow de build web previo terminó en `startup_failure`. No se considera aprobado hasta una nueva ejecución válida y pruebas en Termux/Brave.


## Bloque de robustez PTY y experiencia móvil — 2026-12-30

- Se sustituyeron los cuadros nativos del navegador por diálogos propios y táctiles para renombrar, cerrar y borrar sesiones de terminal.
- La cancelación de trabajos ahora también usa un diálogo propio con confirmación explícita.
- Cerrar una sesión conserva su historial; borrarla elimina el registro local y aclara que no modifica archivos del proyecto.
- Se endureció el inicio PTY: si falla la resolución de shell, el ajuste del terminal o el arranque del proceso, se cierran los descriptores y se termina el proceso parcial cuando corresponda.
- La entrada PTY rechaza tipos que no sean texto antes de codificarlos.
- Se añadieron pruebas de regresión para liberación de descriptores ante fallo de inicio, rechazo de entrada no textual, límite del buffer de salida y cursor antiguo truncado; también se añadió una prueba HTTP para la validación de tipo de entrada.
- Commits de este bloque: `21bd1ad731340a1ae6988e216fb1d7adf95f3bd8`, `c7fdfdb6ddcaeadc745471678d1600c8ade3ab37`, `882e9a146fcc89e01790ff377ea0ad18144bd766`, `12c2398a8d030e9f07a7a0eee825cb3ea7502a20`, `a03c451f5df480e363ae0d71effde92d1d81529d`, `7a092da432f98eb80f476afaa45e8c2fdc6e5527`, `dd48c4f49c29326468589b5b24dec8760eae033c`, `8443c80c02062fbdc18ad8f5b47a17321a3059d3`.
- **Validación pendiente:** UMA Web Console Build run 296 y UMA Agent Bridge Tests run 339 terminaron en `startup_failure`, sin jobs ejecutados. El estado Vercel continúa limitado por cuota de builds. Las pruebas añadidas no se han ejecutado en Termux ni en un runner válido; no se declara aprobación.


### Ampliación de pruebas PTY y consola
- `test_uma_terminal.py` contiene 12 pruebas, incluidas las nuevas comprobaciones de liberación de descriptores ante fallo de inicio, entrada no textual y límite de buffer/cursor truncado.
- `test_uma_console.py` contiene 25 pruebas, incluida la comprobación de que la API responde 400 ante una entrada de terminal con tipo incorrecto, en lugar de provocar un error interno.
- Commits adicionales: `6b4f397256e7b8742df4a4230ec820a3d0515bfa`, `543a0cd78715e78623fc1ae5653808d3d5a4710d`, `d7c18088d64269bdedcf9ac1714cae9628fc5117`.
- Las pruebas están añadidas al repositorio, pero no se han ejecutado en este entorno ni en un runner de GitHub válido. No marcar como aprobadas.


### Explorador de proyectos: lecturas acotadas y rutas estrictas — 2026-12-30
- La lectura de archivos consulta el tamaño con `fstat` antes de leer y limita la lectura efectiva a 256 KiB + 1 byte; evita cargar primero archivos grandes completos en memoria.
- En POSIX, la apertura recorre directorios con descriptores y `O_NOFOLLOW`, y exige que el destino sea un archivo regular.
- Se corrigieron las comprobaciones de byte NUL y separadores de ruta para que rechacen los valores reales, no secuencias de texto escapadas.
- Se añadieron tres regresiones: rechazo de archivos grandes antes de leer contenido, rechazo de destinos no regulares y rechazo de bytes NUL/rutas con barra invertida.
- Pruebas de proyecto en el archivo: 9. No se han ejecutado todavía; GitHub Actions run 346 terminó en `startup_failure` y no creó jobs. Vercel sigue limitado por cuota de builds. No declarar validación aprobada.
- Commits: `9adde5f108007cc11b154d3b7a9f662433715165`, `9967f7bf0dffd2d7ce4c6acd8bc5d5c76caf515a`, `c4f4fb0186f72f00e82171e913b3fd6c6ec0474c`, `18ec6db20716f83d9ac5af397caf8f3ae1bb38f3`.


### Catálogo de agentes: persistencia privada y recuperación — 2026-12-30
- El registro local ahora carga sólo JSON regular acotado a 64 KiB y evita seguir enlaces simbólicos cuando la plataforma ofrece `O_NOFOLLOW`.
- Los datos cargados se validan por perfil y tipo; estructuras corruptas o campos inesperados se descartan sin romper el catálogo.
- Las actualizaciones se escriben en un temporal exclusivo, con permisos privados, `fsync` y reemplazo atómico.
- Los ejecutables configurados rechazan entradas vacías, demasiado largas o con byte NUL.
- Se añadieron pruebas de recuperación ante JSON malformado y permisos/limpieza del archivo temporal. El archivo de pruebas de agentes contiene 6 pruebas.
- Validación pendiente: GitHub Actions run 346 no inició ningún job (`startup_failure`); las pruebas no se han ejecutado localmente en Termux. No declarar aprobadas.
- Commits: `01da7e614d07723d84de464e827296d13766fa23`, `02e3451ad5524b12d29294324f404127350f43ad`, `2467bf0f58988499612ffa340ae6a8c03a41a3c6`, `378d9374b095af345b92cb647860d8089f3dc9ff`.


### Agent Runtime: límites efectivos de lectura, búsqueda y respaldos — 2026-12-30
- Lecturas de workspace y pasos `read` usan apertura de archivos regulares con descriptores, rechazo de symlinks en POSIX y lectura limitada en bytes, no sólo una comprobación previa de tamaño.
- La búsqueda queda limitada a 5.000 entradas examinadas, 100 resultados y 16 MiB de contenido total; cada archivo tiene un máximo individual de 256.000 bytes.
- Sobrescrituras y borrados sólo respaldan archivos regulares de hasta 16 MiB. Los respaldos se crean con nombre exclusivo, permisos 0600 y escritura sincronizada; no se carga un archivo arbitrariamente grande en memoria.
- Se añadieron dos pruebas de regresión: lectura grande sin `Path.read_bytes` y rechazo de sobrescritura/borrado de archivos existentes mayores al límite.
- `test_agent_runtime.py` contiene 33 pruebas, incluida una comprobación de escritura UTF-8 multibyte cuyo contenido supera 1 MiB en bytes. No se han ejecutado todavía; GitHub Actions run 355 terminó en `startup_failure` sin iniciar jobs y Vercel continúa con límite de builds. No marcar como aprobadas.
- Commits: `4fca1ae8b4b7ee69c5db7a78e965ed2daea84304`, `2946c4d46dc50ff8dae6bcf87ee955c2f2f8f0d5`, `4d9c9bc6a954b1da5538c1f12150ee135a52b8da`, `a837f0f2849418fc36ff1f7c7dbe5100be725680`, `9fdd06a16bc81144793fb103f33b71b7323284e6`.


### Directorios grandes: memoria acotada en listados — 2026-12-30
- El explorador de proyectos conserva sólo los 300 elementos que puede mostrar, seleccionados con memoria acotada.
- Los listados del Agent Runtime limitan la salida a 300 elementos del workspace y 500 elementos de la operación `list`, sin construir listas completas de directorios antes de recortarlas.
- Se añadieron pruebas con más de 300/500 entradas para comprobar los límites de salida.
- `test_uma_projects.py`: 10 pruebas. `test_agent_runtime.py`: 34 pruebas. Pendiente de ejecución en Termux/runner válido.
- Commits: `75425cefd8a9d1ac2593e334d3ece6b42839dbb4`, `6a3fe9f09a3e40f846a7563e50fc10334eae7d5c`, `59b1eb2e24d6421baa2362d3f5ca0b86b3c13235`, `c3e87573ce7ecd61e55e7672f49f4b887ca160ec`.


## Endurecimiento del estado local de proyectos y terminal — 2026-12-30

- El registro de proyectos y el historial de terminal ahora se abren sin seguir enlaces simbólicos cuando la plataforma lo permite, verifican que el destino sea un archivo regular y limitan la lectura a 1 MiB.
- Las estructuras JSON dañadas o con forma inválida fallan de forma cerrada y se conservan intactas; UMA ya no las interpreta como registros vacíos que podrían sobrescribirse al siguiente cambio.
- Se rechazan directorios de estado que sean enlaces simbólicos. Los archivos existentes reciben permisos privados al abrirse de forma segura. Las escrituras usan archivos temporales exclusivos, reemplazo atómico y sincronización del directorio cuando el sistema lo permite.
- Se añadieron pruebas de regresión para archivos/directorios enlazados, historiales/índices sobredimensionados, JSON corrupto y estructuras válidas sintácticamente pero inválidas semánticamente.
- Conteo actual de pruebas: `test_uma_projects.py` 16; `test_uma_terminal.py` 18; `test_agent_runtime.py` 34; `test_uma_console.py` 26; `test_uma_agents.py` 6. Son conteos de pruebas definidas, no resultados de ejecución.
- **Validación pendiente:** estas pruebas nuevas aún no se han ejecutado. El último run conocido de GitHub Actions terminó en `startup_failure` sin jobs; el estado Vercel sigue reportando límite de builds. No declarar aprobado hasta obtener ejecución real y validar Android/Termux.


## Endurecimiento del planificador local — 2026-12-30

- La carga del registro de automatizaciones usa descriptor de archivo, rechaza enlaces simbólicos y destinos no regulares, limita la lectura efectiva a 16 MiB y restringe permisos a 0600.
- JSON corrupto, estructuras inválidas y archivos sobredimensionados provocan error cerrado; el registro original se conserva sin reemplazo silencioso.
- La carpeta de estado rechaza enlaces simbólicos. La persistencia usa temporal exclusivo aleatorio, fsync del archivo, reemplazo atómico y fsync del directorio cuando está disponible.
- Se añadieron cinco pruebas de regresión para corrupción, tamaño, enlaces de archivo/carpeta y permisos.
- Conteo de pruebas definidas en test_uma_scheduler.py: 19. No implica ejecución aprobada.
- Validación sigue pendiente: GitHub Actions ha fallado al iniciar (sin jobs); Vercel mantiene límite de builds.


## UMA — bloque de ampliación y preview Android (31-12-2026)

- Se añadió inventario local de herramientas/gestores y endpoint GET /api/tools, con pruebas de privacidad y solo lectura.
- Terminal POSIX PTY: seis sesiones simultáneas por defecto, máximo configurable de ocho; escrituras no bloqueantes manejan interrupciones, EAGAIN y escrituras parciales con timeout acotado.
- Operations Studio consume el límite de sesiones del backend y habilita/deshabilita el control de nueva terminal en función de ese valor.
- Agent Bridge Tests run 53029893432: success en Python 3.9, 3.11 y 3.14, incluyendo prueba de entrada PTY de 12 KB, límites de sesiones, inventario y suite existente.
- Se añadió una app Android nativa Kotlin/Gradle independiente de Termux, con shell /system/bin/sh en sandbox privado. La preview no tiene PTY ni TUI/ANSI completo, no integra todavía Python Agent Runtime/Agent Bridge ni Operations Studio completo.
- El workflow Android tuvo un primer fallo de compilación Kotlin; se corrigieron tres errores detectados. La siguiente ejecución debe confirmar el APK antes de distribuirlo.
- La validación manual en el Samsung Android y la integración completa del runtime nativo siguen pendientes. Esta preview no se considera la APK final ni cierre del bloque Android.


## UMA Android — backend PTY nativo (31-12-2026)

- Se añadió backend POSIX PTY nativo mediante JNI/C/NDK: abre /dev/ptmx, crea sesión y proceso de shell /system/bin/sh, transmite bytes de forma no bloqueante, aplica tamaño de ventana y detiene el grupo de procesos.
- Kotlin utiliza el backend nativo; la aplicación sigue siendo una preview de una sola sesión visible con TextView, sin renderer xterm.js ni soporte completo para TUI/ANSI.
- Android Debug APK run 53030872684: success; compilación, verificación de APK y subida de artifact aprobadas para el commit d522210b675d3944ae1f89202f08da5bf7267327.
- Se añadió NDK 27.0.12077973 y CMake 3.22.1 al workflow; la ejecución del HEAD que contiene esos ajustes debe terminar antes de dar por validada esa revisión.
- Prueba de PTY en dispositivo físico Samsung todavía pendiente.


## UMA Android — terminal xterm sobre PTY nativa (31-12-2026)

- Android app con Kotlin, JNI/C/NDK y PTY POSIX mediante /dev/ptmx, fork/setsid/execve, lectura/escritura no bloqueante, ioctl resize y cierre del grupo de procesos.
- xterm.js y addon-fit se copian desde las dependencias npm fijadas y se empaquetan como assets offline dentro de la APK; la terminal usa un puente JavaScript acotado para input/output/resize y CSP sin red.
- El inicio de la Activity verifica que xterm.js esté disponible antes de iniciar la shell; una prueba local fija ejecuta echo UMA_ANDROID_PTY_IO_OK y registra el resultado para el smoke test.
- Se añadió ejecución en emulador Android API 35 para comprobar XTERM_READY, PTY_STARTED y PTY_IO_OK antes de subir el APK.
- Sigue pendiente validar en el Samsung físico, completar multi-sesión/ciclo de vida, integrar el Agent Runtime y Toolchain Manager y empaquetar Operations Studio.


## UMA ULTIMATE — cierre de auditoría y validación acumulada (31-12-2026)

- Se corrigió la exposición accidental de rutas absolutas de ejecutables en el inventario de herramientas: la API solo devuelve el nombre del ejecutable. La prueba exige que no se devuelvan rutas.
- El gestor de paquetes ahora añade las opciones de confirmación propias de cada gestor solo cuando el operador usa `--yes`. Se corrigió además el caso de `update`, `upgrade` y `list`, que no requieren nombre de paquete.
- Project Runner crea un grupo de procesos POSIX y detiene el grupo completo al vencer el timeout o recibir interrupción; el cierre envía SIGTERM y después SIGKILL a los descendientes que sigan activos. En Windows solo se puede garantizar el cierre del proceso directo hasta implementar un adaptador de árbol de procesos propio.
- El scheduler ahora abre su carpeta y registro mediante descriptores relativos, rechaza enlaces simbólicos también en componentes padre y guarda con temporal exclusivo, fsync y reemplazo relativo al descriptor.
- Agent Bridge Tests run 53034226166: success en Python 3.9, 3.11 y 3.14, incluyendo las mejoras de inventario, gestor de paquetes y Project Runner anteriores al último ajuste de espera de procesos. La revisión más reciente (run 53034622857) vuelve a validar el ajuste final.
- Operations Studio Checks run 53033276500: success en TypeScript y Vite.
- Android: el build y la PTY/xterm ya compilaron en una ejecución anterior; el smoke test no arrancó porque el emulador no apareció en ADB en Ubuntu 26.04. El siguiente runner se fijó a Ubuntu 24.04 y API 34. Su ejecución 53034159958 se detuvo antes de producir APK por HTTP 429 de Maven Central. Se añadió un espejo de Maven Central y el run 53034685104 debe confirmar compilación, artefacto y smoke test.
- La APK Android actual sigue siendo una vista previa de terminal de una sola sesión, no el runtime UMA completo. Falta integrar Agent Runtime, proyectos, toolchains, SAF, servicios/lifecycle y Operations Studio; falta la prueba física en Samsung.
- Ninguna de estas pruebas de CI sustituye la instalación y validación manual en el dispositivo del usuario.

 
## Integración Android — intérprete Python embebido (en validación)

Se añadió Chaquopy 17.2.0 y Python 3.14 a la APK, incluyendo los módulos Python del repositorio excluyendo pruebas. El bootstrap Android verifica importación de módulos del núcleo y una ejecución de prueba de subprocess. Esta incorporación todavía no acredita que el Agent Bridge, el scheduler, las toolchains ni la consola completa funcionen en Android; cada subsistema necesita adaptadores y pruebas específicas. La prueba del emulador debe registrar PYTHON_CORE_IMPORTS_OK y PYTHON_SUBPROCESS_OK además de XTERM_READY, PTY_STARTED y PTY_IO_OK.

La prueba Android integrada ahora verifica la PTY Python real del núcleo y el arranque/renderizado de Operations Studio; no depende únicamente del shell JNI aislado.


## Integración Android de núcleo y Operations Studio — 31-12-2026

La APK ahora empaqueta Python 3.14 mediante Chaquopy y el build de Operations Studio. El runtime inicia AgentRuntime, Agent Bridge, scheduler, ProjectRegistry, TerminalManager Python, diagnósticos y perfiles de agentes en loopback. Se añadió prueba funcional PTY de entrada/salida en el arranque, token efímero de 256 bits para las rutas API, diálogo nativo de aprobación de un solo uso y política WebView/CSP que bloquea recursos externos. El reinicio de servicios se serializa para evitar iniciar una segunda instancia antes del cierre de la anterior.

Run 53040527840: build de Operations Studio, APK debug, verificación y upload del artefacto aprobados; el smoke test falló porque el script no esperó el arranque del runtime y no capturó logs después de cinco segundos. Esto no prueba por sí solo un fallo de la app. Run 53041994829 repite la prueba con polling de hasta 90 segundos y logcat completo. No se considera validado el runtime Android hasta superar el smoke test y probarlo en el Samsung físico. Pendientes: SAF, servicio foreground, Toolchain Manager Android y exponer gestión de scheduler/auditoría/backup en la UI.
