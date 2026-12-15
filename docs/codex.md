# OpenAI Codex y otros clientes

Ejemplo para config.toml del cliente, manteniendo las otras entradas existentes:

```toml
[mcp_servers.mt5]
command = "/ruta/meta-trader-5-mcp/.venv/bin/mt5-mcp"
args = ["start"]
```

También se puede usar `codex mcp add mt5 -- /ruta/meta-trader-5-mcp/.venv/bin/mt5-mcp start` y revisar con `codex mcp list`. Consultar la [documentación de Codex](https://developers.openai.com/codex/mcp/). No dar al agente permisos de edición de la política, de las claves ni del propio servidor si puede ejecutar operaciones.

Otros clientes stdio deben iniciar el mismo binario y leer stdout como MCP. Para acceso remoto crear un fichero de token privado con `(umask 077 && openssl rand -hex 32 > token.key)` en un directorio seguro, arrancar `mt5-mcp start --http-key /ruta/token.key` y configurar un túnel SSH a 127.0.0.1:8765. Cliente Streamable HTTP en http://127.0.0.1:8765/mcp, Authorization Bearer y el contenido del fichero. Sin herramientas de ejecución ni acceso directo desde navegadores.
