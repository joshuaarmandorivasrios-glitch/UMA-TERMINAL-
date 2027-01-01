# UMA Workspace — creación controlada de elementos

La consola local incorpora el endpoint `POST /api/workspace/create` para solicitar la creación de archivos y carpetas dentro del proyecto actualmente autorizado.

## Solicitud

El navegador envía un objeto JSON con:
- `project_id`: ID del proyecto registrado.
- `parent`: carpeta existente relativa a la raíz (por defecto `.`).
- `name`: nombre de un solo componente; no acepta rutas, nombres ocultos ni nombres de credenciales/claves protegidas.
- `kind`: `file` o `directory`.
- `text`: contenido UTF-8 opcional para archivos, limitado a 256 KiB. Las carpetas no admiten contenido.

## Controles

- Solo loopback y origen local exacto para las operaciones POST.
- El proyecto debe coincidir con la huella de raíz del Agent Bridge activo.
- La carpeta padre debe existir y ser accesible por el Workspace.
- Los elementos visibles existentes provocan conflicto HTTP 409.
- La consola no crea ni escribe directamente: envía un trabajo al Agent Bridge.
- Crear un archivo usa `write` con `expected_sha256` vacío, por lo que el motor rechazará una colisión que aparezca antes de ejecutar la aprobación.
- Crear una carpeta usa el paso `mkdir`; la operación se mantiene dentro de la raíz autorizada y se aprueba desde el CLI local.
- El navegador nunca recibe el token de aprobación ni endpoints para aprobar trabajos.

## Uso en la consola

En Workspace, escribe el nombre y selecciona **Solicitar archivo** o **Solicitar carpeta**. La solicitud aparecerá en Trabajos. Debe aprobarse desde Termux antes de aplicarse. Después de aprobar, pulsa Actualizar para ver el elemento.

## Límites actuales

- No hay creación recursiva de carpetas padre desde la consola.
- No se permite crear archivos ocultos ni nombres de claves/credenciales.
- No se permite sobrescribir desde el flujo de creación.
- La creación web no reemplaza el CLI ni concede al navegador permisos de ejecución.
