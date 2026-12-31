# UMA Operations Studio

Interfaz local de UMA construida con React, TypeScript, Vite y xterm.js. La vista React es la interfaz principal; `web/console` se conserva como fallback mínimo si el frontend avanzado no puede arrancar.

## Inicio en Android/Termux o Linux

Desde la raíz del repositorio:

```bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
```

Abre Brave/Chrome en `http://127.0.0.1:5173`. La API local escucha en `http://127.0.0.1:4174` y Vite reenvía `/api` a esa API. Mantén Termux abierto mientras usas la interfaz. Pulsa Ctrl+C en la sesión de Vite para detener la vista y ejecuta `bash uma-web.sh stop-api` para detener la API.

## Funciones de la interfaz

- Operations Studio: resumen, proyectos, workspace, Git, agentes, trabajos, actividad, seguridad y diagnósticos.
- Terminal PTY local con xterm.js, ajuste de tamaño, ANSI, historial, varias sesiones y teclas táctiles.
- Explorador y editor de archivos de texto pequeños; los guardados se convierten en trabajos con aprobación humana local y verificación SHA-256.
- Estado real de Agent Bridge; las funciones desconectadas se identifican como tales.
- Cancelación cooperativa de trabajos; aprobaciones sensibles permanecen en el CLI local.

## Seguridad y límites

- Tanto Vite como la API escuchan solo en loopback. No cambies el host a `0.0.0.0` ni expongas puertos a LAN, Internet, túneles o proxies.
- La terminal hereda los permisos del usuario Android/Linux; no es un sandbox del sistema operativo.
- El editor web no escribe directamente: solicita un trabajo de escritura, verifica la raíz autorizada y el SHA-256 del archivo; el operador debe aprobarlo desde Termux.
- Git en la interfaz es de consulta; cambios Git sensibles se realizan desde el CLI con confirmación.
- UMA funciona localmente sin Vercel, GitHub, ChatGPT ni servicios remotos. GitHub es repositorio/CI opcional, no runtime.
- Esta vista web no equivale a una APK nativa. El proyecto Android, sus permisos, ciclo de vida, empaquetado e instalación deben construirse y probarse aparte.
- El complemento UMA para ChatGPT aún no tiene herramientas operativas conectadas; UMA sigue funcionando independientemente.

## Dependencias

Las versiones se fijan en `package-lock.json`. `install` usa `npm ci` para reproducibilidad. La disponibilidad de Vite/esbuild en Android/Bionic debe comprobarse en el dispositivo; si falla, no se declara validado el frontend Android.
