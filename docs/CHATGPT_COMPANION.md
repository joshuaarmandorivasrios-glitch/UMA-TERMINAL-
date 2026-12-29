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
