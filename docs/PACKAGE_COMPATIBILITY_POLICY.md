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
