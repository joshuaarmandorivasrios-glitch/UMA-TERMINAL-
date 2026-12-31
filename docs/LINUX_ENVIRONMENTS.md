# Entornos Linux adicionales en Android

UMA puede abrir un entorno Linux rootless en Termux mediante PRoot-Distro. Este mecanismo instala una distribución de usuario (por ejemplo Debian o Ubuntu) dentro del almacenamiento de Termux y no requiere root de Android ni un daemon Docker.

## Instalación voluntaria

Primero instala el gestor desde los repositorios de Termux:

```bash
bash uma.sh packages install proot-distro --yes
```

Después puedes consultar imágenes, instalar Debian y entrar:

```bash
bash uma.sh linux search debian
bash uma.sh linux install debian --yes
bash uma.sh linux list
bash uma.sh linux login debian
```

Dentro de Debian puedes usar sus propios comandos y paquetes:

```bash
apt update
apt install python3 python3-pip git nodejs npm build-essential
```

Para ejecutar un comando sin abrir una sesión interactiva:

```bash
bash uma.sh linux run debian -- uname -a
bash uma.sh linux run debian -- python3 --version
```

## Límites

- El entorno es opcional y no se instala automáticamente. Requiere espacio de almacenamiento, descarga de imágenes y conexión.
- PRoot simula un entorno de usuario Linux; no proporciona un kernel Linux independiente, root real de Android, systemd funcional universal, módulos del kernel ni acceso irrestricto al hardware.
- El rendimiento y la compatibilidad dependen de la arquitectura del teléfono y de las imágenes disponibles.
- Los archivos del entorno ocupan almacenamiento adicional. No lo instales hasta revisar el espacio libre.
- No es Docker ni una máquina virtual. No garantiza que todo binario o comando Linux funcione en Android.
- UMA no borra ni reinicia distribuciones sin confirmación explícita.

La documentación y el proyecto oficial de PRoot-Distro describen sus capacidades y límites: https://github.com/termux/proot-distro
