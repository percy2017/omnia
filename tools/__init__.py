from . import webfetch, woocommerce, evolution, memory, chatwoot
import logging

log = logging.getLogger("omnia.tools")

REGISTRY = {
    "webfetch": {
        "schema": webfetch.SCHEMA,
        "handler": webfetch.execute,
    },
    "woocommerce": {
        "schema": woocommerce.SCHEMA,
        "handler": woocommerce.execute,
    },
    "evolution": {
        "schema": evolution.SCHEMA,
        "handler": evolution.execute,
    },
    "memory": {
        "schema": memory.SCHEMA,
        "handler": memory.execute,
    },
    "chatwoot": {
        "schema": chatwoot.SCHEMA,
        "handler": chatwoot.execute,
    },
}

TOOLS_SCHEMAS = [entry["schema"] for entry in REGISTRY.values()]


async def execute_tool(name: str, args: dict, context: dict = None) -> dict:
    entry = REGISTRY.get(name)
    if not entry:
        log.warning("tool_not_found name=%s", name)
        return {"error": f"Tool '{name}' no encontrada"}
    try:
        merged = dict(args)
        if context and name in context:
            merged.update(context[name])
        log.info("tool_execute name=%s args=%s", name, str(merged)[:500])
        result = await entry["handler"](**merged)
        is_error = "error" in result
        log.info("tool_result name=%s success=%s", name, not is_error)
        return result
    except Exception as e:
        log.error("tool_exception name=%s error=%s", name, str(e))
        return {"error": f"Error ejecutando tool '{name}': {str(e)}"}
