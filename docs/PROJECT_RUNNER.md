# UMA Project Runner

UMA incluye un ejecutor de tareas por proyecto. Detecta manifiestos y ofrece tareas comunes para que el operador no tenga que recordar cada comando de cada ecosistema.

## Registrar y descubrir

```bash
bash uma.sh projects add "Mi proyecto" "$HOME/ruta/al/proyecto"
bash uma.sh projects list
bash uma.sh inspect ID_DEL_PROYECTO
bash uma.sh tasks ID_DEL_PROYECTO
```

La inspección lee manifiestos pequeños mediante descriptores y rechaza enlaces simbólicos. No ejecuta scripts al descubrirlos ni imprime sus cuerpos.

## Tareas detectadas

- Node.js: scripts declarados en package.json; detecta npm, pnpm, Yarn o Bun por archivos lock.
- Python: entrypoints main.py, app.py o run.py; pruebas unittest.
- Go: run, test y build.
- Rust/Cargo: run, test y build.
- Maven: test y package.
- Gradle: test y build, usando gradlew cuando existe.
- CMake: configure y build.
- Swift: test y build.
- Composer: scripts declarados en composer.json.
- Make: objetivos habituales build, test, run, install y clean.

## Ejecutar

```bash
bash uma.sh run ID_DEL_PROYECTO node:dev
bash uma.sh run ID_DEL_PROYECTO python:run
bash uma.sh run ID_DEL_PROYECTO --timeout 900 cargo:test
bash uma.sh run ID_DEL_PROYECTO node:dev -- --host 127.0.0.1
bash uma.sh exec ID_DEL_PROYECTO -- python -m unittest discover -v
```

El comando seleccionado se ejecuta desde la raíz del proyecto registrado, con argv y shell=False. Se puede pasar un límite de 1 a 3600 segundos a run. exec requiere escribir explícitamente el programa y sus argumentos; run y exec aceptan límites de 1 a 3600 segundos.

## Seguridad y límites

- Descubrir e inspeccionar no ejecuta código.
- No instala paquetes ni modifica gestores de paquetes automáticamente.
- Elegir run o exec significa que el operador solicita ejecutar el proceso.
- Los scripts de package.json, composer.json, Makefile, Maven y Gradle pueden ejecutar código arbitrario. Revísalos antes de ejecutarlos.
- Los procesos heredan los permisos locales del usuario. El runner no es un sandbox.
- El comando no expone tokens de Agent Bridge al proyecto.
- En Android, la disponibilidad de cada lenguaje depende de las herramientas instaladas en el runtime final de UMA.

## Integración

CLI: `uma.sh inspect`, `uma.sh tasks`, `uma.sh run` y `uma.sh exec`.
Código: `uma_run.py`.
Pruebas: `test_uma_run.py`.
