# Claude Desktop para macOS

En la configuración de desarrollador de Claude Desktop añadir esta entrada a mcpServers de claude_desktop_config.json, conservando el resto del JSON. Sustituir la ruta por la absoluta. El ejecutable de la venv evita depender del PATH de la interfaz gráfica.

```json
{"mcpServers":{"mt5":{"command":"/ruta/meta-trader-5-mcp/.venv/bin/mt5-mcp","args":["start"]}}}
```

Reiniciar la aplicación y comprobar get_capabilities. Para lectura con FTMO añadir "--config" y la ruta absoluta al TOML antes de "start". Si el cliente no acepta las 56 herramientas, limitar groups. No guardar claves de acceso en esta entrada.
