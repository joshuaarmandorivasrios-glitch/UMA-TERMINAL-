# Diagnósticos generales de los bloques 7–10

Fecha de actualización: 31-12-2026  
Rama: feat/uma-complete-dev-terminal-v1  
Alcance: dos auditorías estáticas del código y contratos del repositorio, complementadas con la matriz de CI. No sustituyen la ejecución local en Termux ni la validación manual del Samsung Android.

## Diagnóstico 1 — seguridad, almacenamiento y límites de confianza

### Controles verificados en el código actual

- Agent Bridge escucha exclusivamente en loopback; no acepta bind público.
- El token de agente y el token humano de aprobación son distintos. El token humano no se entrega a la consola web ni al complemento.
- Las aprobaciones de operaciones sensibles se ligan al trabajo, proyecto, índice y huella exacta; son de un solo uso y caducan.
- Lecturas de archivos, escrituras y borrados del runtime usan descriptores, rechazo de enlaces simbólicos y límites de tamaño. Las escrituras usan temporal exclusivo y reemplazo atómico; los borrados usan un nombre temporal de retirada y backup.
- La apertura de las raíces del proyecto y del estado recorre componentes mediante descriptores sin seguir symlinks. El runtime rechaza carpetas de estado que sean raíz, ancestro o descendiente del proyecto.
- Agent Bridge abre las carpetas de estado y credenciales mediante descriptores; lectura y escritura de tokens rechazan enlaces simbólicos en el archivo y en cualquier componente del directorio padre. Los tokens existentes con permisos inseguros se rechazan en lugar de corregirse silenciosamente.
- La metadata de sesiones PTY usa descriptores relativos, límites de tamaño, temporales exclusivos y reemplazo atómico; el directorio de estado y sus ancestros se validan sin seguir enlaces.
- Los backups de archivos modificados o eliminados se guardan bajo un directorio privado abierto mediante descriptor, con nombre aleatorio, creación exclusiva y sincronización.
- La restauración de archivos de estado abre archivo y checksum sin seguir symlinks, verifica tamaño y SHA-256, copia el respaldo a una instantánea temporal y extrae exactamente esa instantánea. Solo admite archivos regulares y directorios, rechaza rutas de escape y límites excedidos, extrae en staging privado y cambia el estado mediante rename relativo al descriptor del directorio padre. Si el cambio falla, intenta restaurar el estado anterior.
- La limpieza de staging y del estado anterior recorre directorios mediante descriptores y no sigue enlaces.
- La auditoría mantiene una cadena SHA-256, valida registros antes de añadir nuevos y serializa verificaciones/escrituras entre instancias mediante un archivo de bloqueo privado y flock. Si la cadena o el bloqueo no se pueden verificar, falla de forma cerrada.
- El kill switch se persiste con archivo temporal aleatorio exclusivo, descriptor de directorio, fsync y reemplazo atómico.
- La consola web valida Host/Origin, escucha en loopback, limita respuestas, oculta contenido sensible y mantiene las aprobaciones fuera del navegador.

### Riesgos residuales que no se deben ocultar

- UMA no es un sandbox del sistema operativo. La terminal PTY y los comandos aprobados se ejecutan con los permisos del usuario local.
- El proceso aprobado puede crear procesos hijos o sesiones separadas; los grupos POSIX no garantizan controlar procesos que se desacoplan deliberadamente.
- Algunas operaciones de listado/búsqueda y metadatos todavía usan APIs de rutas. No se deben presentar como un aislamiento fuerte frente a un atacante local concurrente.
- Los tokens locales no tienen expiración ni rotación automática. Faltan identidad criptográfica separada, scopes por herramienta y cuotas independientes por agente/dispositivo.
- SHA-256 con sidecar detecta corrupción respecto al checksum, pero no autentica el origen del respaldo. Los respaldos aún no están cifrados ni firmados.
- La auditoría aporta evidencia de alteración y serializa escritores cooperantes, pero un usuario/proceso con control completo del mismo directorio puede reemplazar tanto el log como el bloqueo.
- El límite de auditoría requiere archivado verificado; todavía no existe rotación autenticada automática.
- El relay remoto sigue experimental y no desplegado. No se permite abrir el Agent Bridge a LAN/Internet ni crear túneles improvisados.

### Resultado del diagnóstico 1

Las rutas críticas de modificación, borrado, backup, restauración y auditoría ahora usan operaciones relativas a descriptores y pruebas negativas específicas. Se redujo el riesgo de symlink/TOCTOU, pero no se declara sandbox, protección frente al mismo usuario ni seguridad multiusuario.

## Diagnóstico 2 — arquitectura, recuperación, herramientas y producto

### Controles y capacidades verificadas

