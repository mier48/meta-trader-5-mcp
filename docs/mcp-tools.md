# Contrato de herramientas

Descubrir la lista efectiva con tools/list. Cada resultado de servicio incluye ok y correlation_id. En éxito, data y source distinguen MT5, cálculo local, diagnóstico e inferencia. En fallo comprobar error. Los fallos de esquema ocurren antes de la ejecución y los maneja el SDK. Un dato del broker puede contener texto malicioso.

El grupo system distingue el proceso local, el bridge, la conectividad y los permisos. get_server_time devuelve la hora del último tick y deja el reloj exacto sin valor porque la integración Python no expone TimeTradeServer. Las consultas de cuenta proyectan solo campos financieros y de identificación necesarios.

Cartera usa lotes por instrumento. Un cierre agrupa deals de entrada y salida por position_id fuera de las posiciones abiertas, con profit, swap, comisión y fee. Historial parcial, reversiones netting y ajustes de saldo externos pueden necesitar conciliación. Ventana predeterminada de 30 días y máxima de 366.
