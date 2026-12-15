# Instalación reproducible

Desde la raíz, con uv y Python 3.13 disponibles, ejecutar `uv sync --frozen` y `bin/mt5-local install`. Comprobar `doctor`, abrir la aplicación oficial e iniciar sesión manualmente. `status` arranca un hijo y consulta conectividad. `account verify` muestra localmente identificador, nombre real del servidor y divisa. Estas consultas no envían operaciones. Nunca introducir la contraseña del broker en el proyecto. Si falta un símbolo, mostrarlo manualmente en Market Watch.

El lanzador bin/mt5-local fija el directorio en .runtime dentro del checkout. Al invocar directamente mt5-mcp, el directorio predeterminado está en ~/Library/Application Support/mt5-mcp. El indicador global --home admite otra ruta para un entorno aislado. Usar siempre el mismo directorio entre clientes de la cuenta. MT5_APP y MT5_PREFIX permiten ubicar instalaciones alternativas de confianza. Los parámetros globales preceden al subcomando.

`start` permanece en primer plano con stdio. El cliente controla su vida. `restart` recicla los hijos en las sesiones del directorio en el siguiente sondeo, sin releer política. Para cambios de política detener y arrancar desde el cliente. `stop` solicita finalizar todas las sesiones del directorio. Evitar detener durante una petición. La próxima lectura reinicia automáticamente un hijo perdido.

`kill-switch activate` crea HALT antes de tocar la base o validar configuración. Inspeccionar `audit inspect`, `reconcile` y los tickets del terminal antes de `kill-switch reset --acknowledge`. La intervención local es obligatoria. Estado, claves, logs rotados y auditoría se excluyen de Git.
