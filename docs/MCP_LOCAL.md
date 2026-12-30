# UMA MCP local — adaptador stdio

UMA incluye un adaptador MCP stdio independiente del núcleo. Se comunica exclusivamente con Agent Bridge en loopback y usa el token de agente privado; nunca carga ni transmite el token humano.

## Requisitos
- Python 3.9+.
- Agent Bridge iniciado con bash uma.sh agent-start RUTA.
- Archivo ~/.uma/agent.token con permisos 0600.

## Inicio
Desde la raíz del repositorio:

    bash uma.sh mcp

El proceso lee mensajes JSON-RPC/MCP por stdin y escribe respuestas por stdout. Los mensajes de diagnóstico van a stderr. Para un cliente MCP de escritorio, configura el comando local con bash y la ruta absoluta al repositorio; la configuración exacta depende del cliente.

## Herramientas
- uma_status: estado del puente.
- uma_queue: contadores y límites.
- uma_jobs: trabajos recientes.
- uma_workspace_list: lista segura del workspace autorizado.
- uma_workspace_read: lectura de texto permitida.
- uma_submit_job: propone trabajo al runtime.

uma_submit_job no aprueba operaciones. Escritura, borrado, creación de directorios y ejecución permanecen en approval_required hasta que el operador las apruebe con agentctl en Termux.

## Seguridad y límites
- Solo acepta Agent Bridge HTTP loopback; rechaza URLs públicas, credenciales embebidas y tokens en URL.
- No habilita CORS ni servidor HTTP MCP público.
- No expone terminal PTY, tokens, secretos ni acciones de aprobación.
- La lectura/escritura queda restringida por la raíz del Agent Bridge y sus validaciones.
- Esto no conecta automáticamente ChatGPT con el teléfono. Un MCP stdio solo sirve a clientes que puedan iniciar procesos locales en el mismo dispositivo/host. Para ChatGPT remoto se necesitará un transporte HTTPS/relay auditado y una configuración admitida por la cuenta.
