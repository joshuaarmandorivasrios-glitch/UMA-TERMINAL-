# UMA ULTIMATE FINAL

Requiere Python 3.9+ y git, en Linux o Termux. Sin paquetes de pip.

## Panel heredado (compatibilidad)

El flujo `admin.py` + `server.py` que aparece debajo pertenece al panel anterior. Para el Agent Bridge v4 y la consola local actual, sigue las secciones de esta rama y `docs/AGENT_BRIDGE_V4.md`; no uses los comandos MCP HTTP antiguos.

    pkg install python git            # Termux
    python admin.py add chatgpt 2
    python admin.py add claude 2
    python admin.py add nova 0
    python admin.py panel             # clave del panel
    python server.py /ruta/proyecto   # panel en http://127.0.0.1:8000/panel

## Plataforma local-first

UMA funciona con un núcleo local independiente. Operations Studio React está en `apps/web`; `web/console` se conserva como fallback. La vista de desarrollo usa Vite en `127.0.0.1:5173` y la API Python local en `127.0.0.1:4174`. Node/npm solo se requieren para instalar dependencias fijadas y compilar la interfaz; no requiere Vercel ni GitHub para ejecutarse después. La terminal PTY es local al operador, mientras Agent Bridge es un servicio separado para agentes y trabajos. El diseño y los límites están en `docs/HYBRID_ARCHITECTURE.md`.

La integración operativa de ChatGPT sigue pendiente: el complemento privado disponible es Skills-only y todavía no expone herramientas conectadas al dispositivo. Consulta `docs/CHATGPT_COMPANION.md`.

## Relay v1 (experimental)

`relay/uma_relay.py` añade una cola SQLite autenticada para emparejar dispositivos y transportar trabajos JSON entre un panel y nodos locales. El relay no ejecuta comandos. Por ahora escucha únicamente en loopback; no lo expongas a Internet. Las operaciones de escritura/ejecución siguen sujetas a aprobación local.

Consulta `docs/RELAY_V1.md`. El cliente `relay_node.py` enlaza el relay con el Agent Bridge local; el nodo requiere que `bash uma.sh agent-start RUTA` ya esté activo. El relay todavía no está conectado a Vercel ni es un servicio cloud desplegado.

## Agente ejecutor local v4 (experimental)

Esta rama incorpora `agent_runtime.py` y `agent_bridge.py`: trabajos por pasos, API HTTP local,
eventos persistidos y aprobación de operaciones que modifican archivos o ejecutan procesos.
No necesita una API de IA de pago. El puente no conecta por sí solo ChatGPT con el teléfono:
para eso hará falta un conector HTTPS compatible que todavía no está implementado.

Prueba primero en un proyecto desechable:

```bash
bash uma.sh test
bash uma.sh agent-start "$HOME/mi-proyecto" 8766
python agentctl.py list
python agentctl.py events
```

Se generan dos credenciales privadas: `agent.token` para el agente y `agent-approval.token` para tu aprobación humana. No compartas la segunda. Mantén el puente en
`127.0.0.1`; no publiques el puerto ni el token. Para detenerlo: `bash uma.sh agent-stop`.
Consulta `docs/AGENT_BRIDGE_V4.md` para rutas, operaciones y limitaciones.

### Explorador real de proyectos

La rama actual `feat/uma-complete-dev-terminal-v1` incluye registro local de proyectos, explorador y editor de texto limitado a 256 KiB. Se filtran rutas protegidas, symlinks y binarios. El navegador puede solicitar guardados como trabajos con aprobación humana local y verificación SHA-256; no crea ni borra archivos y nunca recibe el token de aprobación.

### Consola web local y terminal PTY

Desde la raíz del repositorio ejecuta `bash uma-web.sh install`, `bash uma-web.sh build` y `bash uma-web.sh dev`. Abre `http://127.0.0.1:5173` en Brave; Vite sirve Operations Studio y reenvía `/api` al backend local `127.0.0.1:4174`. Ambos servicios quedan limitados a loopback. La terminal PTY local es interactiva y pertenece al operador; no es un sandbox ni una herramienta del Agent Bridge. Para trabajos/agentes inicia el puente por separado con `bash uma.sh agent-start RUTA 8766`. Guía: `docs/LOCAL_CONSOLE_API_V1.md`.

