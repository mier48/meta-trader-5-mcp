# Desarrollo

Crear el entorno con `uv sync --frozen` y activar los controles locales opcionales con `uv run pre-commit install`. Antes de proponer cambios ejecutar la [suite completa](docs/testing.md) y una compilación con `uv build --no-sources`. Mantener contratos MCP y datos de prueba deterministas. Los cambios de dependencias deben incluir uv.lock y la procedencia de los hashes cuando afecten a Windows.

Describir en cada cambio qué riesgo se controla, qué prueba previa fallaba y qué permanece sin verificar. Documentar decisiones de arquitectura en docs/adr. Las pruebas sobre cuentas requieren consentimiento separado y nunca forman parte de CI.
