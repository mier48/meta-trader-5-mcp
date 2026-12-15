# Reloj del servidor y significado de las horas

MT5 sella ticks, barras, deals y órdenes con la hora de pared del servidor del bróker, codificada como si fuera UTC. FTMO-Demo va en GMT+2 en invierno y GMT+3 durante el horario de verano de EE. UU. Desde esta versión el envoltorio `Clocked` (src/mt5_mcp/clock.py) convierte en el límite con el puente. Todo lo que hay por encima, incluidas las herramientas MCP, el motor de riesgo, el ledger, la reconciliación y el modo paper, trabaja en UTC real.

## Desfase

`offset_seconds` = hora de pared del servidor − UTC, en segundos. Ejemplos: 7200 en invierno y 10800 en verano para FTMO.

* **Configurado.** `server_offset` en el TOML, múltiplo de 1800 entre −43200 y 50400. `server_dst = "us"` suma 3600 s mientras rige el horario de verano de EE. UU. (America/New_York). `server_dst = "eu"` hace lo mismo con el horario de verano europeo. Con regla configurada, cada instante histórico se convierte con el desfase vigente en ese instante. Para FTMO: `server_offset = 7200` y `server_dst = "us"`.
* **Detectado.** Sin `server_offset`, el worker devuelve la cotización más reciente de la Market Watch (equivalente a TimeCurrent). Se compara con UTC real, se redondea a 30 min y se valida contra `server_offsets`, que por defecto es [0, 3600, 7200, 10800]. Para FTMO conviene limitarlo a [7200, 10800]. Una prueba solo cuenta si la cotización tiene entre −5 y 120 s de antigüedad con ese desfase. Adoptar o cambiar el desfase exige dos pruebas que coincidan y cuya cotización avance. Un feed congelado no basta. El desfase detectado se aplica a todos los instantes, así que los datos anteriores a un cambio de horario quedan desplazados 3600 s. Para historiales que cruzan marzo o noviembre hay que configurar la regla.
* **Contraste.** Cada 300 s, y al consultar get_server_time, run_diagnostics o el estado de la CLI, se repite la prueba. Si una prueba viva contradice el desfase configurado, el estado pasa a `conflict`.
* **Falla cerrado.** Con estado `unknown` (sin configuración ni prueba válida) o `conflict`, cualquier llamada que lleve horas MT5 devuelve `server_clock_unknown` o `server_clock_conflict`. Engine.validate rechaza toda intención con el mismo código antes de SUBMITTED, sin activar el bloqueo. El estado se publica en get_system_status, get_capabilities, get_server_time, run_diagnostics y en `status` y `probe` de la CLI, dentro de `server_clock`: status, ready, source, offset_seconds, dst, allowed_offsets, confirmed_utc, conflict_offset, last_probe y changes.

## Campos

| Campo | Significado |
|---|---|
| `time`, `time_setup`, `time_done`, `time_expiration`, `time_update`, `start_time`, `expiration_time` | Epoch UTC real en segundos. Ya no es hora del servidor. 0 sigue significando sin valor. |
| `time_msc`, `time_setup_msc`, `time_done_msc`, `time_update_msc` | Epoch UTC real en milisegundos. |
| `*_utc` | ISO 8601 del campo anterior, con +00:00. |
| `age_seconds` (get_tick, quality de get_rates e indicadores) | UTC ahora − `time`. Positivo para datos pasados. |
| `clock_skew` | `true` solo si el dato queda en el futuro respecto de UTC, es decir, `age_seconds < 0`. |
| `time_basis` | `"utc"` en get_tick, get_rates, get_ticks, get_history_deals y get_history_orders, y en `server_clock`. Permite detectar la semántica nueva. |
| get_server_time `last_tick_utc` | Hora UTC del último tick del símbolo. |
| get_server_time `server_now` | Hora de pared actual del servidor, sin zona. Es `null` si el desfase no se conoce. |
| Barras D1, W1 y MN1 | `time` es el instante UTC en que empezó el día del servidor. En FTMO es 22:00 UTC del día anterior en invierno y 21:00 UTC en verano. |
| `session_utc` de get_indicators | Agrupa por día UTC real. Antes agrupaba por día del servidor. |

Parámetros de entrada como `start` y `end` de historiales, barras y ticks, y `expiration` de las propuestas, se escriben en UTC con zona. El envoltorio los traduce a hora del servidor antes de llamar a MT5 (`history_*_get`, `copy_rates_from`, `copy_ticks_from`, `order_check`, `order_send`). Para obtener la hora del servidor de un dato, sumar `offset_seconds`.

## Último salto

El envío lleva `clock_offset`. El worker rechaza con `clock_offset` un valor ausente, que no sea múltiplo de 1800 o que esté fuera de rango. Calcula la edad del tick como `time.time() + clock_offset − tick.time`. La huella del libro se traduce a los valores crudos del servidor antes de enviarla, de modo que `time_expiration` coincide.
