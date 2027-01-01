# UMA — Bloque integral de expansión y consolidación

Fecha de planificación: 2027-01-01  
Rama de trabajo: `feat/uma-complete-dev-terminal-v1`  
Objetivo de producto: construir un entorno local de terminal y desarrollo para Android que supere a Termux en capacidades integradas, experiencia de operación y gestión de proyectos, sin afirmar compatibilidad universal con Linux ni reemplazo del ecosistema de paquetes de Termux hasta validarlo.

Este documento amplía el roadmap de diez bloques. No declara ningún bloque terminado ni sustituye las puertas de aceptación existentes.

## Reglas no negociables

1. UMA debe conservar un núcleo local independiente. La aplicación debe poder iniciar, gestionar proyectos, ejecutar su terminal y realizar operaciones locales sin ChatGPT, sin red y sin Termux instalado en el dispositivo final.
2. ChatGPT es un acompañante opcional. Nunca recibe el token humano de aprobación ni obtiene permisos por el mero hecho de conectarse.
3. Toda operación que escriba, borre, instale paquetes, cambie Git o ejecute procesos fuera de una consulta de solo lectura requiere una propuesta visible y aprobación local exacta.
4. El navegador y los clientes MCP no escriben directamente en el filesystem. Envían trabajos acotados al runtime; el runtime vuelve a validar rutas, hashes, proyecto activo y aprobación.
5. No exponer el Agent Bridge loopback a Internet, LAN, túneles ni proxies públicos. El futuro transporte remoto necesita diseño independiente, autenticación de dispositivo, revocación, límites, auditoría y revisión de amenazas.
6. Mantener NOVA-ALERT-1 y UMA como repositorios y productos separados.
7. No fusionar a main, publicar release, desplegar ni eliminar datos sin autorización expresa.
8. La presencia de un módulo, endpoint o APK no significa que la capacidad esté aceptada. La aceptación requiere CI y validación del entorno objetivo.

## Estado base observado

La rama contiene módulos para PTY/sesiones, proyectos y Workspace, Git, agentes, motor de trabajos, auditoría, backups, scheduler, inventario de herramientas, paquetes, entornos Linux, Project Runner, MCP y runtime Android integrado con Python. La app Android usa un runtime Python empaquetado y servicios loopback; Termux es actualmente entorno temporal de desarrollo, no dependencia declarada del runtime empaquetado.

Las últimas validaciones consultadas:
- Agent Bridge Tests #557: éxito en Python 3.9, 3.11 y 3.14, SHA `cf5937bd9dc477c4ba65e813e54ecd457ccc4ebd`.
- Operations Studio Checks #342: éxito, SHA `0a677620cc79ee8d11b31f1d2ad778821158ee41`.
- Android APK #65: éxito de build y smoke test en emulador, SHA `cf5937bd9dc477c4ba65e813e54ecd457ccc4ebd`.
- Estos runs no incluyen necesariamente el último commit de documentación y no reemplazan la prueba en el Samsung físico.

## Trabajo integrado

### A. Workspace con recuperación real

- Introducir un índice de versiones por archivo con metadatos verificables: ID de respaldo, huella del proyecto, ruta relativa original, operación, fecha, tamaño, SHA-256 del contenido y nombre opaco del blob.
- Mantener blobs y manifiesto dentro del estado privado, con directorios 0700, archivos 0600, escritura atómica, fsync y operaciones descriptor-relative con O_NOFOLLOW.
- No inferir la ruta original a partir del basename del backup. Los backups antiguos sin metadatos quedan como legacy no restaurable.
- Añadir listado paginado y acotado de versiones, validación de integridad y solicitud de restauración como trabajo nuevo.
- La restauración debe exigir aprobación local y validar de nuevo proyecto, ruta, hash esperado y ausencia de symlinks. Nunca restaurar directamente desde la UI.
- Ampliar creación de carpetas anidadas sin permitir rutas absolutas, traversal, nombres protegidos, enlaces simbólicos ni colisiones.
- Añadir operaciones de mover/renombrar solo después de definir semántica de backup, colisiones y atomicidad.

### B. Terminal y sesiones de nivel profesional

