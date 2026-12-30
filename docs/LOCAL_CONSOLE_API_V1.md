# UMA Local Console API v1

## Objetivo

\`uma_console.py\` sirve el build de \`apps/web\` en loopback y ofrece una API same-origin de solo lectura para consultar el Agent Bridge local. No es un relay cloud ni un conector de ChatGPT.

## Arranque en Termux

Desde la raíz del repositorio:

\`\`\`bash
cd apps/web
npm install
npm run build
cd ../..

# Inicia el puente local para este repositorio.
bash uma.sh agent-start "$PWD" 8766

# En otra sesión de Termux, inicia la consola web.
bash uma.sh console
\`\`\`

Abre \`http://127.0.0.1:4174\` en el navegador del mismo dispositivo. Para detener el Agent Bridge: \`bash uma.sh agent-stop\`. La consola se detiene con Ctrl+C en la sesión donde se inició.

El puente crea o reutiliza credenciales privadas en \`~/.uma/agent.token\` y \`~/.uma/agent-approval.token\`. La consola solo lee la primera y nunca transmite ninguna credencial al navegador.

## Endpoints

| Ruta | Método | Uso |
|---|---|---|
| \`/api/status\` | GET | Estado mínimo del Agent Bridge |
| \`/api/jobs?limit=12\` | GET | Resumen de trabajos, sin pasos, resultados ni stdout |
| \`/api/events?after=0&limit=30\` | GET | Eventos minimizados, sin texto libre ni resultados |
| \`/api/*\` | POST/PUT/DELETE | Rechazado |

El navegador no puede aprobar trabajos, escribir archivos, borrar ni ejecutar procesos. Las aprobaciones continúan en \`agentctl.py\` desde Termux, con la credencial humana separada.

## Límites y seguridad

- La consola solo escucha en \`127.0.0.1\` o \`::1\`; no admite bind público.
- El destino del Agent Bridge debe ser HTTP loopback. No funciona como proxy a hosts arbitrarios.
- Las peticiones del navegador se limitan por \`Host\` y \`Origin\`; no se habilita CORS.
- La API minimiza los campos: no devuelve rutas de proyecto, cuerpos de archivos, pasos de trabajo, errores internos ni salida de procesos.
- Los listados de directorios están deshabilitados; las rutas estáticas se resuelven dentro de \`apps/web/dist\`.
- Se añaden CSP, \`X-Frame-Options\`, \`X-Content-Type-Options\`, \`Referrer-Policy\` y \`Cache-Control: no-store\` para API.
- La interfaz actual sigue siendo un explorador de fragmentos de código de muestra. Esta entrega conecta estado, trabajos y eventos; no habilita lectura o edición de archivos reales desde el navegador.
- El Agent Bridge no es un sandbox. Los comandos aprobados siguen ejecutándose con los permisos del usuario. No expongas el puerto ni uses datos sensibles en un proyecto de prueba.

## Validación

Ejecuta \`python test_uma_console.py\` y después \`bash uma.sh test\`. CI ejecuta la prueba de consola en Python 3.9, 3.11 y 3.14. La prueba local en Android/Termux sigue siendo obligatoria antes de considerar el bloque validado en el dispositivo.