## MCP y clientes externos

El adaptador disponible en esta rama es local por stdio:

```bash
bash uma.sh mcp
```

No existe un endpoint MCP HTTP remoto ni una conexión ChatGPT/Claude externa ya configurada. No uses los comandos HTTP del servidor heredado ni publiques el puerto del Agent Bridge. La conexión remota, si se autoriza más adelante, requerirá un relay separado y auditado.

## Seguridad
Niveles 0 consulta, 1 crear, 2 con aprobación de un solo uso. No hay nivel 3: UMA no ofrece
herramientas para credenciales ni pagos, pero un programa aprobado podría tocarlos.
NO es un sandbox: lo aprobado corre con tus permisos y puede leer ~/.uma.
Límites: tiempo, CPU y tamaño de archivo; RAM solo con UMA_MEM_MB.

## Partes
core.py (permisos, archivos, procesos, Git, NOVA), server.py (MCP y API), agent_runtime.py, agent_bridge.py, agentctl.py, admin.py, web/.
Operations Studio principal está en apps/web y usa la API Python local; web/console queda como fallback mínimo. web/uma.html es una demo heredada, no una terminal operativa.
originals/ conserva las versiones anteriores.

## Panel web heredado — versión 3.0
    ./uma.sh setup | start /ruta | stop | backup | test
Panel (/panel): terminal con pestañas y teclas táctiles, explorador, editor, tema, tareas cada N minutos.
La terminal admite `cd`; no admite shell (`|`, `>`), programas interactivos ni colores ANSI (se eliminan).
stderr aparece junto con stdout. La clave del panel ejecuta comandos SIN aprobación: trátala como contraseña
y no abras el panel a través de túneles. Las tareas solo se ejecutan mientras el servidor está encendido.
Restaurar copia: detén todos los servicios UMA y usa `bash uma.sh restore "$HOME/COPIA.tar.gz"`; el comando verifica el checksum y valida el contenido antes de sustituir el estado.

## Instalación del panel heredado en Termux
    pkg update && pkg install python git unzip
    unzip UMA-ULTIMATE-FINAL.zip && cd UMA-ULTIMATE-FINAL
    bash uma.sh setup
    bash uma.sh start ~/mi-proyecto nova=$HOME/NOVA-ALERT-1
Este panel de `server.py` escucha en `127.0.0.1:8000` y es independiente del Agent Bridge v4. La primera carpeta es el proyecto `principal`.
Los agentes solo ven `principal`; para autorizar otro: `python admin.py add claude 2 principal nova`
(genera un token nuevo). Este flujo corresponde al panel heredado, no al Agent Bridge v4.
Copias: `backup` guarda el estado de UMA, no tus proyectos.

Ver SECURITY.md, KNOWN_LIMITATIONS.md, CHANGELOG.md y TEST_REPORT.md.


## Workspace multi-proyecto (bloque 3, rama experimental)
El registro local permite administrar hasta 100 carpetas de trabajo independientes. Las rutas se registran desde Termux; la consola web solo puede seleccionar una carpeta ya registrada y explorar archivos de texto dentro de ella. Las escrituras se solicitan como trabajos con aprobación humana y hash de versión; el navegador no tiene acceso al token de aprobación.

```bash
# Registrar una carpeta
bash uma.sh projects add "Mi proyecto" "$HOME/ruta/mi-proyecto"

# Ver proyectos y el activo (*)
bash uma.sh projects list

# Cambiar el proyecto activo (usa el ID que muestra list)
bash uma.sh projects activate ID_DEL_PROYECTO

# Quitar solo del registro (no borra los archivos)
bash uma.sh projects remove ID_DEL_PROYECTO
```

El explorador bloquea `.git`, archivos `.env`, carpetas de credenciales, enlaces simbólicos, binarios y archivos superiores a 256 KiB. El registro se guarda en `~/.uma/projects.json` con permisos privados. La consola no permite añadir rutas, crear ni borrar archivos; las escrituras de archivos existentes requieren aprobación local.

