# Limitaciones y alcance verificado

## Conectividad y agentes
- Agent Bridge solo escucha en `127.0.0.1`; no debe exponerse por LAN, Internet, túneles o proxies públicos. ChatGPT no puede conectarse directamente a esta instalación local: el puente exige Bearer local y no implementa OAuth para un conector remoto.
- El servidor MCP usa stdio y un protocolo JSON-RPC implementado en el proyecto. Está cubierto por pruebas propias, pero aún no se ha validado con el SDK oficial ni con un cliente MCP real.
- MCP no ofrece todavía recursos, prompts, cancelación de solicitudes ni sesiones persistentes.
- No existe todavía identidad criptográfica independiente por agente ni política granular de scopes/cuotas por identidad. Cada Agent Bridge tiene un token de agente asociado a su proyecto autorizado; el runtime aplica límites compartidos por instancia (100 trabajos activos, hasta 4 workers configurables; el valor predeterminado es 2).
- No hay delegación real entre agentes ni adaptadores externos conectados. Los perfiles de agentes son configuración/descubrimiento, no sesiones ejecutables.

## Seguridad
- Las operaciones de escritura, creación de directorios y borrado se realizan mediante descriptores relativos a la raíz del proyecto, con rechazo de enlaces simbólicos y reemplazo atómico; los sistemas sin soporte dir_fd/O_NOFOLLOW fallan de forma cerrada. La lectura/listado y la selección de cwd para procesos siguen bajo auditoría de rutas.
- UMA no es un sandbox del sistema operativo. Los comandos aprobados del runtime y las sesiones interactivas PTY heredan los permisos del usuario; iniciar una terminal en una carpeta de proyecto solo establece su directorio inicial y no restringe el acceso a otros recursos del dispositivo.
- Las escrituras, creación de directorios y eliminaciones del runtime usan descriptores relativos al directorio raíz, rechazan symlinks y requieren soporte POSIX de operaciones dir_fd. La lectura, el listado y la selección de cwd para procesos conservan comprobaciones por ruta y aún requieren auditoría TOCTOU adicional; esto no sustituye aislamiento del sistema operativo.
- La auditoría encadenada por hash detecta modificaciones del registro; no impide que alguien con control del dispositivo reescriba tanto el registro como otros archivos locales.
- Los respaldos se verifican con SHA-256 y la restauración rechaza rutas traversal, enlaces y archivos especiales. No están cifrados y el checksum no acredita autenticidad si un atacante puede reemplazar tanto el archivo como su checksum. El backup exige detener servidor, Agent Bridge y consola; la restauración segura se hace con `bash uma.sh restore`, no extrayendo el TAR manualmente.

## Terminal, paquetes y plataformas
- UMA incorpora un adaptador CLI para detectar y utilizar gestores nativos presentes (pkg, apt, dnf/yum, pacman, zypper, apk, brew, winget, Chocolatey y Scoop). La disponibilidad depende del host y sus repositorios; no es un gestor universal ni instala gestores alternativos automáticamente. Las operaciones de modificación requieren la opción explícita --yes.
- En Android/Termux, pkg instala paquetes preparados para Android/Bionic; los binarios Linux/glibc no son automáticamente compatibles. El adaptador PRoot-Distro está integrado de forma opcional, pero requiere instalación voluntaria y validación en el dispositivo.
- La detección de gestores Windows no implica que exista una terminal PTY Windows: ConPTY sigue pendiente.

## Terminal y plataformas
- En Termux puede instalarse opcionalmente PRoot-Distro mediante `pkg` para disponer de un userland Debian/Ubuntu/Alpine, entre otros. UMA incluye un lanzador acotado para listar, buscar, instalar, iniciar sesión y ejecutar comandos. PRoot no es una VM, no proporciona kernel propio ni root real del dispositivo, y no garantiza compatibilidad con todos los servicios o binarios.
- La terminal POSIX PTY está implementada y fue probada manualmente en Termux/Android con Brave para comandos habituales.
- La consola ahora usa xterm.js para interpretar ANSI, cursores, selección y entrada interactiva, con una barra táctil para teclas comunes. Aun así, no se garantiza compatibilidad total con todas las aplicaciones TUI: el transporte actual consulta la salida periódicamente y algunos programas complejos pueden requerir ajustes.
- Windows ConPTY está identificado como adaptador planeado; no existe backend Windows funcional ni prueba en Windows.
- La preview Android ya integra Python 3.14/Chaquopy, AgentRuntime, Agent Bridge, scheduler, ProjectRegistry, TerminalManager Python, diagnósticos, agentes y Operations Studio empaquetado; mantiene PTY JNI/C y xterm.js offline como recuperación. API y Bridge escuchan solo en loopback, con token efímero para /api, CSP y bloqueo de recursos externos. Siguen pendientes SAF, instalador de toolchains Android, servicio foreground, gestión UI de backup/auditoría/scheduler y validación física en Samsung. La APK no es aún la versión final.
- El diseño visual definitivo permanece pendiente de la referencia visual que aportará el usuario.

