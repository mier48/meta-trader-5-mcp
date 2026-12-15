# ADR 001 · Proceso privado y almacenamiento local (aceptada)

El socket TCP del proyecto estudiado permite varios clientes y requiere secretos persistentes, descubrimiento y un proceso desacoplado. Usar pipes heredados y autenticación con clave efímera por hijo limita el acceso a la instancia padre y simplifica el cierre. Se paga el arranque por sesión y hace falta serializar el acceso de varios clientes. El mismo prefijo preserva el IPC del terminal. Un EA exige configuración de gráficos y otra superficie de mantenimiento.

SQLite en modo WAL con sincronización FULL y lock de proceso sobre una ruta privada proporciona estado durable local. No se necesita Redis, un servicio SQL ni consenso. No coordina dos equipos o directorios de estado distintos. Si se cambiase ese requisito haría falta una autoridad central.
