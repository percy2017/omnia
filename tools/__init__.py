from . import webfetch

REGISTRY = {
    "webfetch": {
        "schema": webfetch.SCHEMA,
        "handler": webfetch.execute,
    },
}

TOOLS_SCHEMAS = [entry["schema"] for entry in REGISTRY.values()]


async def execute_tool(name: str, args: dict) -> dict:
    entry = REGISTRY.get(name)
    if not entry:
        return {"error": f"Tool '{name}' no encontrada"}
    try:
        return await entry["handler"](**args)
    except Exception as e:
        return {"error": f"Error ejecutando tool '{name}': {str(e)}"}
