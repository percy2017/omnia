import httpx
import json
import base64


SCHEMA = {
    "type": "function",
    "function": {
        "name": "evolution",
        "description": "Gestión completa de WhatsApp a través de Evolution API. Permite enviar mensajes, gestionar instancias, chats, grupos y configuraciones de WhatsApp Business.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "get_info", "connection_state", "connect", "logout", "fetch_instances",
                        "send_text", "send_media", "send_audio", "send_sticker",
                        "send_location", "send_contact", "send_buttons", "send_list",
                        "send_poll", "send_reaction", "send_status",
                        "find_chats", "find_messages", "send_presence",
                        "mark_as_read", "check_whatsapp", "fetch_profile",
                        "fetch_groups", "create_group", "find_participants",
                        "get_settings", "set_webhook",
                    ],
                    "description": "Operación a ejecutar",
                },
                "instance": {
                    "type": "string",
                    "description": "Nombre de la instancia de WhatsApp (ej. mi-instancia). Se obtiene listando las instancias con fetch_instances. Requerido para enviar mensajes, gestionar grupos, etc.",
                },
                "number": {
                    "type": "string",
                    "description": "Número de teléfono con código de país (ej. 59172632128). Usado para enviar mensajes, verificar WhatsApp, etc.",
                },
                "text": {
                    "type": "string",
                    "description": "Texto del mensaje a enviar (para send_text, caption de send_media)",
                },
                "media_url": {
                    "type": "string",
                    "description": "URL o base64 del archivo multimedia (para send_media, send_audio, send_sticker)",
                },
                "media_type": {
                    "type": "string",
                    "enum": ["image", "video", "document", "audio"],
                    "description": "Tipo de archivo multimedia (para send_media)",
                },
                "file_name": {
                    "type": "string",
                    "description": "Nombre del archivo (para send_media, ej. imagen.png, doc.pdf)",
                },
                "mimetype": {
                    "type": "string",
                    "description": "Tipo MIME del archivo (para send_media, ej. image/png, application/pdf)",
                },
                "latitude": {
                    "type": "number",
                    "description": "Latitud de la ubicación (para send_location)",
                },
                "longitude": {
                    "type": "number",
                    "description": "Longitud de la ubicación (para send_location)",
                },
                "location_name": {
                    "type": "string",
                    "description": "Nombre del lugar (para send_location)",
                },
                "address": {
                    "type": "string",
                    "description": "Dirección del lugar (para send_location, create_group description)",
                },
                "contact_name": {
                    "type": "string",
                    "description": "Nombre completo del contacto (para send_contact)",
                },
                "contact_phone": {
                    "type": "string",
                    "description": "Teléfono del contacto sin formato (para send_contact, ej. 59172632128)",
                },
                "group_jid": {
                    "type": "string",
                    "description": "JID del grupo (ej. 120363295648424210@g.us). Usado para find_participants",
                },
                "group_subject": {
                    "type": "string",
                    "description": "Nombre del grupo (para create_group)",
                },
                "participants": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de números para agregar al grupo (para create_group)",
                },
                "poll_question": {
                    "type": "string",
                    "description": "Pregunta de la encuesta (para send_poll)",
                },
                "poll_options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Opciones de la encuesta (para send_poll)",
                },
                "reaction_emoji": {
                    "type": "string",
                    "description": "Emoji para la reacción (para send_reaction, ej. 🚀 👍 ❤️)",
                },
                "message_id": {
                    "type": "string",
                    "description": "ID del mensaje a reaccionar (para send_reaction)",
                },
                "button_title": {
                    "type": "string",
                    "description": "Título del mensaje con botones (para send_buttons)",
                },
                "button_description": {
                    "type": "string",
                    "description": "Descripción del mensaje con botones (para send_buttons)",
                },
                "buttons": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Lista de botones. Cada uno: {title: 'reply', displayText: 'Texto', id: 'btn1'} (para send_buttons)",
                },
                "list_title": {
                    "type": "string",
                    "description": "Título de la lista (para send_list)",
                },
                "list_description": {
                    "type": "string",
                    "description": "Descripción de la lista (para send_list)",
                },
                "list_button_text": {
                    "type": "string",
                    "description": "Texto del botón de la lista (para send_list)",
                },
                "list_sections": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Secciones de la lista. Cada una: {title: 'Sección', rows: [{title: 'Opción', description: '...', rowId: 'opt1'}]} (para send_list)",
                },
                "webhook_url": {
                    "type": "string",
                    "description": "URL del webhook (para set_webhook)",
                },
                "enable_webhook": {
                    "type": "boolean",
                    "description": "Habilitar webhook (para set_webhook)",
                },
                "webhook_events": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Eventos del webhook (para set_webhook). Ej: ['MESSAGES_UPSERT', 'QRCODE_UPDATED', 'CONNECTION_UPDATE']",
                },
            },
            "required": ["action"],
        },
    },
}


