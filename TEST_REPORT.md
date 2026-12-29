# Informe de pruebas y compatibilidad
Solo Linux (contenedor) y Chromium a 390x800.
Base 3.0 antes de cambiar: 10/10.
```
.........
----------------------------------------------------------------------
Ran 9 tests in 0.576s

OK
...
----------------------------------------------------------------------
Ran 3 tests in 5.176s

OK
OK terminal
OK editor
OK control
OK sin errores JS (Chromium, 390x800)
setup ok
Ya configurado; no cambio las claves
Encendido
Encendido
Detenido
Apagado
restore ok
MCP repetido: 5/5
```
Los botones nuevos del panel (proyecto, renombrar, copiar, borrar) no se probaron en navegador.
Sin probar: Termux, Android, Windows, ChatGPT, Claude Code, pull, push, NOVA real.


## Agente local v4 — CI Linux (2026-12-29)

Commit validado: `f11dee7bfb16ea5393b74dca563a5b885f9dd726`.

GitHub Actions ejecutó correctamente:
- 9 pruebas del núcleo existente.
- 3 pruebas MCP existentes.
- 9 pruebas del nuevo motor de agente.
- 1 prueba de integración HTTP y separación de credenciales.
- Compilación de módulos Python y sintaxis de `uma.sh`.

Resultado: **22 pruebas aprobadas** en Linux/Python 3.11.18. Esta validación no sustituye las pruebas en Android/Termux ni acredita todavía una conexión directa con ChatGPT.


## Agente local v4 — ampliación de seguridad (2026-12-29)

Commit validado: `b0ee12c58712663c4380fa8b3583a25d77d6889e`.
GitHub Actions en Linux/Python 3.11.18: **23 pruebas aprobadas** (9 núcleo, 3 MCP, 10 motor de agente y 1 integración HTTP). También pasaron compilación Python y sintaxis Bash.

La matriz adicional de compatibilidad Python 3.9/3.11/3.14 está en curso; no se considera validada hasta que terminen sus ejecuciones.


## Plataforma híbrida — validación inicial (2026-12-29)

### Consola web
- Aplicación Vite + React + TypeScript en `apps/web`.
- GitHub Actions: type-check y build correctos.
- Vercel Hobby: despliegue `READY` para la rama `feat/uma-hybrid-platform-foundation`.
- Build de producción: 1,577 módulos transformados; artefactos estáticos generados correctamente.
- La interfaz es una vista previa con datos demostrativos. No se ha conectado a un nodo UMA ni ejecuta comandos.

### Núcleo / matriz Python
GitHub Actions completó correctamente los jobs en:
- Python 3.9 / Ubuntu 22.04.
- Python 3.11 / Ubuntu latest.
- Python 3.14 / Ubuntu latest.

En las tres versiones pasaron compilación, pruebas del núcleo, MCP existente, motor de agente, integración HTTP y sintaxis Bash. La matriz acredita compatibilidad en esos runners Linux; no acredita todavía compatibilidad Android/Termux, Windows, PTY ni aislamiento sandbox.

### Pendientes explícitos
- Relay HTTPS con emparejamiento/revocación de nodos y estado persistente.
- Integración de telemetría real en la consola.
- Terminal PTY real, streaming y cancelación segura.
- Auditoría de aislamiento de procesos y rutas antes de ejecutar comandos sensibles.
- Aplicación Android y empaquetado desktop.
- Adaptador opcional de ChatGPT y pruebas de extremo a extremo.


## Relay v1 y nodo local — implementación añadida (2026-12-29)

- Se añadió `relay/uma_relay.py`: cola SQLite, credencial de emparejamiento, token único por dispositivo, credencial de control separada, consulta de trabajos, resultados, eventos y revocación.
- Se añadió `relay_node.py`: el dispositivo consulta el relay y entrega trabajos al Agent Bridge local. El cliente exige HTTPS para relay remoto y solo permite HTTP en loopback.
- Se añadió resumen de resultados con minimización de datos: el relay no recibe contenido de archivos ni stdout/stderr completos.
- Las operaciones de escritura, borrado y ejecución continúan requiriendo aprobación local mediante `agentctl.py`.
- Se añadieron pruebas para autenticación, aislamiento, reintento de entrega, revocación, privacidad del resumen y validación HTTPS.

**Estado de validación:** GitHub Actions terminó correctamente en el commit `c89b8fa0fa0710409a77f173e9adbf907d3f51c5`. El workflow `UMA Agent Bridge Tests` (run 43) pasó en Python 3.9, 3.11 y 3.14; en las tres versiones pasaron compilación, núcleo, MCP, motor de agente, puente HTTP, relay, nodo y sintaxis Bash. El workflow `UMA Web Console Build` (run 32) también terminó correctamente con type-check y build. Esta validación es Linux/CI; aún falta ejecutar el bloque en Termux/Android.

**Límites:** relay v1 es local y experimental; no está publicado en Internet, no está conectado a Vercel, no tiene cuentas multiusuario ni TLS propio, y no es todavía una solución de producción. No se reutilizó la base Supabase de RIWIRDS ni se creó infraestructura que pueda generar cargos.


### Ejecuciones CI del bloque Relay v1
- Commit: `c89b8fa0fa0710409a77f173e9adbf907d3f51c5`.
- Python matrix run 43: 3.9, 3.11 y 3.14 — todos `success`.
- Web build run 32 — `success`.
- No se desplegó el relay en la nube; la consola web sigue siendo una vista de demostración.
