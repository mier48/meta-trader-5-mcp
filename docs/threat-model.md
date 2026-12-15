# Modelo de amenazas

Activos protegidos son la sesión de terminal, el capital simulado, identificadores financieros, política, clave de aprobación, diario y disponibilidad. Fronteras entre cliente no fiable y servidor MCP, proceso nativo e hijo de Wine, broker y disco local.

|Amenaza o fallo|Prevención y detección|Riesgo residual y respuesta|
|---|---|---|
|Prompt injection, agente comprometido, abuso de herramientas|Catálogo cerrado, sin eval, allowlists y límites locales, modos fijos, firmas fuera de MCP|Restringir shell y herramientas del agente. Una demo automática puede perder hasta más del límite estimado en gaps. Activar HALT.|
|Manipulación de orden, replay|HMAC por dirección y secuencia, firma del contenido e ID, clave de idempotencia, reverificación|Revisar el contenido exportado en dispositivo independiente. Quien controla el proceso padre controla los mensajes.|
|Cambio de sesión, entrada manual, concurrencia|Cuenta fija, huella de libro al enviar, lock interproceso, reserva y conciliación|MT5 carece de transacción conjunta. Suspender otros EAs. Si hay divergencia comparar con terminal.|
|Filtración, servicio accidentalmente público|Sin secretos del broker, permisos privados, logs sin argumentos, HTTP en loopback con token y sin Origin|Un túnel mal configurado puede exponer finanzas. Rotar token y limitar acceso local.|
|Suplantación de bridge|Canales heredados, clave efímera y proceso iniciado por el padre|Un proceso del mismo UID puede alterar dependencias o lanzar otro terminal. Aislar el usuario.|
|Denegación de servicio|Límites de trama, página, peticiones, timeouts y serialización|Los históricos densos y el crecimiento de SQLite consumen memoria y disco. Supervisar espacio y duración.|
|Dependencias y binarios comprometidos|uv.lock, versiones exactas de wheels y hashes. No se usa shell para iniciar procesos|No protege del compromiso del distribuidor o del código que selecciona hashes. Revisar actualizaciones, licencias y manifiestos.|
|Alteración de configuración, diario o kill switch|Acceso de propietario, esquema estricto, política ligada al ID, cadena MAC y cabeza independiente|Root o propietario pueden deshacer el conjunto entero. Mantener respaldos externos y proteger directorios padre.|
|Caída de IPC o disco|SUBMITTED durable antes de enviar, sin reintentos, incertidumbre bloqueante|El envío pudo ejecutarse. Conciliar antes de reactivar. La pérdida de disco puede destruir evidencias.|
|Reloj, noticias o historial incompleto|UTC, Praga con DST, verificación de saldo, límites de edad y calendario explícito|Comprobar el reloj y las reglas de la cuenta en origen. El sistema no vigila la cuenta continuamente.|