**Límite importante:** el selector cambia el explorador y la carpeta inicial de las nuevas terminales, pero el Agent Bridge sigue limitado a la raíz que se autorizó al iniciarlo con `bash uma.sh agent-start RUTA`. No amplía automáticamente los permisos de ningún agente.


## Git/GitHub multi-repositorio (bloque 4, rama de trabajo)

Registra cada repositorio como proyecto desde Termux con `bash uma.sh projects add "Nombre" "$HOME/ruta/repo"`. La raíz registrada debe ser exactamente la raíz Git; no se permiten repositorios padre ni rutas protegidas.

Consultas:

```bash
bash uma.sh git status ID_PROYECTO
bash uma.sh git branches ID_PROYECTO
bash uma.sh git history ID_PROYECTO
bash uma.sh git diff ID_PROYECTO README.md
```

Operaciones locales con confirmación interactiva:

```bash
bash uma.sh git stage ID_PROYECTO archivo1 archivo2
bash uma.sh git commit ID_PROYECTO "Mensaje del commit"
bash uma.sh git switch ID_PROYECTO nombre-rama
bash uma.sh git create-branch ID_PROYECTO nueva-rama
bash uma.sh git pull ID_PROYECTO
bash uma.sh git push ID_PROYECTO
```

Cada operación solicita escribir una palabra de confirmación exacta. Pull solo permite fast-forward y exige árbol limpio; push exige árbol limpio y no estar detrás del remoto. La consola web solo consulta estado, ramas, historial y diffs; no modifica repositorios ni transmite credenciales.

### Supervisor local de servicios

```bash
bash uma.sh agent-start "$PWD" 8766
bash uma.sh console-start
bash uma.sh status
bash uma.sh console-stop
bash uma.sh agent-stop
```

El supervisor comprueba que cada PID pertenezca al script esperado y limpia referencias obsoletas. La consola escucha únicamente en loopback.


## Centro de agentes y diagnóstico (bloque 5)

UMA ofrece perfiles independientes para su Runtime, NOVA, Claude CLI y Codex CLI. Consulta el catálogo:

```bash
bash uma.sh agents list
bash uma.sh agents set nova /ruta/al/ejecutable
bash uma.sh agents set claude claude
bash uma.sh agents set codex codex
bash uma.sh agents remove nova
```

Configurar un ejecutable solo registra su ruta local y confirma que existe; no inicia sesión, no guarda credenciales y no significa que el agente pueda conversar todavía. La consola web no ejecuta estos adaptadores.

La sección **Diagnóstico** registra errores JavaScript globales y rechazos de promesas, asigna un ID `UMA-AAAAMMDD-XXXXXX`, conserva hasta 200 reportes en `~/.uma/diagnostics.json` y ofrece un botón para copiar mensaje, ruta, traza y huella. Los reportes permanecen en el dispositivo. Revísalos antes de compartirlos: la redacción automática de secretos es preventiva, no una garantía absoluta.

## Motor de trabajos — Bloque 6

El motor local limita la cola a 100 trabajos activos y ejecuta hasta 2 trabajadores en paralelo por defecto. Conserva registros acotados, limita la salida de procesos y permite cancelar tareas. Los trabajos fallidos/cancelados pueden reanudarse desde el paso pendiente mediante `bash uma.sh agentctl resume ID`; esta acción exige confirmación local y token humano. Cualquier escritura, borrado o ejecución vuelve a requerir aprobación exacta. La consola incluye una vista de trabajos y solo permite cancelar desde el mismo dispositivo.

El registro de proyectos se recarga en cada consulta de workspace para reflejar cambios hechos por el CLI sin reiniciar el proceso. Para actualizar el Agent Bridge conservando su raíz y puerto originales: `bash uma.sh agent-restart`; el comando consulta el Agent Bridge y se niega a reiniciarlo si detecta trabajos activos. El diagnóstico local captura errores de API/red, JavaScript, recursos, React y respuestas backend 5xx, con IDs `UMA-AAAAMMDD-XXXXXX` y redacción ampliada. Los reportes no se envían automáticamente a Internet. El panel incluye una prueba controlada para verificar el capturador sin provocar un fallo real.


