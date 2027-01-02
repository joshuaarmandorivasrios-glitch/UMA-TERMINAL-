# UMA Local Console API v1

## Arquitectura local

Operations Studio se sirve mediante Vite en `127.0.0.1:5173` durante el desarrollo y reenvía las rutas `/api` a la API local `127.0.0.1:4174`. El servidor Python sigue sirviendo `web/console` como fallback mínimo cuando se ejecuta directamente. No es un relay cloud ni un conector de ChatGPT.

## Arranque en Termux

```bash
bash uma-web.sh install
bash uma-web.sh build
bash uma-web.sh dev
```

Abre Brave en `http://127.0.0.1:5173`. Para detener Vite, pulsa Ctrl+C. Después detén la API con `bash uma-web.sh stop-api`.

Agent Bridge es independiente. Si se necesitan agentes y trabajos, inícialo desde Termux con `bash uma.sh agent-start RUTA_DEL_PROYECTO`. Sin el puente, la terminal PTY local y los diagnósticos siguen disponibles; las vistas dependientes del motor muestran el estado desconectado real.

## Endpoints

| Ruta | Método | Uso |
|---|---|---|
| `/api/status` | GET | Salud mínima de Agent Bridge |
| `/api/tools` | GET | Inventario local versionado y estado de perfiles; solo lectura |
| `/api/packages/metadata?manager=...&package=...&detail=0|1` | GET | Consulta acotada de metadatos desde índices locales existentes; sin refresh ni red |
| `/api/packages/resolve` | POST | Grafo local de dependencias; exige origen local y gestor detectado; sin instalaciones ni red |
| `/api/packages/audit` | POST | Compara el grafo con el estado instalado y conflictos declarados; solo consultas locales |
| `/api/packages/plan` | POST | Vista previa dry-run de una operación; ejecución deshabilitada |
| `/api/jobs?limit=12` | GET | Resumen de trabajos |
| `/api/queue` | GET | Contadores y límites de cola |
| `/api/events?after=0&limit=30` | GET | Eventos minimizados |
| `/api/agents` | GET | Catálogo de agentes y adaptadores |
| `/api/projects` | GET | Proyectos registrados |
| `/api/workspace/list` | GET | Lista segura de archivos del proyecto |
| `/api/workspace/read` | GET | Lee texto permitido del proyecto |
| `/api/workspace/write` | POST | Crea un trabajo de escritura pendiente de aprobación humana |
| `/api/diagnostics` | GET | Diagnósticos locales |
| `/api/diagnostics/report` | POST | Guarda un reporte local |
| `/api/terminal/sessions` | GET/POST | Lista o crea una sesión PTY |
| `/api/terminal/input` | POST | Envía entrada a PTY |
| `/api/terminal/resize` | POST | Ajusta filas/columnas |
| `/api/terminal/read` | GET | Lee salida acotada por cursor |
| `/api/terminal/stop` | POST | Detiene una sesión |
| `/api/terminal/rename` | POST | Renombra una sesión |
| `/api/terminal/close` | POST | Detiene y conserva historial |
| `/api/terminal/delete` | POST | Detiene y elimina registro histórico |
| `/api/git/*` | GET | Consultas Git de solo lectura |

Las aprobaciones del Agent Runtime permanecen en el CLI local; el token humano no se entrega al navegador.

## Seguridad y límites

- Vite y la API escuchan solo en loopback; no admiten bind público.
- Host/Origin se validan en la API; no hay CORS ni destinos arbitrarios.
- Los proyectos se registran desde el CLI local.
- El workspace web lista y lee texto pequeño. Puede solicitar una escritura como trabajo pendiente: verifica que el Agent Bridge use la misma raíz del proyecto, compara SHA-256 y exige aprobación humana local antes de modificar el archivo. El navegador nunca recibe el token de aprobación.
- La terminal PTY ejecuta con los permisos del usuario local; no es un sandbox.
- La API aplica límites, redacción de diagnósticos y cabeceras de seguridad.
- No expongas los puertos a LAN, Internet, túneles ni proxies públicos.
- La compatibilidad de Vite/esbuild con Android/Bionic debe comprobarse en Termux y no se deduce de una build Linux.

## Validación

CI debe compilar TypeScript/Vite y ejecutar pruebas de consola, terminal, runtime, proyectos, auditoría, respaldos, relay y scheduler. La validación manual en Android/Termux/Brave sigue siendo obligatoria.


### Análisis de dependencias de paquetes

`POST /api/packages/resolve` recibe `{"manager":"apt","package":"python3"}`. El resolvedor solo consulta metadatos locales, con topes fijos de nodos, consultas y profundidad. Devuelve nodos, relaciones, pendientes, ciclos y conflictos declarados. Evalúa restricciones de versión compatibles contra la versión candidata de la caché; los formatos no compatibles quedan desconocidos. No confirma el estado instalado. El endpoint exige Origin loopback válido y un gestor detectado. Su salida es informativa; no se conecta a ningún ejecutor.


### Auditoría de dependencias instaladas

`POST /api/packages/audit` recibe `{"manager":"apt","package":"python3"}`. Primero construye el grafo desde metadatos locales y después consulta el estado exacto de los nodos mediante el gestor del host. Devuelve dependencias instaladas, ausentes o desconocidas y conflictos declarados que también estén instalados. Está limitado a 32 consultas y 1 segundo por consulta; no evalúa restricciones de versión, no accede a la red y no modifica el sistema.
