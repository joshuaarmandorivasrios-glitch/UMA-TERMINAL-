# UMA Web Workspace — consola local conectada

## Objetivo

La consola web es una superficie de administración local de UMA, no una maqueta de datos en vivo ni un panel alojado en la nube. Se sirve en el dispositivo y consulta la API local same-origin.

## Módulos actuales

- **Resumen:** salud separada de la interfaz, API local y Agent Bridge.
- **Workspace:** explorador de proyectos registrados, filtro por nombre, búsqueda recursiva de texto UTF-8 con límites de recorrido/tamaño y editor de archivos permitidos.
- **Edición protegida:** compara el contenido original y la propuesta; al solicitar guardado envía el SHA-256 leído inicialmente para detectar cambios concurrentes. La API solo crea un trabajo en Agent Bridge; la escritura queda pendiente de aprobación local desde Termux. La interfaz no afirma que el archivo se guardó hasta que se apruebe y ejecute el trabajo.
- **Terminal:** sesiones PTY locales reales para el operador, con entrada/salida, pestañas y control de sesiones.
- **Proyectos:** consulta y selección de proyectos registrados por el operador. El alta y la baja siguen reservadas al CLI local.
- **Agentes:** catálogo de perfiles/adaptadores y capacidades declaradas; detectar un ejecutable no significa que exista sesión autenticada.
- **Trabajos y actividad:** consulta del motor local cuando Agent Bridge está conectado.
- **Diagnósticos:** captura y lectura de reportes locales.
- **Git:** consulta de estado, ramas, historial y diffs; las operaciones mutables siguen en CLI y requieren confirmación.
- **Seguridad:** límites, aprobaciones, advertencias y estado real de componentes.

## Ejecución

Desde la raíz del repositorio:

```bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
```

La vista de desarrollo se abre en `http://127.0.0.1:5173` y la API local en `http://127.0.0.1:4174`. No necesita Vercel. GitHub solo sirve como repositorio/CI.

## Límites y garantías

- Agent Bridge es opcional para usar la terminal PTY local; las vistas de agentes/trabajos y el guardado del Workspace necesitan que esté activo.
- La consola no presenta datos de demostración como si fueran telemetría real.
- El editor y la búsqueda solo trabajan con archivos UTF-8 permitidos de hasta 256 KiB; excluyen secretos, carpetas protegidas, enlaces simbólicos y binarios. La búsqueda limita directorios, archivos, bytes leídos y resultados.
- La solicitud de guardado verifica el SHA-256 actual y rechaza el guardado si el archivo cambió desde su lectura.
- El navegador no aprueba ni ejecuta la escritura: la aprobación humana se realiza desde Termux. No hay creación ni borrado de archivos desde el editor.
- La terminal corre con los permisos del proceso UMA; no es un sandbox.
- El relay remoto no está desplegado ni debe exponerse.
- La integración operativa de ChatGPT está pendiente.
- El diseño visual actual es provisional. El rediseño final se hará después de que el usuario pruebe la consola en Android y aporte/defina el logo.

## Validación

El flujo de edición necesita pasar el build de GitHub Actions y pruebas manuales en Android/Brave. No declarar el Workspace aceptado hasta comprobar apertura, edición, conflicto SHA, solicitud de aprobación y resultado real del guardado.
