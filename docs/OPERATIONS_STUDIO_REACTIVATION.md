# Reactivación de Operations Studio

Fecha: 31-12-2026
Rama: feat/uma-complete-dev-terminal-v1

## Cambio aplicado

La interfaz React/TypeScript que ya existía en `apps/web` vuelve a ser la interfaz principal de vista previa local. No se rediseñó la identidad visual: se recuperó la superficie anterior y se conectó al gateway local existente.

- Vite sirve Operations Studio en `127.0.0.1:5173`.
- Las solicitudes `/api` se reenvían a `127.0.0.1:4174`.
- El gateway Python sigue siendo el responsable de la API, credenciales y sesiones PTY.
- xterm.js vuelve a estar disponible en la interfaz React.
- `web/console` se conserva como fallback; no se elimina ni se altera el flujo de cierre/borrado de terminales ya validado por el usuario.
- El servidor Vite y su vista previa quedan enlazados a loopback, nunca a todas las interfaces de red.

## Comandos

```bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
```

Abrir Brave en `http://127.0.0.1:5173`. Para cerrar la vista, Ctrl+C en Termux; luego `bash uma-web.sh stop-api`.

## Validación automatizada

El workflow `UMA Operations Studio Checks` instala las versiones fijadas por `apps/web/package-lock.json`, compila TypeScript/Vite y ejecuta pruebas de la consola fallback y diagnóstico local. El workflow del Agent Bridge también compila y prueba los módulos Python modificados.

## Límites no ocultos

- La compatibilidad de Vite/esbuild con Android/Bionic debe probarse en Termux; CI Linux no demuestra que funcione en el Samsung.
- El editor permite solicitar guardados de texto como trabajos aprobables; compara SHA-256 y exige aprobación desde Termux. No modifica archivos directamente desde el navegador.
- La interfaz no crea una APK ni sustituye el empaquetado Android nativo.
- No se ha conectado todavía el complemento UMA para ChatGPT.
- No se cambió `main`, no se hizo merge ni despliegue remoto.
