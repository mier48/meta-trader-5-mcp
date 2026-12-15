# Configuración privada

El lanzador bin/mt5-local utiliza la ruta .runtime de este checkout para todo el estado. Es el directorio instalado en el Mac de desarrollo. El binario sin lanzador usa el directorio de Application Support. No alternarlos para una cuenta operativa. `--config` o MT5_MCP_CONFIG selecciona un TOML de propietario con permisos 0600. Sin archivo, solo lectura. Las variables de entorno no habilitan operaciones. `groups` restringe registros. Se admiten system, account, market, analytics, portfolio, simulation, ftmo, audit y execution. El último se omite siempre en lectura.

```bash
install -m 600 examples/read-only.toml local.toml
bin/mt5-local --config local.toml config validate
bin/mt5-local --config local.toml tools list
```

Las plantillas .template.toml tienen marcadores inválidos deliberadamente. Sustituirlos en una copia privada. Nunca subir el archivo completado. Números, booleanos y fechas TOML con zona horaria se escriben sin comillas. Los nombres de servidor e instrumento son literales exactos. El host mt5demo.ftmo.com puede diferir de account_info.server. La fecha inception debe quedar después del asiento inicial y antes de la primera operación. Incluir la divisa del depósito para detectar una política aplicada a otra cuenta.

* **READ_ONLY** permite lectura, cálculos, simulación puntual y order_check sin envío. Para objetivos copiar la plantilla de la fase correcta. El producto de ejemplo es ilustrativo.
* **PAPER_TRADING** configura su propio saldo inicial, cartera y costes. Requiere la cuenta de origen para los datos. Las solicitudes se registran en el libro virtual y no atraviesan la ruta de envío.
* **CONFIRMATION_REQUIRED** y **AUTOMATED_DEMO** exigen demo_enabled, cuenta demo, servidor, símbolos, límites completos y broker explícito. Para FTMO usar broker = "ftmo" y combinar la sección [profile] correcta con [symbols] y [limits] en el mismo TOML. La clave pública es obligatoria con confirmación. El cliente no puede cambiar la política.
* **Calendario**. Para cuentas restringidas definir profile.calendar_until y las tablas profile.news y profile.breaks. Por cada símbolo, lista de timestamps de eventos afectados y lista de pares inicio/fin de pausa en TOML. Un array vacío es una declaración explícita de ausencia de eventos en el intervalo cubierto. Debe contrastarse con el calendario y las actualizaciones oficiales. No hay descarga automática.
* **Reloj del servidor**. `server_offset` en segundos, `server_dst` ("us" o "eu") y `server_offsets` con los desfases admitidos para la detección. Para FTMO: `server_offset = 7200`, `server_dst = "us"`. Sin `server_offset` se detecta y, si no se puede determinar, la ejecución queda bloqueada. Véase [reloj del servidor](server-clock.md).
* **Otros ajustes**. ttl de 5 a 300 segundos, timeout del bridge de 1 a 60 segundos, calls_minute de 1 a 600 por proceso y log_level entre DEBUG, INFO, WARNING y ERROR. Los límites de importes están descritos en [riesgo](risk-engine.md). El máximo de solicitudes locales cuenta comprobaciones y envíos incluso fallidos, no todas las llamadas de lectura.

## Firma humana

En otro equipo bajo control del aprobador se mantiene la clave privada Ed25519 y se obtiene la pública en formato raw hexadecimal. Generarla con un sistema de custodia apropiado, fuera de herramientas MCP. La clave privada nunca entra en la configuración del servidor.

1. Preparar la propuesta y anotar id. Ejecutar localmente `bin/mt5-local --config local.toml challenge ID > mensaje.json`. El archivo contiene datos financieros y se mantiene privado.
2. En un entorno independiente comprobar login, servidor, divisa, petición normalizada, cotización, pérdida, identificador y expires. Firmar los bytes exactos sin cambiar espacios ni añadir salto de línea. Ejemplo para un aprobador con OpenSSL 3 y una clave PEM cifrada, `openssl pkeyutl -sign -inkey aprobador.pem -rawin -in mensaje.json | xxd -p -c 128`.
3. Solo si se aprueba, registrar los 128 caracteres hexadecimales con `bin/mt5-local --config local.toml approve ID FIRMA_HEX`. No realiza el envío. El cliente debe llamar a place_order con el ID original antes de caducar. El límite temporal no se amplía al firmar.

## Sesiones manuales opcionales

La API Python no expone la tabla de sesiones del terminal. Se pueden transcribir intervalos verificados, con zona horaria, en tablas repetibles `[[sessions.SIMBOLO]]` con campos start y end. Un símbolo con intervalos declarados queda cerrado para aumentos fuera de ellos. El comienzo es inclusivo y el final exclusivo. Sin tabla, el estado de mercado es inferido y la aceptación final depende de la comprobación del terminal. La tabla de sesiones no reemplaza el calendario FTMO de noticias y pausas.
