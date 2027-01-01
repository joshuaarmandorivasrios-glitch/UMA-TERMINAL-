# UMA — Indicador acumulado de progreso

**Rama:** `feat/uma-complete-dev-terminal-v1`  
**Corte:** 2027-01-01  
**Indicador:** cobertura de hitos de la hoja de ruta; no equivale a porcentaje de calidad, aceptación final ni disponibilidad comercial.

## Método fijo

- Los diez bloques del roadmap tienen el mismo peso: 10% cada uno.
- Cada bloque recibe una estimación de cobertura de 0 a 100 según funciones implementadas, integración entre componentes, pruebas/documentación y aceptación en su plataforma objetivo.
- El promedio simple de los diez bloques produce el indicador global.
- No se sube la cifra por commits, líneas de código o funciones solo planificadas. Un incremento exige un hito integrado que pase sus pruebas.
- Agent Bridge Tests #612 y Operations Studio Checks #355 pasaron. La aceptación física en Samsung y las plataformas no probadas mantienen el bloque parcialmente abierto.
- La meta no es forzar números: si un bloque no aporta un hito verificable, no se etiqueta como bloque integrado.

## Estado de cobertura por bloque

| Bloque | Cobertura | Evidencia y límites principales |
|---|---:|---|
| 1. Terminal inmersiva | 80% | PTY POSIX, UI xterm, controles y backend Android; falta validación física completa. |
| 2. Gestor de sesiones | 75% | Sesiones múltiples, metadatos seguros, estados y pruebas; falta aceptación en Samsung. |
| 3. Workspace | 70% | Proyectos, explorador/editor, guardado aprobado, historial y recuperación; no es snapshot completo. |
| 4. Git/GitHub | 55% | Estado/diff/historial web y operaciones CLI protegidas; integración web mutante y validación de dispositivo pendientes. |
| 5. Agentes | 45% | Registro y adaptadores separados; autenticación/sesiones reales con proveedores aún no cerradas. |
| 6. Motor de trabajos | 65% | Cola, límites, aprobaciones, cancelación/reanudación y eventos; falta validación física integrada. |
| 7. Seguridad y backups | 60% | Auditoría, backups verificables, restauración aprobada, salud de almacenamiento, bloqueo portable y vista previa de retención; limpieza real sigue deshabilitada. |
| 8. MCP e integraciones | 45% | MCP local y herramientas read-only/propuestas; falta cliente oficial y emparejamiento remoto seguro. |
| 9. Automatizaciones | 45% | Scheduler local y motor de trabajos; falta completar UI, disparadores y notificaciones. |
| 10. Plataforma final | 35% | APK Android preview y runtime empaquetado; falta Samsung físico y escritorio Linux/Windows. |

## Cálculo de este bloque

Antes de esta integración, el bloque 7 se estimaba en 55%; ahora queda en 60% por el bloqueo de historial portable, la vista previa de retención integrada en Runtime/Bridge/Console/MCP/Operations Studio y sus pruebas.

- Antes: (80 + 75 + 70 + 55 + 45 + 65 + 55 + 45 + 45 + 35) / 10 = **57.0%**
- Ahora: (80 + 75 + 70 + 55 + 45 + 65 + 60 + 45 + 45 + 35) / 10 = **57.5%**
- Incremento verificable de este bloque: **+0.5 puntos porcentuales**.

## Puertas pendientes

- APK Android #127: build y upload completados; artefacto de 21,689,196 bytes, SHA-256 `0d56123f75d082a7965bb4f742aba6886439edd195810c58e7b17ac953d16252`. El smoke test PTY del emulador sigue en ejecución.
- Instalación y validación física en Samsung.
- Cierre de las limitaciones de cada bloque antes de declarar UMA terminada.
- La rama `main` permanece intacta; no se ha fusionado ni desplegado una release.