def _build_result(success: bool, content: str, action: str, **extra) -> dict:
    result = {"success": success, "content": content, "action": action}
    result.update(extra)
    return result


def _format_error(msg: str) -> dict:
    return {"error": msg}


def _format_info(data: dict) -> str:
    return (
        f"--- Información de Evolution API ---\n"
        f"Estado: {data.get('status', '—')}\n"
        f"Mensaje: {data.get('message', '—')}\n"
        f"Versión: {data.get('version', '—')}\n"
        f"Swagger: {data.get('swagger', '—')}\n"
        f"Manager: {data.get('manager', '—')}\n"
        f"Documentación: {data.get('documentation', '—')}"
    )


def _format_connection_state(data: dict) -> str:
    inst = data.get("instance", data)
    return (
        f"--- Estado de Conexión ---\n"
        f"Instancia: {inst.get('instanceName', '—')}\n"
        f"Estado: {inst.get('state', '—')}"
    )


def _format_instances(data: list) -> str:
    if not data:
        return "No hay instancias."
    lines = []
    for item in data:
        inst = item if isinstance(item, dict) else {}
        msgs = inst.get("_count", {})
        if isinstance(msgs, dict):
            msg_count = msgs.get("Message", 0)
            chat_count = msgs.get("Chat", 0)
            contact_count = msgs.get("Contact", 0)
        else:
            msg_count = chat_count = contact_count = 0
        created = (inst.get("createdAt") or "")[:10]
        lines.append(
            f"--- Instancia: {inst.get('name', '—')} ---\n"
            f"ID: {inst.get('id', '—')}\n"
            f"Estado conexión: {inst.get('connectionStatus', '—')}\n"
            f"Dueño JID: {inst.get('ownerJid', '—')}\n"
            f"Nombre perfil: {inst.get('profileName', '—')}\n"
            f"Integración: {inst.get('integration', '—')}\n"
            f"Token: {inst.get('token', '—')}\n"
            f"Creada: {created}\n"
            f"Mensajes: {msg_count} | Chats: {chat_count} | Contactos: {contact_count}"
        )
    return "\n\n".join(lines)


def _format_sent_message(data: dict) -> str:
    key = data.get("key", {})
    return (
        f"--- Mensaje Enviado ---\n"
        f"ID: {key.get('id', '—')}\n"
        f"Para: {key.get('remoteJid', '—')}\n"
        f"De mí: {'Sí' if key.get('fromMe') else 'No'}\n"
        f"Timestamp: {data.get('messageTimestamp', '—')}\n"
        f"Estado: {data.get('status', '—')}"
    )


def _format_groups(data: list) -> str:
    if not data:
        return "No se encontraron grupos."
    lines = []
    for g in data:
        lines.append(
            f"--- Grupo: {g.get('subject', '—')} ---\n"
            f"JID: {g.get('id', '—')}\n"
            f"Tamaño: {g.get('size', 0)} miembros\n"
            f"Creado: {g.get('creation', '—')}\n"
            f"Dueño: {g.get('owner', '—')}\n"
            f"Descripción: {g.get('desc', '—') or '—'}\n"
            f"Restringido: {'Sí' if g.get('restrict') else 'No'}\n"
            f"Solo admins: {'Sí' if g.get('announce') else 'No'}"
        )
    return "\n\n".join(lines)


