# UMA Web Console

Consola web local de UMA, construida con Vite, React y TypeScript.

## Inicio local en Android/Termux o Linux

Desde la raíz del repositorio:

\`\`\`bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
\`\`\`

Abre en Brave/Chrome del mismo dispositivo:

- Interfaz de desarrollo: http://127.0.0.1:5173
- API local de consola: http://127.0.0.1:4174

El comando \`uma-web.sh dev\` inicia la API local, comprueba su endpoint de diagnóstico y ejecuta Vite enlazado exclusivamente a loopback. La vista Vite reenvía las rutas \`/api\` a la API local. Mantén Termux abierto mientras la usas.

Para detener Vite, pulsa Ctrl+C en su sesión. Para detener la API local:

\`\`\`bash
bash uma-web.sh stop-api
\`\`\`

## Build

\`\`\`bash
bash uma-web.sh build
\`\`\`

También puedes usar \`npm ci\` y \`npm run build\` desde \`apps/web\`.

## Funciones conectadas

- Estado separado de la interfaz web, la API local y Agent Bridge.
- Explorador de proyectos registrados en modo lectura.
- Terminal interactiva PTY local del operador, administrada por la API de consola.
- Vistas de trabajos, eventos, diagnósticos, agentes y Git con los permisos que expone el backend.
- Las funciones que requieren Agent Bridge aparecen desconectadas cuando el puente no está activo; no se inventan datos en vivo.

## Límites

- No necesita Vercel, una cuenta cloud ni GitHub para ejecutarse después de instalar dependencias y construir el frontend.
- GitHub es repositorio y canal opcional de sincronización; no es runtime de UMA.
- La consola solo escucha en loopback. No la expongas a LAN, Internet, túneles ni proxies públicos.
- La terminal ejecuta con los permisos locales del proceso UMA; no es un sandbox del sistema operativo.
- El workspace web sigue siendo de solo lectura. No se debe confundir con un IDE con guardado/edición remota.
- La aplicación Android nativa y el APK todavía no existen en esta rama; el navegador local es la superficie de validación actual.
- El complemento operativo de ChatGPT sigue pendiente; la UMA local no depende de él.
