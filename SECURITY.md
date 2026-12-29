# Seguridad y auditoría

## Corregido frente a 3.0
- `git diff` podía mostrar archivos secretos (`.pem`, `.key`, etc.).
- Las aprobaciones no estaban ligadas al proyecto.
- Los tokens podían ir en la URL; ahora solo `Authorization: Bearer`.
- Tokens con caducidad (90 días, `UMA_TOKEN_DAYS`); `admin.py add` de nuevo los rota.
- Repetir `setup` cambiaba las claves.
- El planificador podía repetir una tarea tras un reinicio.
- Límite de 8 procesos por proyecto, freno a intentos fallidos y cabeceras básicas.

## Riesgos que siguen
- NO es un sandbox: un programa aprobado, o la terminal del panel, usa todos tus permisos,
  puede leer `~/.uma` y puede escapar de la cancelación creando otra sesión de proceso.
- La clave del panel ejecuta sin aprobación y no caduca (se regenera con `admin.py panel`).
- `web/uma.html` comparte origen con el panel y guarda claves de IA en el navegador.
- `originals/uma_puente.py` usa la clave en la URL: no lo uses.
- Sin TLS propio: escucha solo en 127.0.0.1.
