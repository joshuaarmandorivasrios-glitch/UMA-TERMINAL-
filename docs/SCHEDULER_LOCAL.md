# Automatizaciones locales de UMA

El scheduler del Agent Bridge admite automatizaciones por intervalo. Se crean desactivadas y solo el operador con credencial humana puede crearlas, activarlas, pausarlas o eliminarlas.

- Intervalo permitido: 60 segundos a 30 días.
- Máximo: 50 automatizaciones.
- Cada ejecución se convierte en un trabajo normal de AgentRuntime.
- Escrituras, borrados, directorios y ejecución siguen esperando aprobación humana.
- El scheduler reclama el intervalo y guarda el estado antes de despachar. Si el proceso cae en esa ventana, puede omitirse una ejecución; se prioriza no duplicar acciones.
- No hay cron, webhooks, disparadores remotos ni ejecución autónoma sin aprobación en esta versión.
- El scheduler se inicia con Agent Bridge y solo funciona mientras el puente está encendido.

Los endpoints de administración requieren Authorization Bearer del agente más X-UMA-Approval del operador. El token humano debe usarse únicamente desde CLI local.
