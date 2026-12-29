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
