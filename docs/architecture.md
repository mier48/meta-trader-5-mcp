# Límites de confianza

Un cliente MCP solo puede invocar el catálogo registrado al arrancar. La CLI construye servicios desde TOML validado. Los servicios dependen de un puerto de datos, no del SDK. El coordinador de órdenes mantiene exclusión por estado local, consulta datos frescos del puerto, calcula riesgo y cumplimiento y registra la decisión. Un canal privado por proceso transporta peticiones firmadas al adaptador MT5. El simulador mantiene su propio libro.

Los imports no arrancan procesos. En lectura y simulación el proceso Windows carece de autorización de envío. En ejecución se exige identidad exacta y modo demo tanto antes de preparar como en el último salto. No se distribuye una interfaz de red del terminal. El cliente HTTP no controla la configuración.

## Dependencias
SDK oficial y Pydantic para MCP, Starlette y uvicorn para HTTP, cryptography para firmas Ed25519. SQLite, zoneinfo, estadística y transporte en biblioteca estándar. El runtime embebido separado carga las dos wheels de Windows. Véanse las decisiones en adr/.