- Conservar PTY real y separar claramente sesiones de operador de trabajos no interactivos.
- Incorporar perfiles de shell, variables de entorno permitidas por perfil, directorio inicial por proyecto y comandos recientes con exclusión explícita de secretos.
- Mejorar teclado móvil: teclas Ctrl/Alt/Esc/Tab, flechas, selección/copia, pegado seguro, redimensionamiento y recuperación de foco.
- Añadir control de recursos y límites: sesiones concurrentes, procesos hijos, tiempo, salida capturada y cierre al detener el runtime.
- Mostrar estados reales: activa, detenida, interrumpida, finalizada o error; nunca simular procesos recuperados tras reinicio.

### C. Proyectos y Git/GitHub

- Unificar proyecto activo, terminal, editor, búsquedas, Git y agentes bajo un identificador estable de proyecto.
- Git web inicialmente de solo lectura; operaciones mutables por trabajos aprobables con diff/resumen antes de confirmar.
- Revalidar árbol limpio, upstream, branch, conflictos y destino antes de pull/push/merge.
- No mostrar credenciales ni URLs de remotos que puedan contener secretos.
- Añadir operaciones de diagnóstico Git y recuperación sin descartar cambios locales.

### D. Centro de herramientas y entornos

- Inventario con detección de binarios, versión, plataforma, ruta, origen y compatibilidad observada.
- Separar detección, instalación, actualización y disponibilidad real. Un binario detectado no implica autenticación ni funcionalidad probada.
- Perfiles de Python, Node.js, Git y utilidades base; comprobar arquitectura, espacio disponible y permisos antes de instalar.
- Instalación y actualización como trabajos aprobados, con registro de origen, versión, hash cuando esté disponible y rollback documentado.
- Entornos Linux/PRoot como capacidad opcional y aislada; no prometer systemd, kernel propio ni compatibilidad completa con distribuciones.
- No instalar herramientas automáticamente ni ejecutar scripts de terceros sin aprobación.

### E. Agentes, trabajos y automatización

- Contrato común de adaptadores con capacidades declaradas, estado de autenticación separado, límites de ejecución y permisos por proyecto.
- Cola de trabajos con cancelación cooperativa, límites de concurrencia, eventos, reanudación segura y expiración de aprobaciones.
- Scheduler apagado por defecto; cada automatización requiere habilitación explícita, alcance, horario, límites, registro y botón de parada.
- Kill switch global y por proyecto; ante fallo de auditoría, detener acciones mutables de forma segura.
- No permitir que agentes cambien su propio alcance, aprueben sus propios trabajos ni accedan a secretos por defecto.

### F. Seguridad, auditoría y backups

- Auditoría integrada de límites de ruta, symlinks, permisos, race conditions, límites de memoria/salida, procesos huérfanos y recuperación tras cierre.
- Hash-chain verificable con política fail-closed para acciones sensibles.
- Redacción de secretos en logs, diagnósticos, eventos y resultados; revisar explícitamente qué datos pueden salir del dispositivo.
- Backups con retención acotada, manifiesto íntegro, detección de huérfanos y limpieza que no siga symlinks.
- Diagnóstico exportable con vista previa y redacción; el usuario decide qué compartir.

### G. MCP y futuro ChatGPT Companion

- Mantener el adaptador MCP local separado del transporte remoto.
- Expandir herramientas MCP solo cuando exista endpoint estable, validación de esquema, pruebas de autorización y proyección de datos mínima.
- Las herramientas de lectura podrán consultar estado, proyectos, archivos permitidos, Git, cola, trabajos y diagnósticos.
- Las herramientas mutables solo podrán crear propuestas de trabajo. La aprobación humana continúa en el dispositivo y no se delega al plugin.
- Diseñar emparejamiento por dispositivo, credenciales revocables, expiración, rate limits, replay protection, auditoría y permisos granulares antes de cualquier relay.
- No activar un endpoint público ni introducir túneles como atajo.
- Actualizar el plugin privado existente **UMA Companion**, ID `plugins_6b35cbb243948191a1dac70932c60331`, actualmente v0.1.1. Conservar identidad y habilidades existentes; no crear un plugin nuevo. La actualización se hará después de estabilizar y validar la API, MCP y autenticación de UMA.