def _format_participants(data: dict) -> str:
    participants = data.get("participants", [])
    if not participants:
        return "No se encontraron participantes."
    lines = []
    for p in participants:
        lines.append(f"  - {p.get('id', '—')} (admin: {p.get('admin', 'no')})")
    return f"Total: {len(participants)} participantes\n" + "\n".join(lines)


def _format_settings(data: dict) -> str:
    return (
        f"--- Configuración de Instancia ---\n"
        f"Rechazar llamadas: {'Sí' if data.get('reject_call') else 'No'}\n"
        f"Ignorar grupos: {'Sí' if data.get('groups_ignore') else 'No'}\n"
        f"Siempre online: {'Sí' if data.get('always_online') else 'No'}\n"
        f"Leer mensajes: {'Sí' if data.get('read_messages') else 'No'}\n"
        f"Estado de lectura: {'Sí' if data.get('read_status') else 'No'}\n"
        f"Sincronizar historial: {'Sí' if data.get('sync_full_history') else 'No'}"
    )


FORMATTERS = {
    "get_info": _format_info,
    "connection_state": _format_connection_state,
    "fetch_instances": _format_instances,
    "send_text": _format_sent_message,
    "send_media": _format_sent_message,
    "send_audio": _format_sent_message,
    "send_sticker": _format_sent_message,
    "send_location": _format_sent_message,
    "send_contact": _format_sent_message,
    "send_buttons": _format_sent_message,
    "send_list": _format_sent_message,
    "send_poll": _format_sent_message,
    "send_reaction": _format_sent_message,
    "send_status": _format_sent_message,
    "fetch_groups": _format_groups,
    "find_participants": _format_participants,
    "get_settings": _format_settings,
}

ENDPOINTS = {
    "get_info": "/",
    "connection_state": "/instance/connectionState",
    "connect": "/instance/connect",
    "logout": "/instance/logout",
    "fetch_instances": "/instance/fetchInstances",
    "send_text": "/message/sendText",
    "send_media": "/message/sendMedia",
    "send_audio": "/message/sendWhatsAppAudio",
    "send_sticker": "/message/sendSticker",
    "send_location": "/message/sendLocation",
    "send_contact": "/message/sendContact",
    "send_buttons": "/message/sendButtons",
    "send_list": "/message/sendList",
    "send_poll": "/message/sendPoll",
    "send_reaction": "/message/sendReaction",
    "send_status": "/message/sendStatus",
    "find_chats": "/chat/findChats",
    "find_messages": "/chat/findMessages",
    "send_presence": "/chat/sendPresence",
    "mark_as_read": "/chat/markMessageAsRead",
    "check_whatsapp": "/chat/whatsappNumbers",
    "fetch_profile": "/chat/fetchProfile",
    "fetch_groups": "/group/fetchAllGroups",
    "create_group": "/group/create",
    "find_participants": "/group/participants",
    "get_settings": "/settings/find",
    "set_webhook": "/webhook/set",
}

# Actions that use GET instead of POST
GET_ACTIONS = {"get_info", "connection_state", "fetch_instances", "fetch_groups", "find_participants", "get_settings"}

# Actions that use instance in path
INSTANCE_ACTIONS = {
    "connection_state", "connect", "logout",
    "send_text", "send_media", "send_audio", "send_sticker",
    "send_location", "send_contact", "send_buttons", "send_list",
    "send_poll", "send_reaction", "send_status",
    "find_chats", "find_messages", "send_presence",
    "mark_as_read", "check_whatsapp", "fetch_profile",
    "fetch_groups", "create_group", "find_participants",
    "get_settings", "set_webhook",
}

# Actions that return lists
LIST_ACTIONS = {"fetch_instances", "fetch_groups", "find_chats"}


