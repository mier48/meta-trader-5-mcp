# mt5-mcp

Servidor MCP local para consultar MetaTrader 5 desde macOS y evaluar propuestas de operación con límites deterministas. Usa Python nativo, el SDK oficial de MCP, un proceso privado de Python Windows bajo Wine y la sesión ya abierta del terminal. Sin VM, VPS ni API comercial.

**Versión experimental 0.1.0.** El modo inicial es `READ_ONLY`. El transporte HTTP solo admite lectura. La ejecución contra cuentas reales se rechaza incluso con firma. No se ha validado la comunicación con el terminal de este Mac. En la prueba local, Wine 11.7 devolvió `cannot find the server port: 0x0000044c` antes de iniciar el adaptador. No se enviaron operaciones al broker.

## Empezar en macOS

Requisitos previos: [MetaTrader 5 oficial](https://www.metatrader5.com/en/terminal/help/start_advanced/install_mac), su prefijo de Wine y traducción x86-64 funcional, Python 3.13 o 3.14 y [uv](https://docs.astral.sh/uv/). Abrir MT5 una vez e iniciar sesión desde el propio terminal. Desde el directorio del repositorio ejecutar lo siguiente.

```bash
uv sync --frozen
bin/mt5-local install
bin/mt5-local doctor
bin/mt5-local config validate
bin/mt5-local tools list
```

El lanzador usa .venv y guarda el runtime verificado, base de datos, clave local y logs en .runtime con permisos privados. El comando install es idempotente. El lanzador se puede invocar por su ruta absoluta desde otros directorios. La CLI instalada mt5-mcp admite los mismos comandos con --home explícito. **Mantener una única raíz de estado** para todos los clientes de una cuenta.

Con la aplicación abierta, comprobar conexión y datos de un símbolo ya disponible en Market Watch. La detección de archivos de doctor por sí sola no comprueba el IPC.

```bash
bin/mt5-local status
bin/mt5-local account verify
bin/mt5-local probe EURUSD
```

Si falla status, consultar [diagnóstico](docs/troubleshooting.md). La prueba probe usa solo lectura, no muestra el login y comprueba cuenta, tick, 100 barras M5 solicitadas, indicadores, órdenes y posiciones. Nunca pegar contraseñas en una conversación. Si los controles funcionan, registrar el comando absoluto `/ruta/meta-trader-5-mcp/bin/mt5-local` con argumento `start` en [Claude Code](docs/claude-code.md), [Claude Desktop](docs/claude-desktop.md) o [Codex](docs/codex.md). El proceso espera mensajes por stdio. Para revisar el catálogo sin terminal usar tools list.

## Capacidades y modos

|Modo|Comportamiento|
|---|---|
|READ_ONLY|56 herramientas si se habilitan todos los grupos. Sin herramientas de envío ni preparación.|
|PAPER_TRADING|Libro virtual independiente, costes configurados y cálculos del adaptador. No envía operaciones a MT5.|
|CONFIRMATION_REQUIRED|Una firma humana Ed25519 fuera de MCP vincula cuenta, solicitud, política y plazo. Solo demo autorizada.|
|AUTOMATED_DEMO|Demo identificada, activación local explícita, perfil, allowlists y límites completos. No existe un modo de trading real.|

Precios, históricos y cartera se consultan desde MT5. El servidor calcula doce familias de indicadores y métricas de riesgo. La disponibilidad del mercado se infiere de la cotización. Las sesiones exactas y el reloj de servidor no están expuestos por el adaptador Python. Las pendientes paper se registran pero no se activan automáticamente. Leer [limitaciones](docs/limitations.md) antes de utilizarlo.

## Configuración y FTMO

```bash
install -m 600 examples/read-only.toml local.toml
bin/mt5-local --config local.toml config validate
bin/mt5-local --config local.toml start
```

Las [plantillas](examples/) de FTMO, paper y demo están incompletas intencionadamente. Sustituir marcadores en una copia privada y validar. El servidor exacto se comprueba con account verify. No inferir el plan contratado a partir de mt5demo.ftmo.com. Seleccionar explícitamente la modalidad de [Free Trial](https://ftmo.com/en/ftmo-free-trial/), capital, divisa, inicio, vencimiento y tipo de cuenta. Ver [configuración y firma](docs/configuration.md), [reglas FTMO](docs/ftmo-compliance.md) y [motor de riesgo](docs/risk-engine.md).

Las herramientas de escritura solo se registran con un modo habilitado por archivo. prepare_order y los atajos de modificación, cierre y cancelación generan intenciones. place_order solo acepta el ID ya validado. Una operación dudosa no se reenvía. Para bloquear inmediatamente nuevos aumentos de exposición ejecutar `bin/mt5-local kill-switch activate`. El bloqueo no cierra posiciones ni anula órdenes ya entregadas. Cotejar con el terminal, revisar `audit inspect` y `reconcile` antes de cualquier reactivación.

## Desarrollo y revisión

```bash
uv run --frozen ruff check src tests
uv run --frozen ruff format --check src tests
uv run --frozen mypy
uv run --frozen pytest --cov --cov-fail-under=90
```

El [estado del proyecto](PROJECT_STATUS.md) distingue resultados locales de validaciones pendientes. Para profundizar consultar [auditoría de referencia](docs/research.md), [arquitectura](docs/architecture.md), [instalación](docs/installation.md), [bridge](docs/wine-bridge.md), [catálogo](docs/mcp-tools.md), [indicadores](docs/indicators.md), [ejecución](docs/order-execution.md), [persistencia](docs/persistence.md), [amenazas](docs/threat-model.md), [pruebas](docs/testing.md) y [revisión final](docs/review.md).

Software independiente sin afiliación a MetaQuotes o FTMO. Las simulaciones, las estimaciones de riesgo y la validación del broker no garantizan un precio de ejecución ni el cumplimiento contractual. Licencia [MIT](LICENSE).
