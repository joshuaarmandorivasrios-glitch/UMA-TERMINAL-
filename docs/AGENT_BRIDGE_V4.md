# UMA Agent Bridge v4

## Qué es
Motor local de trabajos para que un agente autorizado pueda proponer una secuencia de operaciones y recibir estado, eventos y resultados. Usa Python estándar; no requiere una API de IA de pago ni paquetes pip.

Archivos:
- `agent_runtime.py`: validación de pasos, permisos, respaldos, ejecución y registro.
- `agent_bridge.py`: API HTTP autenticada, estrictamente limitada a loopback `127.0.0.1`.
- `agentctl.py`: monitor local de trabajos y aprobación interactiva.
- `test_agent_runtime.py` y `test_agent_bridge.py`: pruebas del motor y del transporte.

## Estado de esta entrega
Es una primera base funcional del agente ejecutor, no una integración terminada de ChatGPT. El puente no convierte automáticamente esta conversación en cliente de tu teléfono. ChatGPT no puede alcanzar directamente el puerto local. Agent Bridge rechaza cualquier bind distinto de `127.0.0.1`; no lo expongas mediante un túnel o proxy público. Un relay HTTPS futuro requerirá una implementación y autorización separadas.

## Inicio en Termux
Desde la raíz del repositorio:

```bash
pkg install python git
bash uma.sh test
bash uma.sh agent-start "$HOME/mi-proyecto" 8766
```

Usa como argumento del proyecto la carpeta real que quieras autorizar. Para NOVA, por ejemplo, sería `$HOME/NOVA-ALERT-1`; no uses esa ruta hasta que quieras autorizar explícitamente ese proyecto.

La primera ejecución crea `~/.uma/agent.token` y `~/.uma/agent-approval.token` con permisos privados, o dentro de la ruta indicada por `UMA_STATE`. El token del agente autentica consultas y trabajos; el token humano se exige además para aprobar. Por seguridad, los valores no se imprimen en pantalla ni en los logs: permanecen en archivos privados. No los publiques, no los pegues en GitHub ni los incluyas en capturas. Si necesitas consultarlos, hazlo únicamente dentro de Termux y no compartas su contenido. Puedes sustituir las ubicaciones con `--token-file` y `--approval-token-file`.

## API v1
Todas las rutas requieren `Authorization: Bearer TOKEN`. El puente no habilita CORS. La ruta de aprobación también exige `X-UMA-Approval: TOKEN_HUMANO`; es una credencial separada que no debe entregarse al agente.

- `GET /health`: estado del servicio.
- `POST /v1/jobs`: crea un trabajo.
- `GET /v1/jobs/{id}`: estado, pasos y resultados.
- `GET /v1/jobs`: lista de trabajos recientes.
- `GET /v1/events?after=0&limit=100`: actividad persistida.
- `POST /v1/jobs/{id}/approve`: aprueba el paso exacto pendiente; requiere el token humano adicional.

Ejemplo de trabajo de solo lectura:

```json
{
  "title": "Inspeccionar el proyecto",
  "steps": [
    {"op": "list", "path": "."},
    {"op": "read", "path": "README.md"},
    {"op": "search", "path": ".", "query": "TODO"}
  ]
}
```

Ejemplo de ejecución (requiere aprobación):

```json
{
  "title": "Ejecutar pruebas",
  "steps": [
    {"op": "exec", "argv": ["python", "-m", "unittest", "-v"], "cwd": ".", "timeout": 120}
  ]
}
```

Operaciones admitidas: `list`, `read`, `search`, `write`, `mkdir`, `delete`, `restore`, `exec`. Cada trabajo admite hasta 32 pasos. Los comandos se envían como una lista `argv`; no se admite una cadena de shell, tuberías ni `shell=True`.

## Aprobaciones
Las lecturas de archivos regulares se limitan por tamaño y se realizan con descriptores y rechazo de enlaces simbólicos en POSIX. La búsqueda examina como máximo 5.000 entradas, devuelve hasta 100 coincidencias y procesa como máximo 16 MiB por operación. Sobrescrituras y borrados sólo respaldan archivos regulares de hasta 16 MiB; los respaldos se crean con permisos privados. Lecturas y búsquedas pueden ejecutarse sin aprobación. Escrituras, creación de carpetas, borrados, restauraciones y ejecución de procesos quedan detenidos hasta que una persona apruebe la huella SHA-256 del paso exacto. La huella incluye el trabajo, proyecto e índice del paso; la aprobación es de un solo uso y caduca a los cinco minutos. Si cambia cualquier argumento, la huella ya no coincide. Sobrescrituras requieren el SHA-256 del contenido que se leyó antes. Los archivos modificados o borrados se respaldan en el directorio de estado.


## Monitor y aprobación desde Termux

Con el puente encendido, puedes ver trabajos sin usar una API externa:

