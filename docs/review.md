# Revisión de entrega · 15 de diciembre de 2026

**Dictamen experimental. No apto para producción.** Revisión interna por diez perspectivas. No se ha encargado una certificación independiente externa. La cobertura se refiere a software ejecutado en el Mac con datos sintéticos, procesos locales y transportes MCP. No prueba la equivalencia financiera de una cuenta real ni la compatibilidad completa con Wine.

## Evidencia local

* 99 pruebas correctas con Python 3.13.14 y con 3.14.0. En 3.13, 92,59 % combinado de líneas y ramas con cobertura de subprocesos. risk, ftmo, oms y store al 97 % redondeado. orders al 95 %, worker al 94 %, bridge al 86 % y CLI al 68 %. Ruff, formato y mypy estricto sobre código de producto correctos. La matriz remota de GitHub Actions no se ejecutó.
* Mac arm64, aplicación oficial detectada, Wine 11.7 x86-64, unidad Z y terminal64.exe presentes. Instalación con comprobación SHA-256 realizada en directorio aislado, repetida y ejecutada en .runtime. Sin credenciales de broker.
* El cliente del SDK negoció stdio con el servidor en un proceso separado y consultó herramientas, recurso y prompt. TestClient ejercitó la aplicación HTTP con autenticación. No se configuraron las aplicaciones Claude o Codex del usuario.
* La prueba de lectura y una prueba independiente del comando Windows de versión fallaron con `wine: cannot find the server port: 0x0000044c`. La respuesta es anterior al inicio del intérprete embebido. No se verificaron la cuenta activa, precios reales, históricos, posiciones, el IPC oficial ni ninguna ejecución demo. No se enviaron órdenes a MT5.

## Hallazgos y tratamiento

|Perspectiva|Comprobación y correcciones|Pendiente|
|---|---|---|
|Arquitectura|Puerto de broker aislado, cálculo neto movido al dominio y worker autocontenido. Sustituido el listener compartido por pipes autenticados.|Validar el intercambio dentro de Wine.|
|Calidad|Tipado estricto, modelos cerrados, imports sin iniciar terminal y lock de uv. Se corrigió el parseo ISO de expiraciones.|El puerto dinámico de la extensión C sigue requiriendo pruebas sobre ABI real.|
|Seguridad|La conversión inicial del SDK admitía claves extra. Se validan argumentos antes de la conversión y se comprobó la denegación. El hijo requiere el mismo request que pasó order_check y comprueba cuenta demo, libro, caducidad y ticket.|Aislamiento de UID. Una persona con control total de la máquina puede alterar política o runtime.|
|Riesgo|Se añadieron margen de pendientes, cotizaciones de otras posiciones, límite direccional de broker y pérdida desde el precio original al modificar. Hay pruebas negativas independientes de tamaño, apalancamiento, SL, antigüedad y pérdida.|Contrastar las estimaciones y el deslizamiento en cada contrato.|
|FTMO|Se separaron 1-Step actual y heredado, dos pasos, Verification, Instant y variantes de prueba. Se verificaron cambios de hora en jornadas de 23 y 25 horas, noticias, pausas, consistencia y actividad inicial.|Vencimientos efectivos, eventos futuros y estados de Account MetriX no se descargan.|
|Concurrencia|Dos conexiones independientes de SQLite y solicitudes paralelas han producido una sola llamada simulada. Se bloquean propuestas idénticas recientes y resultados sin resolver. El riesgo se reserva de forma exclusiva.|No se coordina otra máquina ni la intervención manual en el instante final.|
|Resiliencia|Se inyectaron desconexiones, terminación de proceso, escritura fallida, alteración de eventos, respuesta parcial, reinicio y confirmación perdida. Se agregó observación posterior al acuse.|Una modificación sin evidencia puede quedar sin resolución automática.|
|Rendimiento|Medición local de 500 cálculos de 250 barras sintéticas, mediana 0,253 ms y p95 0,292 ms. En 100 verificaciones de 200 eventos con 1500 bytes sintéticos cada uno, mediana 1,082 ms y p95 1,260 ms. No se cachean saldos o precios para ejecutar.|No se midió latencia de MT5. La verificación completa del diario crece linealmente.|
|Cobertura funcional|56 herramientas disponibles en lectura y 9 adicionales de ejecución. Se probaron grupos, papel de aprobador externo, registro condicionado, lectura, modificaciones, cancelación y perfiles.|Sesiones exactas requieren datos locales. Paper no ejecuta disparos automáticos.|
|Instalación y documentación|Se contrastó el nombre del binario con el bundle local y se corrigió el empaquetado para incluir licencia, documentación y plantillas. El lanzador unifica la ubicación de estado.|Validación de los tres clientes reales, del servicio de macOS y de la sesión autenticada.|

## Continuación

Conservar la base y el bloqueo. En una sesión gráfica que permita acceder al proceso Wine, el primer control es bin/mt5-local status seguido por bin/mt5-local probe con un símbolo ya visible. El siguiente paso es cotejar únicamente datos de lectura. Consultar docs/testing.md antes de cualquier ensayo de ejecución. Se requiere autorización específica para toda operación demo.