- Runtime local, Agent Bridge, scheduler, registro de proyectos, Git workspace, diagnósticos, consola local y terminal PTY tienen pruebas automatizadas.
- La consola web se ejecuta localmente en el dispositivo: API en 127.0.0.1:4174 y Vite de desarrollo en 127.0.0.1:5173. Vercel no es necesario para el runtime ni la vista previa.
- La terminal PTY es una sesión real del operador local; no es una simulación ni un shell entregado al Agent Bridge.
- El workspace web lista, lee y permite solicitar escrituras de archivos de texto pequeños como trabajos pendientes; compara SHA-256 y exige aprobación humana en Termux. Git en la web sigue siendo de consulta.
- El Project Runner detecta tareas para Node.js (npm, pnpm, Yarn y Bun), Python, Go, Rust, Maven, Gradle, CMake, Swift, Composer y Make. Ejecuta argv sin shell=True, solo tras seleccionar una tarea, con límites de tiempo en run/exec. No instala paquetes automáticamente.
- El diagnóstico local ahora comprueba la presencia del Project Runner y módulos centrales, y verifica la integridad de la cadena de auditoría existente sin sobrescribir registros dañados.
- UMA ofrece detección de gestores de paquetes, planes de herramientas de desarrollo y entornos Linux rootless opcionales. Esas capas son adaptadores al sistema disponible, no un kernel Linux propio ni root real de Android.
- El scheduler actual usa intervalos fijos, registros persistentes y política conservadora at-most-once; no implementa cron completo, zonas horarias/DST, reintentos ni idempotencia durable de extremo a extremo.
- El adaptador MCP stdio local existe, pero no equivale a una conexión operativa de ChatGPT ni ha sido validado con un cliente real.
- El complemento personal y privado UMA Companion ya existe (v0.1.1; ID plugins_6b35cbb243948191a1dac70932c60331), con cuatro Skills. El release actual es Skills-only: no expone herramientas operativas ni está conectado al dispositivo. Se actualizará ese mismo complemento después de estabilizar el núcleo y validar Android.
- El relay HTTPS no está desplegado. No se ha abierto acceso remoto.
- La preview Android integra Chaquopy/Python 3.14, AgentRuntime, Agent Bridge, scheduler, proyectos, TerminalManager Python, diagnósticos, agentes y Operations Studio dentro de la APK; mantiene PTY JNI/C y xterm.js offline como recuperación. API loopback con token efímero, CSP y bloqueo de recursos externos. CI completó build y upload de APK en run 53040527840; el smoke test de emulador seguía en ejecución al redactar esta actualización. SAF, servicio foreground, toolchain manager Android y validación Samsung continúan pendientes.
- Windows ConPTY y el paquete desktop tampoco están implementados.

### Resultado del diagnóstico 2

UMA ya supera una terminal básica en amplitud de arquitectura: integra proyectos, agentes, trabajos con aprobación, scheduler, auditoría, backups, Git, terminal PTY, diagnóstico y detección/ejecución de tareas multi-lenguaje. Sin embargo, todavía no se puede afirmar que la entrega instalada sea más avanzada que Termux hasta probar el producto Android independiente y completar sus adaptadores.

## Validación automatizada actualizada — 31-12-2026

- Agent Bridge Tests run 53034226166: success en Python 3.9, 3.11 y 3.14. Incluye inventario de herramientas, gestores de paquetes, Project Runner, terminal, runtime, seguridad, backups, MCP, scheduler y bridge. Run 53034622857 vuelve a validar el ajuste más reciente de cierre de grupos de procesos.
- Operations Studio build run 53033276500: success en TypeScript y Vite sobre la revisión que incorpora el inventario de herramientas sin rutas absolutas.
- Android Debug APK: run 53040527840 compiló Operations Studio, generó APK y subió `uma-mobile-debug-apk-preview`, pero su smoke test falló porque la comprobación buscó logs tras solo cinco segundos y no capturó registros. No se infiere aún un fallo del runtime. Run 53041994829 valida un polling de hasta 90 segundos y logcat completo. Se usa Ubuntu 24.04, Android API 34 y Gradle 8.11.1.
- La validación CI no demuestra que el entorno Android tenga todas las herramientas disponibles; falta prueba en el dispositivo real.

## Puertas de cierre antes del diseño y APK

1. Sincronizar la rama de trabajo en Termux y ejecutar la suite local completa con `bash uma.sh test`.
2. Levantar la vista previa local con `bash uma.sh web dev` y validar en Brave la API, proyectos, workspace, Git de lectura, PTY, trabajos, eventos y diagnósticos.
3. Validar backup/restore con una carpeta de prueba, scheduler, kill switch, auditoría y permisos; nunca usar datos importantes en la primera restauración.
4. Registrar errores reales y corregirlos en un bloque integrado; repetir CI y suite local.
5. Ejecutar un segundo diagnóstico general sobre el resultado observado en el Samsung.
6. Completar runtime Android integrado, instalar y validar APK en Samsung; después definir el diseño final y crear el logo.
7. Actualizar UMA Companion y validar conexión solo después de que el núcleo local y los permisos estén estabilizados.

No hacer merge a main, despliegues ni conexiones remotas como parte de estos diagnósticos. GitHub sigue siendo repositorio y CI opcional; UMA debe funcionar localmente.
