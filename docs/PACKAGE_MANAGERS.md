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
