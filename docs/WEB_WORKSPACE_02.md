# UMA Web Workspace — consola local conectada

## Objetivo

La consola web es una superficie de administración local de UMA, no una maqueta de datos en vivo ni un panel alojado en la nube. Se sirve en el dispositivo y consulta la API local same-origin.

## Módulos actuales

- **Resumen:** salud separada de la interfaz, API local y Agent Bridge.
- **Espacio de código:** explorador de proyectos registrados y lectura de archivos permitidos. Sigue siendo de solo lectura.
- **Terminal:** sesiones PTY locales reales para el operador, con entrada/salida, pestañas y control de sesiones.
- **Proyectos:** consulta de proyectos registrados por el operador.
- **Agentes:** catálogo de perfiles/adaptadores y capacidades declaradas; detectar un ejecutable no significa que exista sesión autenticada.
- **Trabajos y actividad:** consulta del motor local cuando Agent Bridge está conectado.
- **Diagnósticos:** captura y lectura de reportes locales.
- **Git:** consulta de estado, ramas, historial y diffs; las operaciones mutables siguen en CLI y requieren confirmación.
- **Seguridad:** límites, aprobaciones, advertencias y estado real de componentes.

## Ejecución

Desde la raíz del repositorio:

\`\`\`bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
\`\`\`

La vista de desarrollo se abre en \`http://127.0.0.1:5173\` y la API local en \`http://127.0.0.1:4174\`. No necesita Vercel. GitHub solo sirve como repositorio/CI.

## Límites

- Agent Bridge es opcional para usar la terminal PTY local; las vistas de agentes/trabajos necesitan que esté activo.
- La consola no presenta datos de demostración como si fueran telemetría real.
- El workspace no permite guardar, crear ni borrar archivos.
- La terminal corre con los permisos del proceso UMA; no es un sandbox.
- El relay remoto no está desplegado ni debe exponerse.
- La integración operativa de ChatGPT está pendiente.
- El diseño visual actual es provisional. El rediseño final se hará después de que el usuario pruebe la consola en Android y aporte/defina el logo.
- La aplicación Android nativa y el APK todavía no existen.

## Validación

Build TypeScript/Vite y CI aprobadas. La revisión manual en Android/Termux/Brave sigue pendiente antes de declarar aceptada la superficie.