## Seguridad, MCP y automatizaciones locales — bloques 7–10 (en estabilización y validación)

La auditoría del Agent Runtime usa una cadena local SHA-256 en `~/.uma/agent-audit.jsonl`. Verifícala con:

```bash
bash uma.sh agentctl audit
```

El kill switch local bloquea nuevos trabajos y solicita terminar los activos:

```bash
bash uma.sh agentctl safety status
bash uma.sh agentctl safety stop
bash uma.sh agentctl safety start
```

Liberar el kill switch exige el token humano y que la auditoría sea verificable. Si la auditoría está dañada, la liberación se rechaza.

El adaptador MCP local por stdio se inicia con:

```bash
bash uma.sh mcp
```

Expone estado, capacidades reales del host, cola, trabajos, lectura segura del workspace y envío de propuestas. Nunca expone el token humano ni la terminal interactiva. No conecta por sí solo ChatGPT remoto con Termux. No uses túneles ni proxies públicos; un relay HTTPS futuro requerirá implementación separada, revisión y autorización.

El scheduler local admite intervalos de 60 segundos a 30 días, con máximo de 50 automatizaciones. Cada automatización se crea desactivada y su administración requiere aprobación humana:

```bash
bash uma.sh agentctl schedule list
bash uma.sh agentctl schedule add spec.json
bash uma.sh agentctl schedule enable ID
bash uma.sh agentctl schedule disable ID
bash uma.sh agentctl schedule remove ID
```

El archivo JSON de creación debe contener `title`, `interval_seconds` y `steps`. Los pasos sensibles siguen pasando por las aprobaciones normales del motor. El scheduler prioriza no duplicar acciones tras un reinicio: puede omitir un intervalo si el proceso cae justo después de reclamarlo y antes de enviarlo.

## Arquitectura de plataforma — bloque 10 (base inicial)

`uma_platform.py` informa las capacidades reales del host. Termux/Linux usa el backend POSIX PTY existente. Windows se identifica como adaptador planificado; ConPTY aún no está implementado ni validado. No se declara compatibilidad nativa hasta disponer de pruebas en Windows real.

Consulta:
- `docs/IMPLEMENTATION_BLOCKS_7_10.md`
- `docs/MCP_LOCAL.md`
- `docs/SCHEDULER_LOCAL.md`

La interfaz actual sigue siendo funcional y provisional. El diseño definitivo se realizará después de recibir la demostración visual del usuario.

## Gestores de paquetes nativos (terminal de desarrollo)

UMA detecta los gestores que ya existen en el sistema y los invoca sin `shell=True`. No reemplaza los repositorios del sistema: utiliza los del host.

```bash
bash uma.sh packages detect
bash uma.sh packages search nodejs
bash uma.sh packages search python
bash uma.sh packages install nodejs --yes
bash uma.sh packages remove paquete --yes
bash uma.sh packages update --yes
bash uma.sh packages upgrade --yes
bash uma.sh packages list
```

En Termux se utiliza `pkg`. En Linux se detectan apt, dnf/yum, pacman, zypper o apk; en macOS, Homebrew; y en Windows, winget, Chocolatey o Scoop. Solo se utilizará un gestor instalado. Algunos sistemas solicitarán permisos administrativos, confirmación de licencias o interacción adicional.

**Límite:** la terminal PTY actual sigue siendo POSIX; detectar winget en Windows no significa que el backend interactivo Windows/ConPTY ya esté implementado. En Android, un paquete Linux compilado para glibc no se vuelve compatible con Bionic por instalarlo desde UMA. Para ampliar compatibilidad Linux en Android se evaluará un entorno proot opcional, no activado automáticamente. Consulta `docs/PACKAGE_MANAGERS.md`.

## Entornos Linux opcionales en Android

En Termux, UMA puede gestionar un entorno Linux rootless mediante PRoot-Distro. No se instala automáticamente y ocupa almacenamiento adicional:

