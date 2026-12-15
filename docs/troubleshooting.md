# Diagnóstico por capas

|Síntoma|Comprobación y actuación|
|---|---|
|No existe el ejecutable|Ejecutar uv sync --frozen en el checkout. Utilizar la ruta absoluta de bin/mt5-local en el cliente.|
|doctor indica runtime ausente|Instalar con el mismo lanzador y directorio. Un hash incorrecto requiere revisar el origen. Si el directorio está alterado, aislarlo y mantener intacta la base de datos.|
|wine, prefix, terminal o z_drive falsos|Abrir la aplicación oficial y confirmar las rutas en [macOS](macos.md). No crear un segundo prefijo.|
|cannot find the server port 0x0000044c|En el Mac inspeccionado falló también un comando Windows de versión, antes de importar Python. [Wine localiza el puerto con bootstrap_look_up](https://github.com/wine-mirror/wine/blob/wine-11.0/dlls/ntdll/unix/server.c). Comparar en Terminal de la misma sesión gráfica con la aplicación abierta, usando bin/mt5-local status y probe. No borrar sockets, cerrar operaciones ni reiniciar servicios automáticamente. El origen concreto del rechazo no se ha aislado.|
|bridge_closed, bridge_read o ipc_*|Comprobar el error en stderr, versión de Wine, arquitectura y que la sesión esté conectada. status distingue salud de Python y terminal. initialize puede iniciar la aplicación. La primera llamada puede tardar.|
|Cotización obsoleta o futura|Verificar Market Watch, sincronización del reloj y época devuelta por el broker. No estimar desfases para eludir controles. Si falla el histórico reducir la ventana.|
|history_mismatch|Revisar inception, divisa, capital, depósito inicial, retiros, comisiones y cambios de ciclo. El ajuste ciego de capital invalida las métricas.|
|reserved, unresolved o reconcile_required|Buscar la intención original, comprobar el terminal y conciliar. No regenerar claves para repetir una orden incierta.|
|audit_corrupt o audit_head_mismatch|Detener la ejecución, conservar base, WAL, cabeza y clave. Ver [persistencia](persistence.md).|
|No aparecen herramientas de escritura|Es el comportamiento previsto en READ_ONLY, en HTTP y sin grupo execution. Nunca ampliar permisos de trading para corregir un fallo de lectura.|
