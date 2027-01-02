# Gestores de paquetes y compatibilidad de terminal

## Alcance

UMA utiliza el gestor nativo del sistema anfitrión; no inventa un repositorio universal ni descarga ejecutables por su cuenta. En Termux detecta `pkg`; en Linux detecta apt, dnf/yum, pacman, zypper o apk; en macOS detecta Homebrew; en Windows detecta winget, Chocolatey o Scoop si están instalados.

## Comandos

```bash
python uma_packages.py detect
python uma_packages.py search nodejs
python uma_packages.py install nodejs --yes
python uma_packages.py list
python uma_packages.py update --yes
python uma_packages.py upgrade --yes
```

En Termux, por ejemplo, `nodejs` y `python` se instalan desde los repositorios de Termux. El nombre exacto del paquete depende del gestor y de sus repositorios. En Debian/Ubuntu puede requerirse privilegio administrativo; UMA no añade `sudo` automáticamente ni evita las políticas del sistema. En Windows, winget puede pedir elevación o confirmación propia.

## Límites importantes

- Un gestor solo instala paquetes disponibles para su sistema, arquitectura y repositorios configurados.
- Un paquete Linux glibc no se vuelve compatible con Android/Bionic por instalarlo desde UMA.
- Los comandos nativos pueden necesitar permisos de administrador, conexión, espacio y aceptar licencias.
- UMA no instala automáticamente gestores alternativos, no habilita repositorios de terceros y no ejecuta operaciones de modificación sin `--yes`.
- El terminal interactivo actual usa POSIX PTY. Windows ConPTY todavía no está implementado; esta capa de paquetes puede detectar gestores Windows, pero no significa que el terminal Windows ya esté terminado.
- Para ejecutar distribuciones Linux en Android se evaluará un backend opcional aislado (por ejemplo, proot-distro) en una etapa separada, con límites de almacenamiento y sin root. No se instala ni activa automáticamente.

## Filosofía

El objetivo es ofrecer una terminal de desarrollo multiplataforma basada en las herramientas reales del host, con detección explícita y sin afirmar compatibilidad que no haya sido probada. No existe una promesa de ejecutar literalmente cualquier comando en cualquier sistema operativo.


## Separación entre inventario y gestor

El inventario de herramientas de Operations Studio es una consulta independiente y de solo lectura. Detectar `pkg`, `apt`, `winget` u otro gestor no autoriza a instalar, quitar o actualizar paquetes. La versión del ejecutable y la preparación de perfiles se consultan con sondeos acotados; cualquier modificación continúa siendo una acción explícita del operador mediante CLI y confirmación.


## Compatibilidad del host

La consola consulta `uma_package_policy.py` para clasificar los gestores detectados según sistema operativo y arquitectura. La evaluación es de solo lectura y no confirma disponibilidad de paquetes en repositorios. Consulta `docs/PACKAGE_COMPATIBILITY_POLICY.md` para los criterios y límites. Ningún resultado de compatibilidad autoriza una instalación.


## Plan de operación revisable

El panel Herramientas puede generar una vista previa de instalación o eliminación con `POST /api/packages/plan`. Esta operación valida gestor, host, ejecutable e identificador y calcula una huella estable. No ejecuta el gestor ni confirma la disponibilidad del paquete en el repositorio. La ejecución permanece deshabilitada. Consulta `docs/PACKAGE_COMPATIBILITY_POLICY.md` para los límites.


## Consulta de metadatos desde índices locales — 02-01-2027

Se añadió `uma_package_metadata.py` y la API local `GET /api/packages/metadata?manager=...&package=...&detail=0|1`.

