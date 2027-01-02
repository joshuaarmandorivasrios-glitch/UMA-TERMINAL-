# Perfiles de herramientas de desarrollo

UMA incluye un diagnóstico local para comprobar qué herramientas existen en el host y generar planes revisables. No descarga ni instala herramientas automáticamente.

## Comandos

```bash
bash uma.sh devtools list
bash uma.sh devtools show nova
bash uma.sh devtools doctor
bash uma.sh devtools check nova
bash uma.sh devtools plan nova
bash uma.sh devtools check web
bash uma.sh devtools plan web
```

Los perfiles disponibles son:

- `nova`: Python, pip y Git obligatorios; Clang, Make, CMake y uv opcionales. Es una preparación genérica para desarrollo Python/ML; no abre ni modifica NOVA-ALERT-1.
- `python`: desarrollo Python general.
- `web`: Node.js, npm y Git.
- `native`: Clang, Make, CMake, pkg-config y Git.
- `full`: combinación amplia de herramientas; las herramientas de plataforma adicionales son opcionales.

`doctor` informa las herramientas detectadas y sus versiones. `check` devuelve código 0 cuando están presentes todas las herramientas obligatorias y 1 cuando faltan. `plan` compara las ausencias con nombres de paquetes conocidos para el gestor detectado y muestra comandos sugeridos.


## Inventario en Operations Studio

La sección **Herramientas** consume `GET /api/tools` de la consola loopback. El esquema v2 informa categorías, ejecutable (solo nombre, nunca ruta absoluta), versión sanitizada, estado de consulta y preparación de los perfiles `nova`, `python`, `web`, `native` y `full`. Para cada perfil muestra dependencias obligatorias y opcionales ausentes.

Los sondeos de versión se limitan al catálogo estático, usan argumentos fijos y `shell=False`, timeout de 0.5 segundos por herramienta y un máximo de cuatro procesos de consulta simultáneos. El endpoint no invoca instalación, eliminación, actualización ni elevación. Una herramienta detectada cuya versión no pudo consultarse se mantiene como instalada con estado `version_unavailable`.


## Seguridad y límites

- Los diagnósticos consultan rutas y versiones con argumentos separados, sin shell.
- Los planes no instalan nada ni elevan privilegios.
- Los nombres de paquetes se mapean únicamente para familias conocidas; los demás se marcan para revisión manual.
- Un paquete puede no existir en el repositorio o arquitectura del dispositivo. Revisa el nombre y el comando antes de autorizarlo con `--yes`.
- La detección se refiere al entorno donde corre Python. Para herramientas dentro de una distribución PRoot, ejecuta el diagnóstico desde esa distribución.
- En Android, las herramientas Termux usan binarios Bionic. Un userland PRoot permite otras herramientas Linux, pero no convierte el kernel Android en una VM.

El perfil `nova` solo prepara el host para trabajar con proyectos Python. NOVA-ALERT-1 permanece independiente y no se modifica.
