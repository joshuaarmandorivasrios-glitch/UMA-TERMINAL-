# UMA — Arquitectura híbrida

## Objetivo
UMA será un producto independiente con un núcleo de ejecución común y tres superficies: web, Android y escritorio. Termux se conserva como entorno temporal de desarrollo y validación en el teléfono; no será un requisito para el usuario final de UMA.

## Capas
1. **UMA Core (local):** procesos, PTY/terminal, sistema de archivos, proyectos, Git, permisos, aprobaciones, auditoría, agentes y trabajos. Se ejecuta en el dispositivo anfitrión.
2. **Web Console:** panel de administración y observabilidad. Vercel sirve la interfaz y APIs de control ligeras; no aloja ni simula una shell con acceso al teléfono.
3. **Android:** aplicación instalable que empaqueta la interfaz y se comunica con el núcleo Android mediante una capa nativa. Debe respetar el modelo de permisos de Android.
4. **Desktop:** mismo contrato de servicios y experiencia adaptable para Linux/Windows; empaquetado y compatibilidad se validarán por plataforma.
5. **ChatGPT Companion:** integración opcional. UMA debe funcionar sin ChatGPT. El adaptador traduce las operaciones autorizadas a la API pública de UMA; nunca entrega credenciales humanas al modelo.

## Plano de control y plano de ejecución
- **Plano de ejecución:** permanece en el equipo del usuario. Los comandos no se ejecutan en Vercel ni en GitHub Actions.
- **Plano de control:** la web puede mostrar estado, trabajos y eventos mediante un relay autenticado.
- Los nodos UMA inician conexiones salientes autenticadas al relay; no se exponen puertos locales directamente a Internet.
- El relay almacena solo el mínimo estado operativo necesario, con retención limitada y separación por usuario/dispositivo/proyecto.
- El modo desconectado debe seguir permitiendo trabajar localmente.

## Actualización de datos
La primera vista web usa datos de demostración claramente etiquetados. La conexión real se añadirá detrás de una interfaz de transporte versionada (HTTPS polling/event stream primero; streaming persistente cuando sea apropiado). Nunca se presentarán datos simulados como datos en vivo.

## Seguridad obligatoria
- Identidad por usuario, dispositivo y proyecto.
- Credenciales separadas para agente, operador humano y relay.
- Aprobaciones ligadas al hash de la operación exacta, al proyecto y al dispositivo.
- Lista de capacidades permitidas, límites de recursos, caducidad, revocación y kill switch.
- Secretos fuera del frontend, logs y repositorio.
- Sin CORS abierto, sin tokens en URL y sin endpoints de ejecución anónimos.
- La terminal y los procesos requieren aislamiento adicional antes de considerarse seguros para equipos multiusuario. La aprobación no convierte por sí sola un proceso en sandbox.
- Auditoría de cambios y respaldos recuperables.

## ChatGPT
La capa de integración será un complemento opcional de ChatGPT que invoca acciones acotadas del backend UMA. El motor y API REST de UMA no dependerán de un protocolo de agente concreto. La integración nativa de ChatGPT deberá usar un mecanismo oficialmente admitido en la fecha de publicación; no se asumirá que las antiguas GPT Actions siguen disponibles. Las operaciones de escritura, borrado, Git push y ejecución siempre requerirán aprobación humana explícita.

## Despliegue web
- Vercel Hobby se usa inicialmente para el frontend y funciones ligeras dentro de sus límites.
- Vercel no es el host de una terminal remota persistente ni de procesos de larga duración.
- No desplegar credenciales, tokens locales ni permisos de ejecución en cliente.
- Los despliegues de rama son previews; producción queda reservada hasta completar pruebas de seguridad y conectividad real.

## Plataformas
- **Etapa web:** consola responsive y contratos de API, inicialmente con datos demo.
- **Etapa Android:** app nativa/híbrida, puente local al core y almacenamiento seguro de credenciales.
- **Etapa desktop:** empaquetado de la misma interfaz y core portable, con adaptadores de sistema operativo.
- **Compatibilidad real:** cada plataforma requiere pruebas; no se declarará soporte por compartir código.

## Estado inicial
La rama parte de `feat/uma-agent-workspace-v4`. La implementación v4 es experimental y aún no acredita ejecución segura multiusuario, PTY, Android, Windows ni conexión directa a ChatGPT. No se mezcla con NOVA ni se modifica su repositorio.
