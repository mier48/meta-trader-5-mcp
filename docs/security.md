# Límites de seguridad

No hay transporte TCP para el adaptador. Las claves de sesión pasan por un pipe heredado, nunca por argumentos, variables o logs. El adaptador solo arranca en modo de envío si la política local lo permite. Ejecutar el cliente LLM con acceso limitado a herramientas. No darle shell arbitraria sobre la cuenta de macOS que controla Wine, el repositorio, la base o las claves. Una aplicación con esos permisos puede usar MT5 por su cuenta.

La clave privada Ed25519 del aprobador reside fuera de ese usuario, preferiblemente en un equipo desconectado. Se firma el mensaje binario exportado, no una frase. La clave pública y el hash de política forman parte de la autorización. Cambiar parámetros exige otra intención. Solo la CLI local cambia el interruptor de emergencia. Se comprueba antes del envío. No revoca solicitudes entregadas ni cancela pendientes existentes.

HTTP solo admite READ_ONLY en loopback con clave aleatoria de al menos 32 bytes. No admite Origin de navegador. Para otro equipo usar túnel SSH privado, sin exponer 127.0.0.1 al público. Sin OAuth multiusuario. No compartir sesión, logs, clave ni informes con terceros.