- Adaptadores de consulta local: Termux/pkg y apt mediante `apt-cache`; pacman mediante su base sync local; dnf/yum con consultas de caché (`dnf repoquery --cacheonly` / `yum --cacheonly info`); apk mediante su índice local; zypper con `--no-refresh`.
- No se ejecuta `update`, `refresh`, `upgrade`, descarga ni instalación. Gestores sin un adaptador local verificado responden `unsupported`; no se intenta consultar Internet.
- El identificador de paquete se valida con una expresión conservadora; los argumentos son fijos, `shell=False`, entrada estándar cerrada y timeout máximo de 5 segundos (2.5 por defecto).
- La salida se limita a 48 KiB, 80 líneas y 500 caracteres por línea. El texto del repositorio se trata como dato no confiable.
- Los estados `found`, `not_found`, `unavailable`, `unsupported`, `timeout` y `error` no se confunden entre sí.
- Esta capa consulta texto de metadatos disponible en caché; todavía no normaliza versiones/dependencias en un grafo ni demuestra que los índices estén actualizados. El planificador de instalación sigue permanentemente en dry-run.
- La API requiere que el gestor esté detectado en el host local. La consola conserva la protección loopback/token local ya existente.

 
## Analizador de dependencias local — 02-01-2027

Se integró `uma_package_resolver.py` y su suite `test_uma_package_resolver.py`.

- Normaliza relaciones conocidas de metadatos Debian/APT/Termux y campos de pacman; dnf/zypper se interpretan de forma conservadora y apk devuelve `unsupported` porque su adaptador actual no entrega dependencias estructuradas.
- Distingue dependencias obligatorias, alternativas, restricciones de versión, opcionales y conflictos declarados.
- Recorre el grafo con límites fijos: 16 nodos, 20 consultas y profundidad 6; cada consulta local tiene timeout de 0.8 s.
- Informa dependencias no encontradas, sintaxis no interpretada, ciclos y conflictos declarados que coinciden con nodos del grafo.
- Evalúa restricciones de versión candidatas para Debian y gestores RPM-like con comparadores verificados; descarta alternativas que la caché confirma incompatibles. Las expresiones/gestores no compatibles quedan como desconocidos. Evalúa condiciones Debian de arquitectura exacta y alias conocidos contra la arquitectura del host; excluye alternativas incompatibles. Los comodines de arquitectura no reconocidos y perfiles de compilación se conservan como desconocidos, sin asumir que aplican. La selección no resuelve repositorios/binarios ni optimiza entre alternativas compatibles: elige la primera con metadatos disponibles.
- API local protegida por origen: `POST /api/packages/resolve`; exige gestor detectado. UI integrada en Operations Studio.
- Red deshabilitada, ejecución deshabilitada, solo consulta de caché; no actualiza índices ni instala/elimina.
- CI: Agent Bridge Tests pasó en Python 3.9/3.11/3.14 (run `53239792187`). El build web ya pasó (run `53239398287`). El APK Android se compiló y subió; el smoke test PTY del emulador continúa en ejecución (run `53239792178`). Un run intermedio detectó errores del parser Debian; se corrigieron y la matriz completa pasó después.


## Auditoría de dependencias instaladas — 01-01-2027

Se añadió `uma_package_audit.py`, la suite `test_uma_package_audit.py` y el endpoint local `POST /api/packages/audit`, integrado en Operations Studio.

- Compara los nodos del grafo de metadatos con consultas exactas al gestor instalado en el host.
- Adaptadores de estado: dpkg-query para apt/pkg, pacman -Q, rpm para dnf/yum/zypper, apk info y brew list.
- Clasifica cada dependencia como instalada, ausente o desconocida; no convierte errores/gestores no compatibles en falsos resultados negativos.
- Comprueba también si los paquetes declarados en conflicto aparecen instalados.
- Límites fijos: máximo 32 comprobaciones y timeout de 1 segundo por consulta; argumentos de ejecutable fijos, `shell=False`, sin entrada interactiva.
- La auditoría evalúa las restricciones de versión del grafo contra la versión instalada cuando existe un comparador verificado. Los casos sin versión, formato o comparador compatible se marcan como desconocidos; arquitectura y condiciones de perfil siguen pendientes.
- No consulta red, no refresca índices y no instala, elimina ni actualiza paquetes. El endpoint requiere origen local y gestor detectado.
- La UI presenta instalados, ausentes, desconocidos y conflictos detectados, sin habilitar ejecución.
- La matriz CI incorpora pruebas dedicadas; Agent Bridge run `53243908763`, Operations Studio run `53243531226` y Android run `53243908743` completaron SUCCESS, incluido smoke test PTY en emulador. La prueba física en Samsung sigue pendiente.


