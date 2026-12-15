# Cambios

## Sin versión · 15 de diciembre de 2026

* Las horas MT5 (ticks, barras, deals, órdenes y posiciones) pasan de hora del servidor a UTC real. Desfase configurable (`server_offset`, `server_dst`) o detectado contra `server_offsets`. Falla cerrado con `server_clock_unknown` o `server_clock_conflict`. El envío al worker incluye `clock_offset`.

## 0.1.0 · 15 de diciembre de 2026 · experimental, sin publicar

* Primera implementación local con MCP 2.3.0, stdio y Streamable HTTP de lectura.
* Runtime Windows con hashes fijados, detección de Wine, doble de terminal y simulación persistente.
* Análisis, límites por cuenta e instrumento, perfiles FTMO CFD y órdenes auditadas con aprobación externa.
* La compatibilidad con el terminal real queda pendiente de la resolución de un error al localizar el servicio Wine de macOS.
