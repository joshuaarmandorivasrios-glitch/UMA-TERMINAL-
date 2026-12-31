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
- No implementa todavía TLS, cuentas multiusuario, rotación automática de claves, rate limits ni cuotas. La revocación está disponible por API, pero aún no tiene interfaz web.
- No exponerlo a Internet. Antes de desplegarlo en un servidor público hay que ponerlo detrás de HTTPS, añadir autenticación de operador, revocación, límites de solicitudes y revisar aislamiento multiusuario.
- Los trabajos se validan al entrar, pero el nodo debe volver a validarlos con AgentRuntime.
- La aprobación humana de escrituras y ejecución sigue ocurriendo localmente; el relay no puede aprobar operaciones.
- El almacenamiento SQLite es una base inicial de desarrollo, no la solución final multiinstancia para Vercel. La base local se crea con permisos privados.

## Despliegue y estado actual
El relay no está desplegado y no forma parte del runtime local requerido. La consola web se ejecuta en el propio dispositivo mediante \`uma-web.sh dev\`; Vercel no es necesario ni se utilizará como infraestructura de ejecución. El relay seguirá enlazado a loopback durante el desarrollo. No se abrirá un puerto público ni se creará un túnel hasta completar auditoría, autenticación, TLS, límites, revocación y pruebas de aislamiento, con autorización explícita.

## Nodo local
El cliente `relay_node.py` consulta el relay desde el dispositivo y entrega cada trabajo al Agent Bridge local. No abre puertos entrantes. Requiere que el Agent Bridge esté activo en loopback.

En el primer emparejamiento define `UMA_RELAY_ENROLL_TOKEN` y ejecuta:

```bash
python relay_node.py --relay https://TU-RELAY
```

El token del dispositivo queda en `~/.uma/relay-device.json` con permisos privados. Las operaciones que modifican archivos o ejecutan procesos quedan esperando la aprobación local normal de `agentctl.py approve ID`.

La entrega es de tipo *al menos una vez* cuando vence el plazo de entrega (60 segundos); el cliente guarda la relación entre trabajos remotos y locales para reanudarla. No ejecutar dos copias del nodo con el mismo dispositivo.
