# Diagnósticos generales de los bloques 7–10

Fecha de revisión: 30-12-2026  
Rama: `feat/uma-real-workspace-v1`  
Alcance: revisión estática del código y contratos guardados en GitHub. No sustituye la ejecución de CI ni las pruebas locales en Termux/Android.

## Diagnóstico 1 — seguridad y límites de confianza

### Controles presentes en la rama
- Agent Bridge rechaza binds distintos de `127.0.0.1`.
- El token del agente y el token humano son distintos; los archivos se guardan con permisos privados y no se imprimen en los logs.
- Los archivos de credenciales deben quedar fuera de la raíz del proyecto y no pueden compartir la misma ruta.
- Las aprobaciones son de un solo uso, ligadas al trabajo, proyecto, índice y huella exacta; caducan a los cinco minutos.
- El runtime valida los pasos y las rutas, rechaza enlaces simbólicos en los componentes existentes y limita tamaño y cantidad de trabajos.
- Los procesos aprobados usan grupos POSIX para facilitar cancelación y limpieza de procesos hijos normales.
- La auditoría SHA-256 detecta alteraciones; el kill switch bloquea nuevas tareas y solicita cancelar las activas.
- Los archivos de estado tienen límites de tamaño, resultados compactados e historial de logs acotado.
- La restauración rechaza rutas de escape, enlaces, archivos especiales, checksum enlazado y destino raíz; el backup requiere detener los servicios.

### Riesgos residuales explícitos
- UMA no es un sandbox: los comandos aprobados conservan los permisos del usuario.
- La validación de rutas no elimina todas las carreras TOCTOU; un proceso hijo que cree una nueva sesión puede escapar de la gestión normal del grupo.
- No hay identidad criptográfica, scopes ni cuotas independientes por agente. Los límites siguen siendo compartidos por instancia/proyecto.
- Los tokens locales no tienen expiración ni rotación automática.
- La auditoría tiene un límite de tamaño y falla de forma cerrada; todavía no hay una rotación/archivo de auditoría autenticado.
- Los respaldos no están cifrados ni firmados. SHA-256 comprueba integridad respecto al sidecar, no la autenticidad del origen.
- No hay transporte remoto seguro. No se debe exponer el Agent Bridge ni crear túneles públicos.

### Resultado
Los límites críticos de exposición local y separación de credenciales están reforzados. La seguridad sigue dependiendo del usuario local y del sistema operativo; no se declara aislamiento fuerte ni multiusuario.

## Diagnóstico 2 — arquitectura, recuperación e integración

### Controles presentes en la rama
- Los trabajos que quedan `queued` o `running` al reiniciar se marcan como fallidos y no se reproducen automáticamente.
- Las aprobaciones anteriores se eliminan al recuperar o reanudar un trabajo.
- El scheduler crea automatizaciones desactivadas, reclama los intervalos antes del despacho y prefiere omitir una ejecución a duplicarla tras un crash.
- El scheduler valida registros, limita tamaño y revierte cambios en memoria si falla la persistencia en altas, activaciones o eliminaciones.
- El MCP actual es un adaptador stdio local con catálogo acotado; no recibe el token humano.
- La consola web sigue siendo una superficie de lectura; las operaciones sensibles pasan por CLI/Agent Bridge y aprobación local.
- El contrato de plataforma identifica POSIX PTY como backend activo y Windows ConPTY como pendiente.

### Límites de arquitectura
- El scheduler usa intervalos fijos; no implementa cron, zonas horarias, DST, condiciones, reintentos ni idempotencia durable completa.
- El despacho es conservador: puede omitirse un intervalo si el proceso cae después de reclamarlo y antes de enviar el trabajo.
- MCP aún no se ha validado con SDK oficial ni con cliente real.
- El cambio de proyecto en el explorador no cambia la raíz autorizada del Agent Bridge ya iniciado.
- Windows ConPTY, aplicación Android nativa y empaquetado desktop no están implementados.
- ChatGPT y otros agentes externos no están conectados al teléfono.

### Resultado
La arquitectura local está delimitada y sus capacidades se describen sin prometer funciones ausentes. Los bloques 7–10 pueden considerarse implementados en su base local, pero no cerrados como entrega validada hasta superar CI y la prueba en Termux/Brave.

## Puertas de cierre pendientes

1. CI del commit final en GitHub Actions: compilación, matriz Python y todos los tests.
2. Sincronización de la rama en Termux y ejecución completa de `bash uma.sh test`.
3. Validación manual en Brave: terminal, proyectos, Git de solo lectura, cola, aprobaciones, kill switch, auditoría, MCP stdio, scheduler y backup/restore en una carpeta de prueba.
4. Revisión de cualquier fallo y segundo pase de pruebas.
5. Solo después, decidir con autorización explícita si se instala un cliente MCP externo o se diseña un relay HTTPS.

No hacer merge a `main`, despliegues ni conexiones externas como parte de estos diagnósticos.
