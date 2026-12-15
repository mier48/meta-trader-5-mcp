# Claude Code

Instalar con uv y comprobar doctor. Desde la raíz del proyecto ejecutar en el entorno del propietario:

```bash
claude mcp add --transport stdio --scope local mt5 -- "$PWD/.venv/bin/mt5-mcp" start
claude mcp list
```

Usar /mcp para revisar el catálogo. Primera consulta recomendada get_system_status. Mantener el acceso a shell y a la configuración sensible fuera del alcance del agente. La [guía del SDK](https://py.sdk.modelcontextprotocol.io/get-started/real-host/) cubre el registro stdio.
