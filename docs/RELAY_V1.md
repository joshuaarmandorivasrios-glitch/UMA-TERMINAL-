# UMA Relay v1 — protocolo inicial

## Qué hace
El relay es un cartero seguro entre la consola y los dispositivos. Recibe trabajos JSON, los guarda en SQLite y los entrega cuando el dispositivo pregunta. **No ejecuta comandos ni contiene acceso al sistema de archivos del dispositivo.**

## Rutas
- \`GET /health\`: estado básico.
- \`POST /v1/enroll\`: empareja un dispositivo usando \`X-UMA-Enroll\`; devuelve un token único que solo se muestra una vez.
- \`GET /v1/device/poll\`: el nodo consulta trabajos con su token Bearer.
- \`POST /v1/device/commands/{id}/result\`: el nodo informa estado y resultado.
- \`GET /v1/control/devices\`: lista dispositivos (token de control).
- \`POST /v1/control/commands\`: crea un trabajo para un dispositivo.
- \`GET /v1/control/commands/{id}\`: consulta el estado de un trabajo.

## Secretos
Configurar dos valores aleatorios, distintos y de al menos 32 caracteres:
- \`UMA_RELAY_ENROLL_TOKEN\`: emparejamiento inicial.
- \`UMA_RELAY_CONTROL_TOKEN\`: acceso de la consola/operador.

Los tokens de dispositivos se generan al emparejar; la base de datos conserva su hash. No guardar secretos en el frontend, repositorio, URLs ni logs.

## Ejecución local de pruebas
\`\`\`bash
python -m unittest discover -s . -p 'test_uma_relay.py' -v
\`\`\`

## Seguridad y límites actuales
- El servidor solo escucha en \`127.0.0.1\`; rechaza cualquier bind remoto.
- No implementa todavía TLS, usuarios, revocación desde UI, rotación de claves ni cuotas.
- No exponerlo a Internet. Antes de desplegarlo en un servidor público hay que ponerlo detrás de HTTPS, añadir autenticación de operador, revocación, límites de solicitudes y revisar aislamiento multiusuario.
- Los trabajos se validan al entrar, pero el nodo debe volver a validarlos con AgentRuntime.
- La aprobación humana de escrituras y ejecución sigue ocurriendo localmente; el relay no puede aprobar operaciones.
- El almacenamiento SQLite es una base inicial de desarrollo, no la solución final multiinstancia para Vercel.

## Vercel
Vercel seguirá alojando la consola web. No desplegamos este proceso Python como una función serverless porque necesita estado persistente y entrega de trabajos. La conexión con Vercel se implementará mediante una API de control con almacenamiento duradero, después de seleccionar y validar un backend gratuito adecuado.
