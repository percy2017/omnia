import httpx
import json


SCHEMA = {
    "type": "function",
    "function": {
        "name": "chatwoot",
        "description": "Gestión completa de Chatwoot: conversaciones, mensajes, contactos, reportes, inboxes y equipos. Permite consultar, crear y modificar datos del sistema de atención al cliente.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "get_conversations", "get_conversation", "toggle_status",
                        "assign_conversation", "toggle_priority", "add_labels",
                        "get_messages", "send_message",
                        "get_contacts", "search_contacts", "get_contact", "create_contact",
                        "get_account_reports", "conversation_metrics",
                        "get_inboxes", "get_teams",
                    ],
                    "description": "Operación a ejecutar",
                },
                "conversation_id": {
                    "type": "integer",
                    "description": "ID de la conversación (para get_conversation, get_messages, send_message, toggle_status, assign_conversation, toggle_priority, add_labels)",
                },
                "contact_id": {
                    "type": "integer",
                    "description": "ID del contacto (para get_contact, create_contact)",
                },
                "status": {
                    "type": "string",
                    "enum": ["open", "resolved", "pending", "snoozed"],
                    "description": "Estado de la conversación (para toggle_status, filtro en get_conversations)",
                },
                "assignee_type": {
                    "type": "string",
                    "enum": ["me", "unassigned", "all", "assigned"],
                    "description": "Filtro de asignación para get_conversations",
                },
                "search": {
                    "type": "string",
                    "description": "Término de búsqueda (para search_contacts, filtro q en get_conversations)",
                },
                "inbox_id": {
                    "type": "integer",
                    "description": "ID del inbox (filtro para get_conversations)",
                },
                "team_id": {
                    "type": "integer",
                    "description": "ID del equipo (filtro para get_conversations)",
                },
                "labels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de etiquetas (para add_labels, filtro en get_conversations)",
                },
                "content": {
                    "type": "string",
                    "description": "Contenido del mensaje (para send_message)",
                },
                "private": {
                    "type": "boolean",
                    "description": "Si el mensaje es una nota privada (para send_message)",
                },
                "contact_data": {
                    "type": "object",
                    "description": "Datos del contacto a crear (para create_contact). Ej: {'name': 'Juan', 'email': 'juan@email.com', 'phone_number': '+59172632128'}",
                },
                "assignee_id": {
                    "type": "integer",
                    "description": "ID del agente a asignar (para assign_conversation)",
                },
                "priority": {
                    "type": "string",
                    "enum": ["urgent", "high", "medium", "low", "none"],
                    "description": "Prioridad de la conversación (para toggle_priority)",
                },
                "report_type": {
                    "type": "string",
                    "description": "Tipo de reporte (para get_account_reports, ej: agent, inbox, team, label)",
                },
                "report_metric": {
                    "type": "string",
                    "description": "Métrica del reporte (para get_account_reports, ej: conversations_count, first_response_time, resolution_time)",
                },
                "date_from": {
                    "type": "string",
                    "description": "Fecha inicial para reportes (formato timestamp Unix, para get_account_reports)",
                },
                "date_to": {
                    "type": "string",
                    "description": "Fecha final para reportes (formato timestamp Unix, para get_account_reports)",
                },
                "page": {
                    "type": "integer",
                    "description": "Número de página para paginación (default 1)",
                },
                "sort": {
                    "type": "string",
                    "description": "Ordenamiento para contactos (para get_contacts). Ej: name, email, -name, -last_activity_at",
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


def _format_conversations(data: dict) -> str:
    payload = data.get("data", {}).get("payload", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not payload:
        return "No se encontraron conversaciones."
    lines = []
    meta = data.get("data", {}).get("meta", {}) if isinstance(data, dict) else {}
    for c in payload:
        sender = c.get("meta", {}).get("sender", {})
        assignee = c.get("meta", {}).get("assignee") or {}
        lines.append(
            f"--- Conversación ID {c.get('id', '—')} ---\n"
            f"Estado: {c.get('status', '—')}\n"
            f"Prioridad: {c.get('priority', '—') or '—'}\n"
            f"Asignado a: {assignee.get('name', assignee.get('email', 'Sin asignar'))}\n"
            f"Cliente: {sender.get('name', '—')} ({sender.get('email', sender.get('phone_number', '—'))})\n"
            f"Inbox ID: {c.get('inbox_id', '—')}\n"
            f"Etiquetas: {', '.join(c.get('labels', [])) if c.get('labels') else '—'}\n"
            f"No leídos: {c.get('unread_count', 0)}\n"
            f"Creado: {c.get('created_at', '—')}\n"
            + (f"Último mensaje: {c.get('last_non_activity_message', {}).get('content', '')[:200]}\n" if c.get("last_non_activity_message") else "")
        )
    summary = f"Total: {meta.get('all_count', len(payload))} | Mostrando {len(payload)}\n\n" if meta else ""
    return summary + "\n\n".join(lines)


def _format_conversation(data: dict) -> str:
    c = data if isinstance(data, dict) else {}
    sender = c.get("meta", {}).get("sender", {}) if isinstance(c.get("meta"), dict) else {}
    assignee = c.get("meta", {}).get("assignee") or {}
    messages = c.get("messages", [])
    msgs_text = ""
    if messages:
        msgs_text = "\n\nMensajes:\n" + "\n".join(
            f"  [{m.get('message_type', '?')}] {m.get('content', '')[:200]}" + (f" ({m.get('sender_type', '')})" if m.get("sender_type") else "")
            for m in messages[:10]
        )
        if len(messages) > 10:
            msgs_text += f"\n  ... y {len(messages) - 10} mensajes más"

    return (
        f"--- Conversación ID {c.get('id', '—')} ---\n"
        f"Estado: {c.get('status', '—')}\n"
        f"Prioridad: {c.get('priority', '—') or '—'}\n"
        f"UUID: {c.get('uuid', '—')}\n"
        f"Asignado a: {assignee.get('name', assignee.get('email', 'Sin asignar'))}\n"
        f"Cliente: {sender.get('name', '—')} ({sender.get('email', sender.get('phone_number', '—'))})\n"
        f"Inbox ID: {c.get('inbox_id', '—')}\n"
        f"Etiquetas: {', '.join(c.get('labels', [])) if c.get('labels') else '—'}\n"
        f"Estado: {'Silenciado' if c.get('muted') else 'Activo'}\n"
        f"No leídos: {c.get('unread_count', 0)}\n"
        f"Puede responder: {'Sí' if c.get('can_reply') else 'No'}\n"
        f"Creado: {c.get('created_at', '—')}\n"
        f"Actualizado: {c.get('updated_at', '—')}"
        + msgs_text
    )


def _format_messages(data: list) -> str:
    if not data:
        return "No se encontraron mensajes."
    lines = []
    for m in data[:20]:
        sender_type = m.get("sender_type", "?")
        sender_name = "—"
        sender = m.get("sender")
        if sender:
            sender_name = sender.get("name", sender.get("email", "—"))
        msg_type = {0: "incoming", 1: "outgoing", 2: "activity"}.get(m.get("message_type"), "?")
        private = " [PRIVADO]" if m.get("private") else ""
        lines.append(
            f"  [{msg_type}{private}] {m.get('content', '')[:300]}\n"
            f"    De: {sender_name} ({sender_type}) | {m.get('created_at', '—')}"
        )
    if len(data) > 20:
        lines.append(f"  ... y {len(data) - 20} mensajes más")
    return f"Total: {len(data)} mensajes\n\n" + "\n\n".join(lines)


def _format_contacts(data: dict) -> str:
    payload = data.get("payload", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not payload:
        return "No se encontraron contactos."
    lines = []
    meta = data.get("meta", {}) if isinstance(data, dict) else {}
    for c in payload[:20]:
        inboxes = c.get("contact_inboxes", [])
        inbox_names = []
        for ci in inboxes:
            ib = ci.get("inbox", {})
            if ib:
                inbox_names.append(ib.get("name", str(ib.get("id", "?"))))
        lines.append(
            f"--- Contacto ID {c.get('id', '—')} ---\n"
            f"Nombre: {c.get('name', '—')}\n"
            f"Email: {c.get('email', '—') or '—'}\n"
            f"Teléfono: {c.get('phone_number', '—') or '—'}\n"
            f"Bloqueado: {'Sí' if c.get('blocked') else 'No'}\n"
            f"Disponibilidad: {c.get('availability_status', '—')}\n"
            + (f"Inboxes: {', '.join(inbox_names)}\n" if inbox_names else "")
            + (f"Ciudad: {c.get('additional_attributes', {}).get('city', '—')}\n" if c.get("additional_attributes", {}).get("city") else "")
            + (f"País: {c.get('additional_attributes', {}).get('country', '—')}\n" if c.get("additional_attributes", {}).get("country") else "")
        )
    total = meta.get("count", len(payload))
    return f"Total: {total} contactos | Página {meta.get('current_page', 1)}\n\n" + "\n\n".join(lines)


def _format_contact(data: dict) -> str:
    c = data if isinstance(data, dict) else {}
    aa = c.get("additional_attributes", {}) or {}
    inboxes = c.get("contact_inboxes", [])
    inbox_text = ""
    for ci in inboxes:
        ib = ci.get("inbox", {})
        if ib:
            inbox_text += f"\n  - {ib.get('name', '?')} (ID: {ib.get('id', '?')}, canal: {ib.get('channel_type', '?')})"
    return (
        f"--- Contacto ID {c.get('id', '—')} ---\n"
        f"Nombre: {c.get('name', '—')}\n"
        f"Email: {c.get('email', '—') or '—'}\n"
        f"Teléfono: {c.get('phone_number', '—') or '—'}\n"
        f"Identificador: {c.get('identifier', '—') or '—'}\n"
        f"Bloqueado: {'Sí' if c.get('blocked') else 'No'}\n"
        f"Disponibilidad: {c.get('availability_status', '—') or '—'}\n"
        f"Ciudad: {aa.get('city', '—') or '—'}\n"
        f"País: {aa.get('country', '—') or '—'}\n"
        + (f"Inboxes:{inbox_text}" if inbox_text else "Inboxes: —")
    )


def _format_inboxes(data: list) -> str:
    if not data:
        return "No se encontraron inboxes."
    lines = []
    for i in data[:20]:
        lines.append(
            f"--- Inbox ID {i.get('id', '—')} ---\n"
            f"Nombre: {i.get('name', '—')}\n"
            f"Tipo canal: {i.get('channel_type', '—')}\n"
            f"Avatar: {i.get('avatar_url', '—') or '—'}"
        )
    return "\n\n".join(lines)


def _format_teams(data: list) -> str:
    if not data:
        return "No se encontraron equipos."
    lines = []
    for t in data[:20]:
        lines.append(
            f"--- Equipo ID {t.get('id', '—')} ---\n"
            f"Nombre: {t.get('name', '—')}\n"
            f"Descripción: {t.get('description', '—') or '—'}"
        )
    return "\n\n".join(lines)


def _format_reports(data: dict) -> str:
    if not data:
        return "No hay datos de reportes."
    return json.dumps(data, indent=2, ensure_ascii=False)[:2000]


FORMATTERS = {
    "get_conversations": _format_conversations,
    "get_conversation": _format_conversation,
    "get_messages": _format_messages,
    "send_message": _format_messages,
    "get_contacts": _format_contacts,
    "search_contacts": _format_contacts,
    "get_contact": _format_contact,
    "create_contact": _format_contact,
    "get_inboxes": _format_inboxes,
    "get_teams": _format_teams,
    "get_account_reports": _format_reports,
    "conversation_metrics": _format_reports,
}


async def _cw_request(method: str, url: str, token: str, json_data: dict = None, params: dict = None) -> tuple:
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.request(
                method, url,
                headers={
                    "api_access_token": token,
                    "Content-Type": "application/json",
                },
                json=json_data,
                params=params,
                timeout=60,
            )

            if resp.status_code == 401:
                return None, _format_error("Token de acceso Chatwoot inválido. Verifica el token en Profile Settings.")
            if resp.status_code == 403:
                return None, _format_error("Acceso denegado. No tienes permisos para esta acción.")
            if resp.status_code == 404:
                return None, _format_error("Recurso no encontrado en Chatwoot.")
            if resp.status_code == 422 or resp.status_code == 400:
                err = resp.json()
                msg = err.get("description", "Solicitud inválida")
                errors = err.get("errors", [])
                if errors:
                    if isinstance(errors, list):
                        detail = "; ".join(f"{e.get('field', '')}: {e.get('message', str(e))}" for e in errors[:3])
                        msg += f" ({detail})"
                    elif isinstance(errors, dict):
                        detail = "; ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in list(errors.items())[:3])
                        msg += f" ({detail})"
                return None, _format_error(msg)

            resp.raise_for_status()
            data = resp.json() if resp.text else {}
            return resp, data

        except httpx.TimeoutException:
            return None, _format_error("Chatwoot no respondió a tiempo. Verifica la URL del servidor.")
        except httpx.HTTPStatusError as e:
            return None, _format_error(f"Error HTTP {e.response.status_code} en Chatwoot.")
        except httpx.RequestError:
            return None, _format_error("No se pudo conectar con Chatwoot. Verifica la URL.")
        except Exception as e:
            return None, _format_error(f"Error en Chatwoot: {str(e)}")


async def execute(
    base_url: str = None,
    apikey: str = None,
    account_id: str = None,
    action: str = None,
    conversation_id: int = None,
    contact_id: int = None,
    status: str = None,
    assignee_type: str = None,
    search: str = None,
    inbox_id: int = None,
    team_id: int = None,
    labels: list = None,
    content: str = None,
    private: bool = None,
    contact_data: dict = None,
    assignee_id: int = None,
    priority: str = None,
    report_type: str = None,
    report_metric: str = None,
    date_from: str = None,
    date_to: str = None,
    page: int = 1,
    sort: str = None,
) -> dict:
    if not action:
        return _format_error("Se requiere action.")

    if action not in [e for e in [
        "get_conversations", "get_conversation", "toggle_status",
        "assign_conversation", "toggle_priority", "add_labels",
        "get_messages", "send_message",
        "get_contacts", "search_contacts", "get_contact", "create_contact",
        "get_account_reports", "conversation_metrics",
        "get_inboxes", "get_teams",
    ]]:
        return _format_error(f"Acción '{action}' no válida.")

    if not base_url or not apikey or not account_id:
        return _format_error("Se requiere baseUrl, token y accountId para Chatwoot.")

    base = base_url.rstrip("/")
    aid = account_id
    token = apikey
    api_base = f"{base}/api/v1/accounts/{aid}"

    if action == "get_conversations":
        params = {"page": page}
        if status:
            params["status"] = status
        if assignee_type:
            params["assignee_type"] = assignee_type
        if search:
            params["q"] = search
        if inbox_id:
            params["inbox_id"] = inbox_id
        if team_id:
            params["team_id"] = team_id
        if labels:
            params["labels"] = ",".join(labels) if isinstance(labels, list) else labels
        resp, data = await _cw_request("GET", f"{api_base}/conversations", token, params=params)

    elif action == "get_conversation":
        if not conversation_id:
            return _format_error("Se requiere conversation_id.")
        resp, data = await _cw_request("GET", f"{api_base}/conversations/{conversation_id}", token)

    elif action == "toggle_status":
        if not conversation_id or not status:
            return _format_error("Se requiere conversation_id y status.")
        resp, data = await _cw_request("POST", f"{api_base}/conversations/{conversation_id}/toggle_status", token, json_data={"status": status})

    elif action == "assign_conversation":
        if not conversation_id:
            return _format_error("Se requiere conversation_id.")
        body = {}
        if assignee_id:
            body["assignee_id"] = assignee_id
        if team_id:
            body["team_id"] = team_id
        resp, data = await _cw_request("POST", f"{api_base}/conversations/{conversation_id}/assignments", token, json_data=body)

    elif action == "toggle_priority":
        if not conversation_id or not priority:
            return _format_error("Se requiere conversation_id y priority.")
        resp, data = await _cw_request("POST", f"{api_base}/conversations/{conversation_id}/toggle_priority", token, json_data={"priority": priority})

    elif action == "add_labels":
        if not conversation_id or not labels:
            return _format_error("Se requiere conversation_id y labels.")
        resp, data = await _cw_request("POST", f"{api_base}/conversations/{conversation_id}/labels", token, json_data={"labels": labels})

    elif action == "get_messages":
        if not conversation_id:
            return _format_error("Se requiere conversation_id.")
        resp, data = await _cw_request("GET", f"{api_base}/conversations/{conversation_id}/messages", token)

    elif action == "send_message":
        if not conversation_id or not content:
            return _format_error("Se requiere conversation_id y content.")
        body = {"content": content}
        if private is not None:
            body["private"] = private
        resp, data = await _cw_request("POST", f"{api_base}/conversations/{conversation_id}/messages", token, json_data=body)

    elif action in ("get_contacts",):
        params = {"page": page}
        if sort:
            params["sort"] = sort
        resp, data = await _cw_request("GET", f"{api_base}/contacts", token, params=params)

    elif action == "search_contacts":
        if not search:
            return _format_error("Se requiere search para search_contacts.")
        resp, data = await _cw_request("GET", f"{api_base}/contacts/search", token, params={"q": search})

    elif action == "get_contact":
        if not contact_id:
            return _format_error("Se requiere contact_id.")
        resp, data = await _cw_request("GET", f"{api_base}/contacts/{contact_id}", token)

    elif action == "create_contact":
        if not contact_data:
            return _format_error("Se requiere contact_data para create_contact.")
        resp, data = await _cw_request("POST", f"{api_base}/contacts", token, json_data=contact_data)

    elif action == "get_account_reports":
        params = {}
        if report_type:
            params["type"] = report_type
        if report_metric:
            params["metric"] = report_metric
        if date_from:
            params["date_from"] = date_from
        if date_to:
            params["date_to"] = date_to
        resp, data = await _cw_request("GET", f"{api_base}/reports", token, params=params)

    elif action == "conversation_metrics":
        resp, data = await _cw_request("GET", f"{api_base}/reports/conversation_metrics", token)

    elif action == "get_inboxes":
        resp, data = await _cw_request("GET", f"{api_base}/inboxes", token)

    elif action == "get_teams":
        resp, data = await _cw_request("GET", f"{api_base}/teams", token)

    else:
        return _format_error(f"Acción '{action}' no implementada.")

    if resp is None:
        return data

    formatter = FORMATTERS.get(action)
    content_text = formatter(data) if formatter else (str(data)[:1000] if data else "Operación exitosa.")

    if action in ("toggle_status", "assign_conversation", "toggle_priority", "add_labels"):
        content_text = f"Operación exitosa: {action}\n\n" + content_text

    return _build_result(True, content_text, action)
