# Guía para colaborar en mt5-mcp

Mantener READ_ONLY como modo inicial y la validación de demo en ambos procesos. No añadir ejecución de código arbitrario ni parámetros de configuración mutables por MCP. Toda operación pasa por una intención durable y una nueva evaluación. Nunca reenviar automáticamente después de SUBMITTED.

Para desarrollo usar uv, Ruff, mypy estricto sobre src y pytest. La batería local usa dobles, temporales y un cliente MCP real. No ejercitar cuentas, modificar la configuración de MT5, publicar ni enviar órdenes sin autorización específica. Evitar imprimir información de cuenta. Revisar docs/testing.md y PROJECT_STATUS.md al retomar el trabajo. No editar o archivar .runtime ni claves privadas en Git.