## Automatizaciones
- El scheduler actual admite intervalos fijos de 60 segundos a 30 días, no expresiones cron ni horarios de calendario con zona horaria/DST. El registro de automatizaciones usa apertura y reemplazo descriptor-relativos, sin seguir symlinks.
- Las automatizaciones están desactivadas al crearse y solo se ejecutan mientras el Agent Bridge está activo.
- La recuperación es conservadora y evita reejecutar un despacho reclamado; si el proceso cae entre reclamar el intervalo y enviar el trabajo, puede saltarse esa ejecución.
- No hay webhooks remotos ni notificaciones externas.

## Git y workspace
- La vista Git de la consola es de solo lectura. Las operaciones stage/commit/pull/push están disponibles por CLI; no hay UI para ramas, stash ni resolución de conflictos.
- El explorador web puede solicitar escritura de archivos de texto pequeños como trabajos aprobables, con comprobación SHA-256 y verificación de que Agent Bridge esté ligado a la misma raíz. Las escrituras y eliminaciones del runtime requieren aprobación; la web no recibe el token humano.
- NOVA-ALERT-1 no se incorpora ni modifica como parte de UMA. Su registro y ejecución requieren una decisión explícita posterior.
- No se ha validado todavía el conjunto completo de funciones en una sesión prolongada de Android/Termux ni en equipos Windows.


## Toolchain de desarrollo
- Los perfiles de desarrollo diagnostican herramientas del host y generan planes de instalación revisables. No instalan ni actualizan herramientas automáticamente. El gestor de paquetes sí permite acciones CLI explícitas; solo añade flags no interactivos cuando el operador confirma con `--yes`.
- Los perfiles y nombres de paquetes son una base práctica, no garantía de disponibilidad en cada repositorio, arquitectura o versión de distribución.


## Interfaz de operador
- Los flujos de renombrar, cerrar y borrar sesiones PTY, así como cancelar trabajos, usan diálogos propios adaptables a pantallas táctiles en lugar de confirmaciones nativas del navegador.
- La terminal PTY web permite 6 sesiones activas por defecto, configurable hasta un máximo de 8, y conserva hasta 20 registros históricos. La salida se consulta periódicamente; no se garantiza todavía el comportamiento perfecto de todas las aplicaciones TUI.


## Vista previa local y empaquetado
- La consola web se puede desarrollar y revisar en Termux/Brave sin Vercel mediante `bash uma-web.sh install`, `build` y `dev`. El servidor de desarrollo escucha solo en loopback; las rutas `/api` se reenvían a la API local en el puerto 4174.
- CI ya compila y publica una APK debug de preview con el runtime Python y Operations Studio integrados. El run 53040527840 completó build y upload; su smoke test de emulador seguía en ejecución al actualizar esta nota. Falta validación en Samsung, SAF, servicio foreground, toolchain manager Android y completar la gestión de backups/auditoría/scheduler desde la UI. La APK preview no representa la versión final.
- El complemento privado de ChatGPT versión 0.1.1 contiene instrucciones/skills, no herramientas operativas conectadas. La conexión autorizada requiere implementar y probar su servicio de integración; no debe anunciarse como terminada hasta completar pruebas de extremo a extremo.
- GitHub Actions ha presentado ejecuciones `startup_failure` sin jobs creados. Eso apunta a un fallo previo al inicio de los jobs; no demuestra que los tests fallen ni permite afirmar que hayan pasado. La ejecución local de la batería completa es necesaria mientras se investiga la infraestructura.


## Telemetría local del host

