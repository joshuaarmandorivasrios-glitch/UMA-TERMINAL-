# UMA Local Console API v1

## Objetivo

\`uma_console.py\` sirve el build de \`apps/web\` y expone una API same-origin para la consola local. No es un relay cloud ni un conector de ChatGPT. La ejecución permanece en el dispositivo.

## Arranque en Termux

Desde la raíz del repositorio:

\`\`\`bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
\`\`\`

Abre Brave/Chrome en \`http://127.0.0.1:5173\`. Vite reenvía \`/api\` a la API local en \`http://127.0.0.1:4174\`. El comando \`dev\` inicia la API y comprueba el registro de diagnósticos antes de levantar Vite.

Para detener Vite: Ctrl+C en esa sesión. Para detener la API: \`bash uma-web.sh stop-api\`.

Agent Bridge es un servicio independiente. Si se necesitan agentes y trabajos, inícialo por separado desde Termux con \`bash uma.sh agent-start RUTA\`. Sin el puente, la consola y la terminal PTY local pueden seguir disponibles, pero las vistas que dependen de agentes mostrarán desconexión real.

## Endpoints

| Ruta | Método | Uso |
|---|---|---|
| \`/api/status\` | GET | Salud mínima de Agent Bridge |
| \`/api/jobs?limit=12\` | GET | Resumen de trabajos |
| \`/api/queue\` | GET | Contadores y límites de cola |
| \`/api/events?after=0&limit=30\` | GET | Eventos minimizados |
| \`/api/agents\` | GET | Catálogo de agentes y adaptadores |
| \`/api/projects\` | GET | Proyectos registrados |
| \`/api/workspace/list\` | GET | Lista segura de archivos del proyecto activo |
| \`/api/workspace/read\` | GET | Lee texto permitido del proyecto |
| \`/api/diagnostics\` | GET | Lee diagnósticos locales |
| \`/api/diagnostics/report\` | POST | Guarda un reporte local |
| \`/api/terminal/sessions\` | GET/POST | Lista o crea una sesión PTY local |
| \`/api/terminal/input\` | POST | Envía entrada a una sesión PTY |
| \`/api/terminal/resize\` | POST | Ajusta filas/columnas |
| \`/api/terminal/read\` | GET | Lee salida acotada por cursor |
| \`/api/terminal/stop\` | POST | Detiene una sesión |
| \`/api/terminal/rename\` | POST | Renombra una sesión |
| \`/api/terminal/close\` | POST | Detiene y conserva el historial |
| \`/api/terminal/delete\` | POST | Detiene y elimina el registro histórico |
| \`/api/git/*\` | GET | Consultas Git de solo lectura |

Las operaciones de aprobación del Agent Runtime permanecen en el CLI local del operador; la consola no entrega el token humano al navegador.

## Límites y seguridad

- Solo escucha en loopback; no admite bind público.
- Valida Host y Origin, no habilita CORS y no admite destinos arbitrarios.
- Los proyectos deben registrarse previamente desde el CLI local.
- El workspace web solo lista y lee archivos de texto pequeños; no guarda, borra ni ejecuta archivos.
- La terminal PTY es local al operador y ejecuta con sus permisos del SO. No es un sandbox.
- Las rutas estáticas quedan dentro de \`apps/web/dist\`; se bloquean dotfiles, traversal y symlinks.
- La API aplica límites, redacción de diagnósticos y cabeceras de seguridad.
- No expongas el puerto a LAN, Internet, túneles ni proxies públicos.

## Validación

CI ejecuta pruebas de consola, terminal, runtime, proyectos, auditoría, respaldos, relay y scheduler en Python 3.9, 3.11 y 3.14. La build web se valida por separado. La validación manual en Android/Termux/Brave sigue siendo obligatoria.