async def _evo_request(method: str, url: str, apikey: str, json_data: dict = None, params: dict = None) -> tuple:
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.request(
                method, url,
                headers={
                    "apikey": apikey,
                    "Content-Type": "application/json",
                    "User-Agent": "OmniaGateway/1.0",
                },
                json=json_data,
                params=params,
                timeout=60,
            )

            if resp.status_code == 401 or resp.status_code == 403:
                return None, _format_error("API key de Evolution inválida. Verifica el apikey.")
            if resp.status_code == 404:
                err = resp.json()
                msgs = err.get("response", {}).get("message", [])
                msg = "; ".join(msgs) if msgs else "Instancia no encontrada."
                return None, _format_error(msg)

            resp.raise_for_status()
            data = resp.json() if resp.text else {}
            return resp, data

        except httpx.TimeoutException:
            return None, _format_error("Evolution API no respondió a tiempo. Verifica la URL del servidor.")
        except httpx.HTTPStatusError as e:
            return None, _format_error(f"Error HTTP {e.response.status_code} en Evolution API.")
        except httpx.RequestError:
            return None, _format_error("No se pudo conectar con Evolution API. Verifica la URL del servidor.")
        except Exception as e:
            return None, _format_error(f"Error en Evolution API: {str(e)}")


async def execute(
    server_url: str,
    apikey: str,
    action: str,
    instance: str = None,
    number: str = None,
    text: str = None,
    media_url: str = None,
    media_type: str = None,
    file_name: str = None,
    mimetype: str = None,
    latitude: float = None,
    longitude: float = None,
    location_name: str = None,
    address: str = None,
    contact_name: str = None,
    contact_phone: str = None,
    group_jid: str = None,
    group_subject: str = None,
    participants: list = None,
    poll_question: str = None,
    poll_options: list = None,
    reaction_emoji: str = None,
    message_id: str = None,
    button_title: str = None,
    button_description: str = None,
    buttons: list = None,
    list_title: str = None,
    list_description: str = None,
    list_button_text: str = None,
    list_sections: list = None,
    webhook_url: str = None,
    enable_webhook: bool = None,
    webhook_events: list = None,
) -> dict:
    endpoint = ENDPOINTS.get(action)
    if not endpoint:
        return _format_error(f"Acción '{action}' no válida.")

    base_url = server_url.rstrip("/")
    method = "GET" if action in GET_ACTIONS else "POST"
    url = f"{base_url}{endpoint}"

    if action in INSTANCE_ACTIONS:
        if not instance:
            return _format_error("Se requiere instance (nombre de la instancia) para esta acción.")
        url = f"{url}/{instance}"

    json_data = None
    params = None

    if action == "get_info":
        pass

    elif action == "connect":
        params = {}
        if number:
            params["number"] = number

    elif action == "check_whatsapp":
        if not number:
            return _format_error("Se requiere number para check_whatsapp.")
        json_data = {"numbers": [number]}

    elif action == "fetch_groups":
        params = {"getParticipants": "true"}

    elif action == "find_participants":
        if not group_jid:
            return _format_error("Se requiere group_jid para find_participants.")
        params = {"groupJid": group_jid}

    elif action == "create_group":
        if not group_subject:
            return _format_error("Se requiere group_subject para create_group.")
        if not participants:
            return _format_error("Se requiere participants para create_group.")
        json_data = {
            "subject": group_subject,
            "description": address or "",
            "participants": participants,
        }

    elif action == "fetch_profile":
        if not number:
            return _format_error("Se requiere number para fetch_profile.")
        json_data = {"number": number}

    elif action == "send_text":
        if not number or not text:
            return _format_error("Se requiere number y text para send_text.")
        json_data = {"number": number, "text": text}

    elif action == "send_media":
        if not number or not media_url:
            return _format_error("Se requiere number y media_url para send_media.")
        json_data = {
            "number": number,
            "media": media_url,
            "mediatype": media_type or "image",
            "mimetype": mimetype or "image/png",
            "caption": text or "",
            "fileName": file_name or "media.png",
        }

    elif action == "send_audio":
        if not number or not media_url:
            return _format_error("Se requiere number y media_url para send_audio.")
        json_data = {"number": number, "audio": media_url}

    elif action == "send_sticker":
        if not number or not media_url:
            return _format_error("Se requiere number y media_url para send_sticker.")
        json_data = {"number": number, "sticker": media_url}

    elif action == "send_location":
        if not number or latitude is None or longitude is None:
            return _format_error("Se requiere number, latitude y longitude para send_location.")
        json_data = {
            "number": number,
            "name": location_name or "",
            "address": address or "",
            "latitude": latitude,
            "longitude": longitude,
        }

    elif action == "send_contact":
        if not number or not contact_name or not contact_phone:
            return _format_error("Se requiere number, contact_name y contact_phone para send_contact.")
        json_data = {
            "number": number,
            "contact": [{
                "fullName": contact_name,
                "wuid": contact_phone,
                "phoneNumber": contact_phone,
            }],
        }

    elif action == "send_poll":
        if not number or not poll_question or not poll_options:
            return _format_error("Se requiere number, poll_question y poll_options para send_poll.")
        json_data = {
            "number": number,
            "name": poll_question,
            "selectableCount": 1,
            "values": poll_options,
        }

    elif action == "send_reaction":
        if not number or not message_id or not reaction_emoji:
            return _format_error("Se requiere number, message_id y reaction_emoji para send_reaction.")
        json_data = {
            "key": {
                "remoteJid": f"{number}@s.whatsapp.net",
                "fromMe": True,
                "id": message_id,
            },
            "reaction": reaction_emoji,
        }

    elif action == "send_buttons":
        if not number or not button_title or not buttons:
            return _format_error("Se requiere number, button_title y buttons para send_buttons.")
        json_data = {
            "number": number,
            "title": button_title,
            "description": button_description or "",
            "footer": "",
            "buttons": buttons,
        }

    elif action == "send_list":
        if not number or not list_title or not list_sections:
            return _format_error("Se requiere number, list_title y list_sections para send_list.")
        json_data = {
            "number": number,
            "title": list_title,
            "description": list_description or "",
            "buttonText": list_button_text or "Ver opciones",
            "footerText": "",
            "values": list_sections,
        }

    elif action == "send_status":
        if not text:
            return _format_error("Se requiere text para send_status.")
        json_data = {"status": text}

    elif action == "mark_as_read":
        if not number or not message_id:
            return _format_error("Se requiere number y message_id para mark_as_read.")
        json_data = {
            "readMessages": [{
                "remoteJid": f"{number}@s.whatsapp.net",
                "fromMe": False,
                "id": message_id,
            }]
        }

    elif action == "send_presence":
        if not number:
            return _format_error("Se requiere number para send_presence.")
        json_data = {
            "number": number,
            "options": {"presence": "composing", "delay": 1000},
        }

    elif action == "set_webhook":
        if not webhook_url:
            return _format_error("Se requiere webhook_url para set_webhook.")
        json_data = {
            "url": webhook_url,
            "enabled": enable_webhook if enable_webhook is not None else True,
            "webhookByEvents": webhook_url is not None,
            "webhookBase64": False,
            "events": webhook_events or ["MESSAGES_UPSERT", "QRCODE_UPDATED", "CONNECTION_UPDATE"],
        }

    resp, data = await _evo_request(method, url, apikey, json_data=json_data, params=params)
    if resp is None:
        return data

    formatter = FORMATTERS.get(action)
    if formatter:
        if isinstance(data, list):
            content = formatter(data)
        else:
            content = formatter(data)
    else:
        content = str(data)[:500] if data else "Operación exitosa."

    is_list = action in LIST_ACTIONS
    summary = f"Total: {len(data)} resultados\n\n" if is_list and isinstance(data, list) else ""

    return _build_result(True, summary + content, action)
