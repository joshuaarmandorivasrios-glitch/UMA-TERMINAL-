# UMA Agent Bridge v4

## Qué es
Motor local de trabajos para que un agente autorizado pueda proponer una secuencia de operaciones y recibir estado, eventos y resultados. Usa Python estándar; no requiere una API de IA de pago ni paquetes pip.

Archivos:
- `agent_runtime.py`: validación de pasos, permisos, respaldos, ejecución y registro.
- `agent_bridge.py`: API HTTP autenticada para clientes locales o un proxy HTTPS controlado.
- `test_agent_runtime.py`: pruebas del motor.

## Estado de esta entrega
Es una primera base funcional del agente ejecutor, no una integración terminada de ChatGPT. El puente no convierte automáticamente esta conversación en cliente de tu teléfono. ChatGPT debe admitir un conector/acción compatible y poder alcanzar una URL HTTPS autorizada. Un puerto `127.0.0.1` solo es accesible desde el propio dispositivo.

## Inicio en Termux
Desde la raíz del repositorio:

```bash
pkg install python git
python -m unittest -v test_agent_runtime.py
python agent_bridge.py "$HOME/UMA-TERMINAL-" --state "$HOME/.uma-agent" --port 8766
```

Usa como argumento del proyecto la carpeta real que quieras autorizar. Para NOVA, por ejemplo, sería `$HOME/NOVA-ALERT-1`; no uses esa ruta hasta que quieras autorizar explícitamente ese proyecto.

La primera ejecución crea `~/.uma-agent/agent.token` con permisos privados. El token se muestra una vez en la consola; no lo publiques, no lo pegues en GitHub y no lo incluyas en capturas. Para cambiarlo, detén el servidor, guarda un token nuevo en un archivo privado y ejecuta con `--token-file RUTA`.

## API v1
Todas las rutas requieren `Authorization: Bearer TOKEN`. El puente no habilita CORS.

- `GET /health`: estado del servicio.
- `POST /v1/jobs`: crea un trabajo.
- `GET /v1/jobs/{id}`: estado, pasos y resultados.
- `GET /v1/events?after=0&limit=100`: actividad persistida.
- `POST /v1/jobs/{id}/approve`: aprueba el paso exacto pendiente.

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

Operaciones admitidas: `list`, `read`, `search`, `write`, `mkdir`, `delete`, `exec`. Cada trabajo admite hasta 32 pasos. Los comandos se envían como una lista `argv`; no se admite una cadena de shell, tuberías ni `shell=True`.

## Aprobaciones
Lecturas y búsquedas pueden ejecutarse sin aprobación. Escrituras, creación de carpetas, borrados y ejecución de procesos quedan detenidos hasta que una persona apruebe la huella SHA-256 del paso exacto. Si cambia cualquier argumento, la huella ya no coincide. Sobrescrituras requieren el SHA-256 del contenido que se leyó antes. Los archivos modificados o borrados se respaldan en el directorio de estado.

## Límites de seguridad actuales
- No es un sandbox: un comando aprobado se ejecuta con los permisos del usuario del proceso.
- El proyecto autorizado es el límite de las operaciones de archivos del motor, pero un comando externo puede acceder a otros recursos del sistema con los permisos del usuario.
- El puente escucha en loopback por defecto. No expongas el puerto directamente a Internet ni uses túneles públicos sin una capa HTTPS, autenticación fuerte y restricción de acceso.
- No hay todavía PTY interactiva ni streaming de salida carácter por carácter; la actividad se consulta por eventos y los resultados del proceso llegan al terminar.
- No hay integración directa de ChatGPT implementada en esta versión.
- La compatibilidad Windows no está validada; esta primera entrega está orientada a Termux/Linux.
- No conectes agentes externos ni uses credenciales reales hasta completar la auditoría y las pruebas en el dispositivo.

## Próximos hitos
1. Ejecutar y corregir pruebas en Termux/Android.
2. Añadir PTY y salida incremental, cancelación segura y límites de proceso.
3. Integrar el motor con el panel UMA y su sistema de permisos.
4. Publicar un esquema OpenAPI estable y evaluar un conector HTTPS compatible con ChatGPT.
5. Probar la integración completa con un proyecto de ensayo antes de autorizar NOVA.