### H. Android independiente y escritorio

- Runtime Android empaquetado: ciclo de vida, foreground service cuando sea legal y necesario, notificación clara, parada limpia y recuperación tras cierre.
- Acceso a archivos externos mediante Storage Access Framework (SAF), permisos mínimos y selección explícita de carpetas; no asumir acceso global al almacenamiento.
- Probar restricciones reales de Android 13, Doze, batería, memoria y límites de procesos.
- Mantener WebView local restringido a loopback/recursos empaquetados y revisar navegación, bridges JS y superficies de ataque.
- Diseñar interfaces de plataforma para Linux y Windows; Windows necesitará backend ConPTY y pruebas nativas, no solo compatibilidad de interfaz.
- El escritorio no debe bloquear la estabilidad Android.

## Puertas de aceptación

### CI obligatoria
- Matriz Python soportada; pruebas unitarias y de integración de runtime, API, Git, MCP, scheduler, paquetes, herramientas, auditoría y backups.
- TypeScript/Vite y pruebas de UI/API.
- Build APK y smoke test de runtime empaquetado, subprocess y PTY en emulador.
- Pruebas de regresión de límites, rutas maliciosas, symlinks, permisos, concurrencia, cancelación, recuperación y datos corruptos.

### Samsung físico obligatorio
- Instalar el APK generado desde el commit candidato.
- Arranque sin Termux instalado o iniciado.
- Crear, cambiar y cerrar varias sesiones; teclado, entrada/salida UTF-8, orientación y redimensionamiento.
- Crear/editar/restaurar un archivo con aprobación local; probar conflicto de hash y rechazo de rutas inseguras.
- Cambiar proyectos y comprobar aislamiento de terminal, Workspace, Git y agente.
- Probar funcionamiento sin conexión, reinicio, cierre forzado, batería/Doze y recuperación.
- Confirmar que no quedan procesos o servicios huérfanos.

### Criterio de producto
UMA podrá describirse como más avanzada que Termux en capacidades integradas solo cuando las funciones relevantes estén disponibles, conectadas y probadas. La compatibilidad con paquetes y comandos Linux se medirá por separado; no se afirmará superioridad universal sin evidencia.

## Orden de ejecución recomendado

1. Cerrar historial/restauración segura del Workspace y su API/UI.
2. Completar auditoría integrada de núcleo, seguridad, procesos y backups.
3. Unificar inventario de herramientas, perfiles, instalación aprobada y entornos.
4. Integrar Git, agentes, trabajos, scheduler y diagnósticos en una experiencia coherente.
5. Consolidar MCP local y contratos API; preparar la arquitectura de emparejamiento sin exponer red pública.
6. Ejecutar CI completa, generar APK candidato y validar en Samsung.
7. Solo después de estabilizar UMA, actualizar el mismo UMA Companion v0.1.1 y probar el flujo autorizado de extremo a extremo.
8. Luego pulir diseño, marca, release Android y preparar escritorio.

## Definición de terminado

No se considera listo por tener diez módulos ni por compilar un APK. Se considera listo cuando el runtime local es independiente, las funciones integradas principales están conectadas, las operaciones sensibles exigen aprobación, la auditoría y recuperación pasan pruebas, CI está verde y el usuario confirma el funcionamiento en su Samsung. El plugin UMA Companion se actualiza como una entrega posterior y separada.


## Entrega parcial: historial verificable del Workspace

Estado al 2027-01-01: implementado el índice seguro de metadatos y la consulta de solo lectura. Cada backup nuevo de sobrescritura/eliminación queda ligado a la huella de raíz del proyecto y ruta relativa original; el blob es opaco y su tamaño/SHA-256 se verifica al consultar. Se conectó a AgentRuntime, Agent Bridge, consola local, MCP y vista Detalles de Operations Studio. Backups legacy sin manifiesto quedan sin asociación y no pueden restaurarse de forma segura.

