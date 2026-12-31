# UMA Local Console API v1

## Objetivo

\`uma_console.py\` sirve el build de \`apps/web\` en loopback y ofrece una API same-origin de solo lectura para consultar el Agent Bridge local. No es un relay cloud ni un conector de ChatGPT.

## Arranque en Termux

Desde la raíz del repositorio:

\`\`\`bash
cd apps/web
npm install
npm run build
cd ../..

# Inicia el puente local para este repositorio.
bash uma.sh agent-start "$PWD" 8766

# En otra sesión de Termux, inicia la consola web.
bash uma.sh console
\`\`\`

Abre \`http://127.0.0.1:4174\` en el navegador del mismo dispositivo. Para detener el Agent Bridge: \`bash uma.sh agent-stop\`. La consola se detiene con Ctrl+C en la sesión donde se inició.

El puente crea o reutiliza credenciales privadas en \`~/.uma/agent.token\` y \`~/.uma/agent-approval.token\`. La consola solo lee la primera y nunca transmite ninguna credencial al navegador.

## Endpoints

| Ruta | Método | Uso |
|---|---|---|
| \`/api/status\` | GET | Estado mínimo del Agent Bridge |
| \`/api/jobs?limit=12\` | GET | Resumen de trabajos, sin pasos, resultados ni stdout |
| \`/api/events?after=0&limit=30\` | GET | Eventos minimizados, sin texto libre ni resultados |
| \`/api/terminal/sessions\` | POST | Crear una sesión PTY local |
| \`/api/terminal/input\` | POST | Enviar entrada a una sesión local |
| \`/api/terminal/resize\` | POST | Ajustar filas/columnas PTY |
| \`/api/terminal/read\` | GET | Leer salida acotada por cursor |
| \`/api/terminal/stop\` | POST | Detener una sesión |
| \`/api/terminal/rename\` | POST | Renombrar una sesión |
| \`/api/terminal/close\` | POST | Detener y conservar el registro histórico |
| \`/api/terminal/delete\` | POST | Detener y borrar definitivamente el registro histórico |
| \`/api/*\` | Otros POST/PUT/DELETE | Rechazado; no hay aprobación ni ejecución remota del Agent Runtime |

El explorador del navegador puede listar y leer archivos de texto pequeños del proyecto autorizado. La terminal PTY es una función local del operador que ejecuta dentro del dispositivo con los permisos del proceso UMA; no es una herramienta remota de aprobación del Agent Runtime. El borrado de una sesión detiene sus procesos y elimina su entrada del historial, pero no borra archivos del proyecto. Las aprobaciones continúan en \`agentctl.py\` desde Termux, con la credencial humana separada.

## Límites y seguridad

- La consola solo escucha en \`127.0.0.1\` o \`::1\`; no admite bind público.
- El destino del Agent Bridge debe ser HTTP loopback. No funciona como proxy a hosts arbitrarios.
- Las peticiones del navegador se limitan por \`Host\` y \`Origin\`; no se habilita CORS.
- La API de estado/trabajos/eventos minimiza los campos. El explorador tiene dos rutas explícitas de solo lectura para el proyecto autorizado; no devuelve secretos, archivos binarios, enlaces simbólicos ni archivos mayores de 256 KiB.
- Los listados de directorios están deshabilitados; las rutas estáticas se resuelven dentro de \`apps/web/dist\`.
- Se añaden CSP, \`X-Frame-Options\`, \`X-Content-Type-Options\`, \`Referrer-Policy\` y \`Cache-Control: no-store\` para API.
- El explorador ahora lista carpetas y lee archivos de texto pequeños del proyecto autorizado. No permite escribir, renombrar, borrar, ejecutar ni navegar fuera de la raíz.
- El Agent Bridge no es un sandbox. Los comandos aprobados siguen ejecutándose con los permisos del usuario. No expongas el puerto ni uses datos sensibles en un proyecto de prueba.

## Validación

Ejecuta \`python test_uma_console.py\` y después \`bash uma.sh test\`. CI ejecuta la prueba de consola en Python 3.9, 3.11 y 3.14. La prueba local en Android/Termux sigue siendo obligatoria antes de considerar el bloque validado en el dispositivo.


## Política del explorador real v1

- El Agent Runtime valida cada ruta contra la raíz del proyecto y rechaza rutas protegidas como `.git`, `.env`, `.ssh`, `.aws` y nombres de credenciales/llaves.
- Los listados no siguen enlaces simbólicos y se limitan a 300 elementos por carpeta.
- La lectura se limita a archivos regulares UTF-8 de hasta 256 KiB. El tamaño se verifica antes de leer y la lectura queda acotada; en POSIX la apertura evita seguir enlaces simbólicos en cada componente. Los binarios, rutas externas, bytes NUL y rutas con separadores no válidos se rechazan.
- La consola no conserva ni publica el token del agente al navegador. La lectura pasa por la API same-origin y el puente local autenticado.
- Este modo sigue siendo de solo lectura. Guardado, terminal, PTY y operaciones Git desde el navegador no están habilitados.


## Protección de registros locales

El registro de proyectos y el historial de terminal se guardan fuera de los espacios de trabajo, con permisos privados. La carga rechaza enlaces simbólicos, destinos que no sean archivos regulares, archivos mayores de 1 MiB y estructuras JSON inválidas. Ante corrupción, UMA falla de forma cerrada y conserva el archivo original para recuperación manual; no lo sustituye silenciosamente por un registro vacío. Las escrituras usan archivos temporales exclusivos y reemplazo atómico.
