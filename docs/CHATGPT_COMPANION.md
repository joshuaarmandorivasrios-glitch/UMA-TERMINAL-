# UMA ChatGPT Companion — integración opcional

## Decisión de arquitectura
El núcleo de UMA expondrá una API REST versionada e independiente del proveedor. Esa API será el contrato principal para la web, Android, escritorio y automatizaciones. La integración con ChatGPT será un adaptador pequeño, opcional y reemplazable.

## Estado del ecosistema ChatGPT (2026-12-29)
- La documentación oficial indica que las GPT Actions tradicionales tienen una fecha estándar de retiro del 11 de diciembre de 2026. No conviene basar una integración nueva de largo plazo en esa ruta heredada.
- Las aplicaciones nativas de ChatGPT se construyen actualmente con Apps SDK y Model Context Protocol (MCP).
- Por eso, si queremos que UMA aparezca como aplicación/conector nativo dentro de ChatGPT, el transporte oficialmente documentado hoy utiliza MCP. Eso no obliga a que el motor UMA ni su API principal estén construidos sobre MCP.

## Lo que haremos
1. Mantener la API REST de UMA como interfaz de producto principal.
2. Definir permisos y operaciones pequeñas: consultar estado, listar proyectos autorizados, leer archivos permitidos, proponer cambios y consultar trabajos.
3. Crear un adaptador ChatGPT/App SDK que traduzca las herramientas del complemento a llamadas REST de UMA. MCP, si es necesario para el host ChatGPT, quedará limitado a esa capa adaptadora.
4. Para operaciones de escritura, borrado, ejecución y Git remoto, crear una propuesta y esperar aprobación humana en UMA. El adaptador nunca recibirá el token humano de aprobación.
5. Si el usuario no conecta ChatGPT, UMA seguirá funcionando normalmente.

## Conectividad segura
El dispositivo UMA iniciará una conexión saliente hacia un relay HTTPS autenticado. No se abrirá el puerto local de Termux/Android a Internet. El relay enruta solicitudes autorizadas al nodo que corresponda y no ejecuta comandos por su cuenta. Se requiere emparejamiento del dispositivo, expiración/revocación de credenciales, aislamiento por proyecto y registro de auditoría.

## Límites
- La disponibilidad de Apps SDK / conexiones personalizadas depende de las funciones habilitadas en la cuenta o espacio de trabajo de ChatGPT.
- No se promete conexión directa desde esta conversación hasta que el adaptador se implemente, se publique y se pruebe de extremo a extremo.
- La API REST no debe aceptar comandos arbitrarios sin validación, límites y aprobación.


## Verificación de disponibilidad y forma del complemento (2026-12-30)

La documentación oficial vigente de OpenAI distingue el paquete Plugin de su servidor de herramientas:
- Un Plugin puede incluir Skills, un servidor MCP, ambos y, opcionalmente, recursos de interfaz. Una Skill por sí sola aporta instrucciones y recursos; no crea herramientas operativas ni conexión al dispositivo.
- El complemento privado `UMA Companion 0.1.0` creado hasta ahora es de tipo **Skills only**. Sus manifests y habilidades indican explícitamente que no conecta al Agent Bridge ni ejecuta comandos. Su creación real no debe confundirse con una app conectada.
- Para exponer herramientas que ChatGPT pueda invocar, la arquitectura oficial de Apps/Plugins utiliza un servidor MCP. El usuario puede ver y seleccionar el resultado como un Plugin/app en ChatGPT; MCP es el mecanismo técnico de herramientas, no el producto UMA ni su API central.
- Según la página de ayuda de OpenAI consultada el 2026-12-30, las conexiones personalizadas a servidores MCP están disponibles para planes ChatGPT Business y Enterprise/Edu en ChatGPT web; la misma página indica que no se pueden conectar servidores MCP personalizados desde móvil. No se documenta esa capacidad para el plan Free.
- Por tanto, no se promete que el complemento operativo pueda conectarse desde la cuenta Free ni desde la app Android actual. Antes de desarrollar o desplegar un relay, hay que confirmar acceso real a la pantalla de conexión en ChatGPT web y el plan/capacidad habilitados.
- Secure MCP Tunnel puede conectar un servidor local sin exponerlo públicamente cuando la cuenta/superficie admite esa función. No se debe sustituir por un túnel público improvisado ni abrir el Agent Bridge de Termux a Internet.
- La integración no se considerará lista hasta que el Plugin exponga herramientas reales, la conexión aparezca en ChatGPT, las herramientas de solo lectura funcionen y las pruebas de permisos/aislamiento/errores pasen.

Fuentes oficiales consultadas:
- https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt
- https://developers.openai.com/plugins/concepts/plugins
- https://developers.openai.com/plugins/deploy/connect-chatgpt

## Complemento privado existente: UMA Companion

No se creará un complemento duplicado. El usuario ya creó el complemento personal y privado **UMA Companion**, versión **0.1.0**, ID de Plugin Creator `plugins_6b35cbb243948191a1dac70932c60331`.

Incluye las habilidades:
- UMA Project Operator
- UMA Development Workflow
- UMA Security Governance
- UMA ChatGPT Bridge Readiness

El release actual es Skills-only: contiene instrucciones y recursos, pero todavía no registra herramientas ejecutables ni abre una conexión al dispositivo. La siguiente actualización debe modificar este mismo complemento y conservar su identidad, nombre, alcance privado y habilidades útiles.

### Orden de integración acordado

1. Terminar el núcleo local y estabilizar la API REST versionada, permisos, auditoría, revocación y contratos de proyecto/terminal/trabajos.
2. Probar la API y el Agent Bridge en el Samsung Android antes de habilitar acceso remoto.
3. Diseñar las herramientas mínimas del Companion: estado, proyectos autorizados, exploración/lectura acotada, sesiones PTY, ejecución de tareas previamente autorizadas, trabajos/eventos y diagnósticos.
4. Las operaciones mutables deben crear propuestas con huella exacta y requerir aprobación humana local. El Companion nunca recibe el token humano de aprobación.
5. Actualizar el plugin existente desde Plugin Creator, añadir la configuración de servidor de herramientas y validar cada operación de extremo a extremo.
6. Si la cuenta/superficie de ChatGPT no permite conectar un servidor personalizado, UMA seguirá funcionando sin Companion. No se prometerá disponibilidad en Free o en la app móvil sin una prueba real de la capacidad de conexión.

No se iniciará un relay público, túnel ni servicio externo durante la finalización del núcleo. Cualquier transporte remoto será opcional, autenticado, revocable y aprobado por el usuario.