La API local `/api/telemetry` y Operations Studio muestran una instantánea de bajo riesgo con plataforma, arquitectura, versión de Python, núcleos lógicos, carga promedio cuando el host la ofrece, memoria disponible cuando puede leerse desde el sistema y espacio libre/total del volumen HOME. La captura no recopila lista de procesos, nombres de usuario, rutas de proyectos ni contenido de archivos y funciona aunque Agent Bridge esté apagado.

Límites: no representa porcentaje instantáneo de uso de CPU, temperatura, batería, GPU ni sensores específicos del fabricante. En Android, los valores dependen de lo que el proceso de la aplicación pueda leer; los campos no disponibles se muestran como tales. La telemetría no sustituye los permisos ni el diagnóstico del sistema operativo.


## Restauración de versiones del Workspace (candidato 2027-01-01)

La rama ya incluye historial verificable y restauración como trabajo que requiere aprobación local. La consola solo solicita el trabajo; el runtime valida proyecto, ruta, blob, integridad y SHA-256 del archivo actual, y respalda el contenido actual antes de reemplazarlo. Los archivos eliminados pueden recrearse desde una versión indexada cuando la carpeta padre sigue existiendo.

Pendiente de aceptación: instalar y probar el APK candidato en el Samsung físico. El catálogo global de recuperación y la vista previa de retención ya existen en la rama, pero no equivalen a snapshots completos del proyecto ni habilitan borrado de backups.


## Catálogo de recuperación y salud del almacén — 2027-01-01

La API global de recuperación muestra copias de rutas eliminadas y solo restaura cuando la asociación proyecto/ruta y SHA-256 son válidos y el destino es seguro. El inventario identifica blobs faltantes/no regulares, archivos huérfanos y entradas inseguras. La vista previa de retención conserva las últimas versiones por ruta y excluye blobs no verificables; es estrictamente de solo lectura. No hay borrado manual desde la UI ni limpieza automática: la operación de eliminación aprobada sigue pendiente.

La matriz Agent Bridge #582 pasó en Python 3.9/3.11/3.14 y Operations Studio Checks #351 pasó. Android Debug APK #108 generó y subió el artefacto, pero el smoke test PTY de emulador estaba en curso; Samsung físico aún pendiente.


## Bloque de gobierno de retención — candidato 2027-01-01

- El bloqueo de historial usa `fcntl.flock` o `msvcrt.locking` y evita llamar `os.fchmod` cuando la plataforma no ofrece esa función. El archivo se valida mediante `lstat` y `fstat`.
- La vista previa de retención tiene valores predeterminados de 5 versiones protegidas por ruta y antigüedad mínima de 30 días. Solo ofrece candidatos íntegros, asociados y antiguos.
- Las copias legacy, sin asociación, ausentes, no regulares o con SHA incorrecto no se ofrecen para limpieza.
- La API y MCP son de solo lectura. No existe código de eliminación conectado a esta vista.
- Agent Bridge Tests #612 (`53214693872`) pasó en Python 3.9/3.11/3.14 y Operations Studio Checks #355 (`53214919984`) pasó. Android Debug APK #127 (`53214920008`) sigue en ejecución para build/smoke test; prueba física en Samsung pendiente.


- El bloqueo Windows usa `msvcrt.locking`; la matriz actual de GitHub Actions ejecuta Python 3.9/3.11/3.14 en Ubuntu, no en Windows. El fallback Windows aún necesita validación en runner Windows. En Windows, el archivo de bloqueo hereda la ACL del directorio de estado; `os.fchmod(0600)` solo se aplica en plataformas que lo soportan.


## Inventario local de herramientas

- `GET /api/tools` devuelve esquema v2 con versiones sanitizadas, categorías, estado de detección, perfiles de desarrollo y dependencias faltantes. No expone rutas absolutas ni variables de entorno.
- Los sondeos usan ejecutables de un catálogo fijo, argumentos de versión, `shell=False`, timeout de 0.5 segundos y hasta cuatro consultas simultáneas. Si la versión no se puede leer, la presencia del ejecutable se conserva como instalada con estado separado.
- El inventario es local al proceso UMA y no certifica que una herramienta esté empaquetada dentro de la APK independiente ni que funcione en todas las arquitecturas. La disponibilidad del gestor no garantiza que todos sus paquetes existan en los repositorios configurados.
- El panel de perfiles solo informa preparación; no instala automáticamente dependencias ni modifica NOVA-ALERT-1.