## Evaluación de restricciones de versión — matriz Python y web aprobadas; Android en validación

Se añadió `uma_version_constraints.py` para comparar versiones candidatas de metadatos y versiones instaladas frente a restricciones Debian y RPM-like. El resolvedor descarta alternativas cuyo metadato local confirma una versión incompatible. La auditoría instalada devuelve resultados `satisfied`, `unsatisfied`, `missing` o `unknown`.

- Debian: época, versión upstream, revisión y orden de `~`.
- RPM-like: segmentos numéricos/alfa, `~` y `^`; aplicado a pacman/dnf/yum/zypper con cobertura de pruebas, no afirmación de equivalencia perfecta para todos los formatos extendidos.
- apk y gestores sin comparador verificado quedan como `unknown`; no se adivina.
- Sin instalación, red, actualización de caché ni ejecución de paquetes.


## Validación CI de evaluación de restricciones — 01-01-2027

La integración de comparación Debian/RPM-like, selección conservadora de alternativas y auditoría de versiones instaladas quedó validada: Agent Bridge Tests run `53246970412` pasó en Python 3.9/3.11/3.14; Operations Studio Checks run `53246680410` pasó; Android Debug APK run `53246970356` completó compilación, verificación, subida del artefacto y smoke test PTY en emulador. La validación física en Samsung sigue pendiente. Los comparadores RPM-like no se presentan como equivalencia exacta para todos los formatos extendidos y los casos no soportados permanecen desconocidos.


## Condiciones de arquitectura y perfiles — implementación en validación — 02-01-2027

- El parser Debian/APT/Termux reconoce calificadores de arquitectura en dependencias, normaliza alias comunes (x86_64/amd64, aarch64/arm64, i686/i386) y omite dependencias explícitamente excluidas para el host.
- El resolvedor contrasta la arquitectura declarada por cada candidato con la arquitectura anfitriona y descarta candidatos incompatibles.
- Las condiciones de perfil de compilación Debian se conservan y reportan como desconocidas porque UMA está evaluando dependencias de runtime, no ejecutando un entorno de construcción Debian. Los patrones de arquitectura no reconocidos también quedan desconocidos.
- Operations Studio muestra estado de versión, arquitectura y perfil por relación.
- Sin red, refresco de índices ni operaciones mutantes. La validación del repositorio y la instalación real siguen fuera de alcance.
- Pruebas nuevas cubren alias de arquitectura, exclusión por arquitectura, perfiles desconocidos y selección de alternativa compatible.
- Estado: pendiente de matriz Python, build web y APK/smoke PTY; el indicador no aumenta hasta que CI termine.


## Evaluación de arquitectura y perfiles — validada en CI — 01-01-2027

- Commit validado: `350e42ff1c1af1b2ce07817494e77905006e97bb`.
- Agent Bridge Tests run `53254775572`: **SUCCESS** en Python 3.9, 3.11 y 3.14.
- Android Debug APK run `53254775577`: **SUCCESS**; build de Operations Studio para Android, APK, verificación, subida del artefacto y paso **Smoke-test native PTY on Android emulator** completados.
- Se verificaron calificadores Debian de arquitectura, alias conocidos, exclusiones por arquitectura y preservación conservadora de perfiles de compilación desconocidos.
- No hubo un workflow separado Operations Studio Checks para este commit porque el cambio validado fue únicamente del resolvedor; el build Android compiló Operations Studio en el mismo commit. La última validación web independiente disponible corresponde a una revisión anterior.
- La validación física en Samsung sigue pendiente. La ejecución de paquetes continúa deshabilitada y el planificador permanece en dry-run.
