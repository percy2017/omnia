import os
import json


UPLOAD_DIR = "uploads"

SCHEMA = {
    "type": "function",
    "function": {
        "name": "memory",
        "description": "Gestiona la memoria de largo plazo del usuario. Permite leer y actualizar el perfil (USER.md) y la memoria de conversaciones (MEMORY.md). read_profile y read_memory devuelven el contenido actual. update_profile y update_memory reemplazan TODO el contenido. append_memory agrega texto al final de MEMORY.md.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "read_profile",
                        "update_profile",
                        "read_memory",
                        "update_memory",
                        "append_memory",
                    ],
                    "description": "Operación a ejecutar",
                },
                "content": {
                    "type": "string",
                    "description": "Contenido para update_profile, update_memory o append_memory",
                },
            },
            "required": ["action"],
        },
    },
}


def _ensure_user_dir(user_id: int) -> str:
    user_dir = os.path.join(UPLOAD_DIR, str(user_id))
    os.makedirs(user_dir, exist_ok=True)
    return user_dir


def _read_file(user_id: int, filename: str) -> str:
    path = os.path.join(UPLOAD_DIR, str(user_id), filename)
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _write_file(user_id: int, filename: str, content: str) -> None:
    path = os.path.join(UPLOAD_DIR, str(user_id), filename)
    _ensure_user_dir(user_id)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _init_profile(user_id: int, user_data: dict = None) -> str:
    path = os.path.join(UPLOAD_DIR, str(user_id), "USER.md")
    if os.path.exists(path):
        return _read_file(user_id, "USER.md")

    if not user_data:
        return ""

    name = user_data.get("name", "—")
    email = user_data.get("email", "—")
    phone = user_data.get("phone") or "—"
    plan = user_data.get("plan_name", "—")
    tokens = user_data.get("plan_tokens", "—")

    content = (
        f"## Perfil del Usuario\n\n"
        f"- Nombre: {name}\n"
        f"- Email: {email}\n"
        f"- Teléfono: {phone}\n"
        f"- Plan: {plan} ({tokens:,} tokens/mes)\n"
        f"- Preferencias: Idioma español, tono amigable\n"
    )
    _write_file(user_id, "USER.md", content)
    return content


def read_profile(user_id: int) -> str:
    content = _read_file(user_id, "USER.md")
    if not content:
        return "No hay perfil configurado aún."
    return content


def read_memory(user_id: int) -> str:
    content = _read_file(user_id, "MEMORY.md")
    if not content:
        return "No hay memoria guardada aún."
    return content


async def execute(
    site_url: str = None,
    consumer_key: str = None,
    consumer_secret: str = None,
    server_url: str = None,
    apikey: str = None,
    action: str = None,
    content: str = None,
    user_id: int = None,
) -> dict:
    if user_id is None:
        return {"error": "Usuario no autenticado."}

    _ensure_user_dir(user_id)

    if action == "read_profile":
        return {"success": True, "content": read_profile(user_id)}

    elif action == "update_profile":
        if not content:
            return {"error": "Se requiere content para update_profile."}
        _write_file(user_id, "USER.md", content)
        return {"success": True, "content": "Perfil actualizado correctamente."}

    elif action == "read_memory":
        return {"success": True, "content": read_memory(user_id)}

    elif action == "update_memory":
        if not content:
            return {"error": "Se requiere content para update_memory."}
        _write_file(user_id, "MEMORY.md", content)
        return {"success": True, "content": "Memoria actualizada correctamente."}

    elif action == "append_memory":
        if not content:
            return {"error": "Se requiere content para append_memory."}
        current = _read_file(user_id, "MEMORY.md")
        if current:
            current += "\n" + content
        else:
            current = content
        _write_file(user_id, "MEMORY.md", current)
        return {"success": True, "content": "Apuntes agregados a la memoria correctamente."}

    else:
        return {"error": f"Acción '{action}' no válida."}