Pruebas Agent Bridge #572 pasaron en Python 3.9/3.11/3.14; Operations Studio Checks #344 pasó. Android APK #80 estaba en proceso. La restauración continúa deshabilitada: falta implementarla como operación mutante con aprobación humana local, hash esperado, validación de proyecto/ruta y pruebas de restauración cruzada, integridad y concurrencia. No declarar historial/restauración como bloque terminado hasta cerrar esa puerta y validar el APK en Samsung físico.


## Estado de implementación: restauración aprobable del Workspace — 01-01-2027

La restauración ya no está solo en diseño: se implementó en la rama como operación restore dentro de AgentRuntime. El motor recupera únicamente blobs indexados, íntegros y ligados a la raíz de proyecto y ruta exactas. La restauración crea un trabajo que queda detenido en approval_required; el operador revisa y aprueba desde Termux. La consola local únicamente solicita ese trabajo, nunca modifica el archivo directamente ni recibe el token humano.

El hash esperado evita sobrescribir una versión que cambió después de abrir el editor. Si el destino aún existe, su contenido actual se respalda antes del reemplazo; si fue eliminado, puede recrearse solo cuando la carpeta padre existe y el hash esperado está vacío. La interfaz solo ofrece copias con integridad verificada y refresca el editor después de completar el trabajo.

Pruebas añadidas para identidad del proyecto/ruta, blobs alterados, backups legacy, aprobación obligatoria, conflictos de SHA-256 y recuperación de archivos eliminados. Estado CI: Operations Studio Checks #347 pasó; Agent Bridge Tests #579 y Android Debug APK #88 están en validación. Aún falta prueba en el Samsung físico y no se declara cerrado el bloque Workspace.


## Catálogo global de recuperación y salud de backups — 01-01-2027

El historial por archivo ahora se complementa con un catálogo paginado del proyecto. Permite localizar versiones de rutas eliminadas, distinguir copias legacy/no asociadas y detectar destinos no disponibles. El catálogo se encuentra ligado a la huella del proyecto, valida integridad SHA-256 y se expone por Agent Bridge, API local y MCP de solo lectura.

El almacén incluye un inventario de salud que detecta blobs registrados ausentes/no regulares, archivos huérfanos y entradas no regulares sin seguir symlinks. La consola muestra esos indicadores. Es un diagnóstico de solo lectura: no existe limpieza automática ni borrado de blobs. Antes de habilitar retención/pruning debe existir una política explícita, previsualización exacta de candidatos, protección de últimas versiones y confirmación local auditada.

CI en commit 961a4d55f036b244d5bca133ed127556821cf56d: Agent Bridge Tests #596 pasó en Python 3.9/3.11/3.14; Operations Studio Checks #351 pasó. Android Debug APK #108 generó y subió el APK; smoke test del emulador pendiente. Validación Samsung física pendiente.


## Gobierno de retención de backups — 2027-01-01

El historial entre procesos usa bloqueo POSIX/Windows y valida que el archivo de bloqueo sea regular y no haya sido sustituido por un enlace. El ajuste de permisos se condiciona a que exista `os.fchmod`; Windows conserva la ACL heredada del directorio privado del estado.

Se implementó una simulación de retención por proyecto. Por defecto conserva las últimas cinco versiones por ruta y examina copias con más de treinta días. Solo propone copias asociadas, antiguas y verificadas por SHA-256; las últimas versiones, legacy, corruptas, ausentes o no regulares quedan protegidas/excluidas. La vista devuelve metadatos mínimos, conteos y bytes, con límite de 200 elementos.

La vista previa está disponible por Agent Runtime, Agent Bridge autenticado, API same-origin de la consola, MCP de solo lectura y Operations Studio. No hay operación de borrado: ningún backup se elimina, mueve o modifica. La limpieza seguirá desactivada hasta diseñar y validar por separado una operación local aprobada y auditada.

Validación CI: Agent Bridge Tests #612 (run `53214693872`) pasó en Python 3.9/3.11/3.14; Operations Studio Checks #355 (run `53214919984`) pasó. Android Debug APK #127 (run `53214920008`) está en ejecución para build y smoke test de emulador. La prueba física en Samsung sigue siendo obligatoria.
