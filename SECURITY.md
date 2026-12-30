# Modelo de seguridad de UMA

## Límites de confianza
- La consola web y Agent Bridge están restringidos a loopback. Agent Bridge rechaza cualquier bind distinto de 127.0.0.1.
- El token Bearer del agente y el token de aprobación humana son credenciales distintas. El adaptador MCP solo recibe el token del agente.
- Los archivos de credenciales del bridge se guardan con permisos privados; el bridge no debe imprimir sus valores en logs.
- Las operaciones sensibles del runtime (escritura, creación, borrado y ejecución) requieren aprobación humana de un solo uso, ligada al trabajo, proyecto, índice y huella del paso; caduca a los cinco minutos.
- El scheduler crea automatizaciones desactivadas y usa el mismo motor de trabajos/aprobación.

## Protecciones implementadas
- Validación de rutas dentro de la raíz del proyecto y rechazo de enlaces simbólicos en componentes existentes.
- Auditoría local encadenada por SHA-256, con verificación antes de añadir nuevos registros.
- Kill switch persistente para bloquear trabajos y solicitar la terminación de procesos activos.
- Límites de cola, concurrencia, tamaño de paso, duración de procesos y salida capturada.
- MCP local por stdio; no expone el token humano ni una terminal interactiva.
- Restauración de respaldos con checksum, extracción en staging, swap del directorio de estado y rechazo de traversal, enlaces y archivos especiales.

## Riesgos y límites que permanecen
- UMA no es un sandbox. Un comando aprobado hereda los permisos del usuario y puede leer otros archivos accesibles para esa cuenta.
- El rechazo de symlinks no elimina todas las carreras TOCTOU ni sustituye un aislamiento del sistema operativo.
- El kill switch termina el proceso administrado, pero no garantiza detener procesos hijos que se separen o escapen de su grupo.
- El registro de auditoría es tamper-evident, no tamper-proof: alguien con control del dispositivo puede reescribirlo.
- El checksum SHA-256 detecta corrupción, pero no autentica el origen si se pueden reemplazar el respaldo y su checksum. Los respaldos no están cifrados. El comando de respaldo exige detener los servicios para evitar capturas inconsistentes.
- Todavía no hay identidad independiente, scopes ni cuotas por agente; los límites son compartidos por instancia/proyecto.
- Los archivos de token del agente y de aprobación deben ser distintos y quedar fuera del proyecto. Los tokens locales no tienen rotación automática ni expiración incorporada en Agent Bridge; deben mantenerse privados y rotarse manualmente cuando se sospeche exposición.
- MCP no ha sido validado con el SDK oficial ni con un cliente real. No hay transporte remoto seguro ni OAuth.
- No se debe exponer Agent Bridge ni la consola a la LAN o Internet. No se ha implementado TLS remoto.

## Archivos heredados
- No usar `originals/uma_puente.py`: contiene un diseño antiguo que coloca la clave en la URL.
- `web/uma.html` es una interfaz heredada y no debe usarse como superficie de autenticación para la arquitectura nueva.
- La consola actual de `apps/web` y el Agent Bridge son los componentes locales activos.