```bash
bash uma.sh packages install proot-distro --yes
bash uma.sh linux search debian
bash uma.sh linux install debian --yes
bash uma.sh linux list
bash uma.sh linux login debian
bash uma.sh linux run debian -- python3 --version
```

Dentro del entorno se usa el gestor de paquetes de esa distribución (por ejemplo `apt` en Debian). PRoot no es una máquina virtual ni concede root real de Android; no ofrece kernel independiente, systemd universal ni compatibilidad garantizada con todos los programas. Revisa `docs/LINUX_ENVIRONMENTS.md` antes de instalarlo.


## Ejecutor de proyectos multi-lenguaje

UMA detecta tareas de proyectos registrados y permite ejecutarlas desde un solo comando:

```bash
bash uma.sh inspect ID
bash uma.sh tasks ID
bash uma.sh run ID node:dev
bash uma.sh run ID python:run
bash uma.sh run ID --timeout 900 cargo:test
bash uma.sh exec --timeout 900 ID -- python -m unittest discover -v
```

Soporta detección de Node.js (npm/pnpm/Yarn/Bun), Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make. La detección no ejecuta scripts ni instala dependencias. Las tareas se ejecutan solo cuando el operador las elige, mediante argv y sin shell=True. Consulta `docs/PROJECT_RUNNER.md`.

## Diagnóstico y perfiles de desarrollo

UMA puede revisar las herramientas disponibles y preparar planes por tipo de proyecto:

```bash
bash uma.sh devtools list
bash uma.sh devtools doctor
bash uma.sh devtools check nova
bash uma.sh devtools plan nova
```

El perfil `nova` comprueba Python, pip y Git, y muestra herramientas opcionales de compilación. También hay perfiles `python`, `web`, `native` y `full`. El diagnóstico no instala nada; los planes solo muestran paquetes sugeridos para que los revises. Consulta `docs/DEVTOOLS_PROFILES.md`.


## Diagnóstico local

Ejecuta `bash uma.sh doctor` para revisar Python, archivos del núcleo, permisos de tokens, Agent Bridge, API de consola, cola local, build web y vista previa. El comando es local, no muestra credenciales y no envía información a Internet. Los servicios apagados se informan como avisos o errores según el componente.

La preview Android en `android/` ya empaqueta Python 3.14/Chaquopy, AgentRuntime, Agent Bridge, scheduler, proyectos, sesiones PTY Python, diagnósticos y Operations Studio; conserva PTY JNI/C + xterm.js offline como recuperación. La API queda en loopback y exige token efímero; WebView aplica CSP y bloquea recursos externos. CI ya compiló y subió una APK preview; el smoke test del emulador seguía en ejecución y falta validar el Samsung físico. SAF, toolchains Android y servicio foreground siguen pendientes. Alcance: `android/README.md` y `docs/ANDROID_RUNTIME_PLAN.md`.

## Vista previa local en Android/Termux (sin Vercel)

La vista previa puede ejecutarse directamente en el teléfono. No requiere Vercel ni publicar puertos en la red.

```bash
# En Termux, dentro de la carpeta del repositorio:
bash uma-web.sh install
bash uma-web.sh build
bash uma.sh agent-start "$HOME/tu-proyecto" 8766
bash uma-web.sh dev
```

Abre `http://127.0.0.1:5173` en Brave. El servidor Vite reenvía las rutas `/api` a la consola local en `127.0.0.1:4174`. Mantén Termux abierto mientras pruebas. Para detener la API local, ejecuta en otra sesión `bash uma-web.sh stop-api`; para detener Vite, usa Ctrl+C en la sesión donde corre.

Si aún no tienes un proyecto de prueba, registra una carpeta desechable con `bash uma.sh projects add "Prueba UMA" "$HOME/uma-sandbox"` después de crearla. No uses una carpeta con datos importantes para las primeras pruebas.

Esta vista previa local no implica que la aplicación Android nativa esté empaquetada. El empaquetado Android y la conexión operativa del complemento siguen siendo entregables separados y requieren sus propias pruebas.
