# Política de compatibilidad de gestores de paquetes

UMA evalúa primero el sistema operativo y la arquitectura antes de presentar un gestor como candidato. Esta consulta es local y de solo lectura.

## Alcance de la evaluación

- Termux `pkg`: solo se marca compatible cuando el runtime se identifica como Android/Termux.
- `apt`, `dnf`, `yum`, `pacman`, `zypper`, `apk`: se evalúan para hosts Linux.
- `winget`, Chocolatey y Scoop: se evalúan para Windows.
- Homebrew: se evalúa para Linux y macOS.
- Se normalizan alias de arquitectura comunes (`AMD64`, `x64`, `arm64`, etc.). Una arquitectura desconocida exige revisión manual.

## Lo que NO significa compatible

Una evaluación positiva solo indica que el gestor corresponde al host y que la arquitectura pertenece al conjunto conocido por UMA. No confirma que un paquete concreto exista en los repositorios, que tenga una versión segura, que sea compatible con Android/Bionic ni que no requiera privilegios adicionales.

La API de política no ejecuta búsquedas, instalaciones, actualizaciones ni eliminaciones. La verificación de repositorio y las comprobaciones previas/posteriores de transacciones siguen siendo pasos separados; ninguna modificación se inicia sin autorización explícita del operador.

## Planes de operaciones de paquetes (solo vista previa)

La capa `uma_package_plan.py` construye planes locales para instalar o quitar un único paquete:

- exige un gestor presente en el host, incluido en el catálogo fijo y compatible con el sistema/arquitectura;
- valida identificadores conservadores de paquetes para impedir opciones, rutas y caracteres de control;
- construye argumentos desde las plantillas del adaptador, sin `shell=True`;
- comprueba que el ejecutable siga disponible;
- calcula un fingerprint SHA-256 estable para identificar el plan;
- expone estado de preflight, comando propuesto, requisitos de revisión y límites de rollback.

La ruta `POST /api/packages/plan` exige origen local permitido y solo devuelve una vista previa. El panel Herramientas permite seleccionar gestor, acción y paquete y muestra el plan.

**Límites de esta versión:** no consulta repositorios, no descarga metadatos, no ejecuta operaciones, no guarda una aprobación y no ofrece rollback automático. `execution_enabled` permanece siempre en `false`; la aprobación del plan no está conectada a un ejecutor. Un plan en estado `review_required` no es una autorización para instalar.
