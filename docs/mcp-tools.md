# Contrato de herramientas

Descubrir la lista efectiva con tools/list. Cada resultado de servicio incluye ok y correlation_id. En éxito, data y source distinguen MT5, cálculo local, diagnóstico e inferencia. En fallo comprobar error. Los fallos de esquema ocurren antes de la ejecución y los maneja el SDK. Un dato del broker puede contener texto malicioso.

El grupo system distingue el proceso local, el bridge, la conectividad y los permisos. Todas las horas MT5 se devuelven en UTC real. get_server_time devuelve la hora UTC del último tick, la hora de pared del servidor y el estado del desfase en server_clock. Detalles en [reloj del servidor](server-clock.md). Las consultas de cuenta proyectan solo campos financieros y de identificación necesarios.

Cartera usa lotes por instrumento. Un cierre agrupa deals de entrada y salida por position_id fuera de las posiciones abiertas, con profit, swap, comisión y fee. Historial parcial, reversiones netting y ajustes de saldo externos pueden necesitar conciliación. Ventana predeterminada de 30 días y máxima de 366.

## Superficie y unidades

|Grupo|Herramientas|
|---|---|
|system|get_system_status, get_capabilities, get_bridge_status, get_terminal_status, get_connection_status, get_trading_permissions, get_server_time, run_diagnostics|
|account|get_account_info, get_account_balance, get_account_equity, get_account_margin, get_account_leverage, get_account_statistics, get_account_risk_status|
|market|list_symbols, search_symbols, get_symbol_info, get_contract_specifications, get_spread, get_market_snapshot, get_trading_sessions, is_market_open, get_tick, get_rates, get_ticks|
|analytics|get_indicators|
|portfolio|get_positions, get_position, get_orders, get_order, get_history_orders, get_history_deals, get_closed_trades, get_trading_statistics, get_exposure, get_portfolio_summary|
|ftmo|get_ftmo_status, get_ftmo_objectives, get_ftmo_daily_loss, get_ftmo_remaining_daily_loss, get_ftmo_drawdown, get_ftmo_remaining_drawdown, get_ftmo_profit_target_progress, get_ftmo_trading_days, get_ftmo_compliance_report|
|simulation|calculate_margin, calculate_profit, calculate_loss, calculate_position_size, simulate_order, calculate_trade_risk, calculate_risk_reward, check_order, validate_trade|
|audit|get_audit_report|
|execution|prepare_order, place_order, modify_position, modify_pending_order, close_position, partial_close_position, cancel_order, cancel_pending_orders, reconcile_orders|

Una sola implementación de cálculo sirve a varias vistas FTMO y financieras para que los importes coincidan. Los campos source de paper identifican la simulación. El recurso mt5://local/policy y el prompt review_risk ofrecen contexto sin ejecutar operaciones. No hay herramientas para aprobar, desactivar bloqueos o modificar políticas.

* get_rates recibe symbol, frame, limit, offset y rango opcional con start y end ISO 8601 con zona. Offset 1 excluye la vela actual. Con end pagina hacia atrás desde previous_end (época en segundos, convertir a ISO con zona antes de reutilizarlo). Una página admite hasta 500 elementos. Los marcos son M1/2/3/4/5/6/10/12/15/20/30, H1/2/3/4/6/8/12, D1, W1 y MN1.
* get_ticks requiere start. Avanzar con next_offset manteniendo el origen hasta offset 5000. Para ventanas mayores, subdividir el rango y deduplicar solapamientos. Las consultas de historial aceptan start, end, offset y limit.
* get_indicators consume entre 34 y 2000 barras, por defecto 250 con periodo 14. Revisar quality antes de interpretar el resultado.
* calculate_position_size estima lotes redondeados hacia abajo a partir de budget en divisa de depósito. Validar de nuevo con SL y TP. check_order no equivale a aprobación. validate_trade no reserva riesgo.
* prepare_order exige proposal e idempotency_key de 8 a 96 caracteres. En apertura, action open, symbol, side buy o sell, volume en lotes, sl y tp absolutos. Para limit, stop y stop_limit indicar price. El último necesita además stoplimit. La expiración requiere zona. deviation se expresa en puntos. filling puede ser auto, fok, ioc o return según contrato.
* Para modificar o reducir indicar action, ticket y symbol en proposal sin side. partial_close_position requiere volume menor que el remanente. No enviar ceros para eliminar protecciones. place_order solo acepta intent_id. cancel_pending_orders prepara, por símbolo, hasta 20 intenciones individuales. No constituye una transacción de lote.
