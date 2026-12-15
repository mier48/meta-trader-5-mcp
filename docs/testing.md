# Estrategia de verificación

Desde la raíz, ejecutar `uv sync --locked`, `uv run --frozen ruff format --check src tests`, `uv run --frozen ruff check src tests`, `uv run --frozen mypy` y `uv run --frozen pytest --cov --cov-report=term-missing --cov-fail-under=90`. La combinación de cobertura de líneas y ramas incluye el subproceso Python del adaptador. La matriz CI prevista cubre Python 3.13 y 3.14 en macOS y Linux. No instala ni conecta el terminal.

* test_protocol negocia con el SDK oficial en un proceso stdio y hace peticiones de HTTP contra ASGI. test_financial_contract cubre proyecciones, simulación y órdenes paper.
* test_adapter ejecuta el transporte real con un módulo Python simulado. Verifica autenticación, reinicio, errores y controles de último salto. No valida ABI, DLL ni Wine.
* test_boundaries recorre límites monetarios, correlación, racha, horarios, perfiles y jornadas de 23 y 25 horas. Hypothesis comprueba rejillas. test_modes verifica firma y cierre bajo bloqueo.
* test_oms, test_security, test_regressions y test_reconcile cubren concurrencia con dos conexiones SQLite, deduplicación, falsificación, pérdida de respuesta, falta de disco, eventos parciales y recuperación. Los importes de tests son sintéticos.

## Puertas de aceptación externa

1. Comprobar doctor y status en la misma sesión de macOS. Comparar cuenta, símbolos, moneda, decimales, horas UTC, históricos, cartera y equity contra el terminal. No registrar información personal en incidencias.
2. Contrastar balance de medianoche, ancla de drawdown, costes y condiciones exactas contra Account MetriX. Probar sin envío en paper. Revisar divergencias de calendario y ajustes de servidor.
3. Solo con autorización específica de pruebas demo y política revisada, verificar órdenes mínimas por tipo, expiración, filling, cancelación, SL/TP, pérdida de comunicación, cierre parcial y reconciliación. Aplicar primero el bloqueo al terminar. Prohibido usar una cuenta real.