```bash
python agentctl.py list
python agentctl.py show ID_DEL_TRABAJO
python agentctl.py events
python agentctl.py approve ID_DEL_TRABAJO
```

El comando `approve` muestra la operación completa y exige escribir `SI`. Lee el token humano privado desde el directorio de estado; no se lo entrega al agente. Si configuraste `UMA_STATE` con otra ruta, añade `--state RUTA`.

## Límites de seguridad actuales
- No es un sandbox: un comando aprobado se ejecuta con los permisos del usuario del proceso.
- El proyecto autorizado es el límite de las operaciones de archivos del motor, pero un comando externo puede acceder a otros recursos del sistema con los permisos del usuario.
- El puente rechaza cualquier bind distinto de `127.0.0.1`. No lo expongas a Internet, LAN, túneles ni proxies públicos. Un relay remoto deberá ser un componente separado y auditado.
- No hay todavía PTY interactiva ni streaming de salida carácter por carácter; la actividad se consulta por eventos y los resultados del proceso llegan al terminar.
- No hay integración directa de ChatGPT implementada en esta versión.
- La compatibilidad Windows no está validada; esta primera entrega está orientada a Termux/Linux.
- No conectes agentes externos ni uses credenciales reales hasta completar la auditoría y las pruebas en el dispositivo.

## Próximos hitos
1. Ejecutar y corregir pruebas en Termux/Android.
2. Integrar el motor de trabajos con la terminal PTY existente sin convertir el Agent Bridge en una terminal interactiva.
3. Integrar el motor con el panel UMA y su sistema de permisos.
4. Publicar un esquema OpenAPI estable y evaluar un conector HTTPS compatible con ChatGPT.
5. Probar la integración completa con un proyecto de ensayo antes de autorizar NOVA.

## Auditoría y kill switch

Los eventos del runtime también se registran en `agent-audit.jsonl`, una cadena SHA-256 verificable. Comprueba su integridad con `python agentctl.py audit`. Si la cadena está alterada o llena, las operaciones que requieren registrar eventos se detienen. El kill switch se consulta con `python agentctl.py safety status`; `stop` detiene nuevas tareas y solicita cancelar las activas, y `start` lo libera tras confirmación humana e integridad de auditoría.

## Automatizaciones locales

El Agent Bridge inicia un scheduler local con todas las automatizaciones desactivadas por defecto. Consulta `python agentctl.py schedule list`. Para crear una, prepara un JSON con `title`, `interval_seconds` y `steps`, y ejecuta `python agentctl.py schedule add archivo.json`. La creación, activación, pausa y eliminación requieren el token humano local. Consulta `docs/SCHEDULER_LOCAL.md`.

## MCP stdio local

El adaptador local se inicia con `bash uma.sh mcp`. Expone herramientas de estado, cola, trabajos, workspace de solo lectura y envío de propuestas de trabajo. No expone terminal interactiva ni aprobación humana. Consulta `docs/MCP_LOCAL.md`.


## Persistencia del planificador

El registro local de automatizaciones se abre mediante descriptor, con rechazo de enlaces simbólicos, validación de archivo regular, lectura acotada y permisos privados. Los datos corruptos o estructuralmente inválidos no se sustituyen automáticamente: el servicio falla de forma cerrada y conserva el archivo para recuperación. La escritura usa temporal exclusivo, reemplazo atómico y sincronización del directorio cuando la plataforma lo permite.


### Restauración de versiones del Workspace

restore es una operación mutante y siempre requiere aprobación local. Su paso contiene path, backup_id y expected_sha256. El motor solo restaura blobs del índice verificable ligados al mismo proyecto y ruta, y rechaza copias legacy, corruptas, cruzadas o no asociadas. Si el archivo destino existe, expected_sha256 debe coincidir con su contenido actual; el runtime respalda ese contenido antes de reemplazarlo. Para recuperar un archivo eliminado, el hash esperado debe ser vacío y la carpeta padre debe existir. La consola web solo puede crear la solicitud de trabajo: la aprobación se realiza desde Termux y nunca se entrega al navegador ni a un agente remoto.


### Catálogo de recuperación del proyecto

GET /v1/workspace/recovery?limit=50&offset=0 devuelve un catálogo paginado ligado al proyecto configurado. Incluye ruta relativa original, identificador opaco, operación, timestamp, tamaño, SHA-256, integridad y estado de la ruta (present, deleted, unavailable o unassociated). La respuesta incluye storage_health con conteos de blobs indexados, faltantes/no regulares, huérfanos y entradas inseguras. La inspección es de solo lectura y no sigue enlaces simbólicos ni elimina archivos.

MCP expone uma_workspace_recovery como herramienta GET de solo lectura. Las propuestas restore siguen pasando por POST /v1/jobs y requieren aprobación humana local; no existe endpoint de aprobación remota.
