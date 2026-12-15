# Estado de mt5-mcp

Trabajo local sobre main a partir de df283b5. Sin publicación ni autorización para operar contra un broker. Estado por fase indica alcance del desarrollo local. La validación externa se registra por separado.

## Plan y registro

00 investigación → 01 arquitectura → 02 Wine → 03 IPC → 04 MCP → 05 datos → 06 cartera → 07 riesgo → 08 FTMO → 09 OMS → 10 persistencia y recuperación → 11 permisos → 12 CLI → 13 clientes → 14 regresiones → 15 revisión y entrega.

- 00 · Revisión y requisitos en docs/research.md. Pasaron las dos suites de referencia y sus controles Ruff y ty.
- 01 · Dominio tipado, configuración restrictiva y ADR. Las pruebas se ejecutan sin terminal.
- 02 · Instalador privado con SHA-256, detección del bundle y pruebas de corrupción.
- 03 · Canal privado, identidad y reconexión. Wine 11.7 falla antes de IPC con cannot find the server port 0x0000044c en este entorno. No se verificó la sesión.
- 04 · Registro por grupos y contrato MCP en lectura.
- 05 · 21 marcos MT5, rangos, calidad y doce indicadores documentados.
- 06 · Libro, históricos, cierres agrupados y métricas de cartera.
- 07 · Motor monetario y normalización con instrumento simulado, sin envíos a MT5.
- 08 · Perfiles CFD versionados, reglas antiguas y actuales, fechas de Praga y calendarios explícitos.
- 09 · Intenciones, reservas, aprobación Ed25519 y serialización entre procesos.
- 10 · Recuperación tras caída, eventos autenticados y reconciliación sin reenvíos.
- 11 · Paper aislado, confirmación externa, bloqueo y HTTP sin ejecución.
- 12 · CLI local, registro rotativo, diagnóstico, estado y herramientas tipadas.
- 13 · Cliente SDK oficial extremo a extremo por stdio y transporte HTTP ASGI. Sin modificar los clientes del usuario.
- 14 · 93 pruebas, cobertura combinada 92,60 %. Fijados preflight, expiraciones ISO, control de cambios de cuenta, reservas y presupuestos. CI declarada, sin ejecución remota.
