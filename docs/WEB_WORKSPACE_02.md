# UMA Web Workspace 0.2 — diseño y límites

## Objetivo de esta entrega
Ampliar la consola con una identidad visual coherente y un espacio de trabajo que permita ver código, árbol de archivos y terminal en una distribución amplia, manteniendo los límites reales de conectividad.

## Identidad visual
- Base oscura azul petróleo para reducir contraste agresivo.
- Turquesa como acento principal; índigo para navegación y estados secundarios.
- Tipografía DM Sans para interfaz, Space Grotesk para títulos y DM Mono para código.
- Transiciones breves, estados hover discretos y animaciones respetuosas con \`prefers-reduced-motion\`.
- Diseño responsive para pantallas estrechas y escritorio amplio.

## Módulos de interfaz
- Resumen: hitos y estado documentado.
- Espacio de código: explorador de archivos de muestra, editor de solo lectura y panel de terminal informativo.
- Proyectos: búsqueda local sobre referencias de proyectos.
- Agentes: capacidades y límites del Agent Runtime.
- Terminal: estado de nodo y restricciones de ejecución.
- Actividad: hitos documentados.
- Seguridad: políticas y advertencias del modelo de ejecución.

## Integración y seguridad
Esta entrega NO conecta la interfaz a la API de control del relay. El relay actual deshabilita CORS y requiere una credencial de control; nunca debe exponerse esa credencial en variables \`VITE_*\` ni en el navegador. La integración real requiere un BFF/server-side API con sesión de operador, CSRF/origin validation, rate limits y almacenamiento persistente. La UI debe seguir mostrando modo desconectado hasta que esa capa exista y esté probada.

No se incluyen comandos de ejecución web, lectura del sistema de archivos local ni acciones destructivas. Los fragmentos de código y eventos del panel son datos estáticos de referencia y están etiquetados como preview.

## Validación
- TypeScript strict check y build Vite mediante el workflow UMA Web Console Build.
- Prueba visual manual pendiente en Android/Chrome y escritorio.
- No se declara editor conectado, terminal PTY, telemetría en vivo ni sincronización remota.
