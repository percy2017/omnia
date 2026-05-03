# Omnia Gateway

API Gateway inteligente con soporte para herramientas (tools) e integraciones externas. Construido con FastAPI + LLMs.

**Repo:** https://github.com/percy2017/omnia

## Stack

- **Framework:** FastAPI + async SQLAlchemy/SQLModel
- **Base de datos:** SQLite via aiosqlite
- **LLM:** Ollama API compatible
- **Streaming:** SSE (text/event-stream)

## Endpoints públicos

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `POST` | `/v1/register` | No | Crear usuario y obtener API key |
| `POST` | `/v1/check-email` | No | Verificar si el email existe |
| `GET` | `/v1/plans` | No | Listar planes disponibles |
| `GET` | `/v1/profile` | Bearer | Perfil, plan y uso del mes |
| `PUT` | `/v1/profile` | Bearer | Actualizar datos del perfil |
| `PUT` | `/v1/profile/plan` | Bearer | Cambiar de plan |
| `POST` | `/v1/chat/completions` | Bearer | Chat síncrono o streaming |
| `GET` | `/v1/conversation` | Bearer | Historial de conversación |
| `GET` | `/v1/conversation/export` | Bearer | Exportar historial (JSON/CSV) |
| `DELETE` | `/v1/conversation` | Bearer | Limpiar historial |

## Tools disponibles

| Tool | Tipo | Descripción |
|------|------|-------------|
| `webfetch` | Interna | Obtiene contenido de URLs y lo convierte a markdown/text/html |
| `woocommerce` | Integración | CRUD completo de WooCommerce: productos, órdenes, clientes, cupones, atributos, tags, reseñas, reembolsos, impuestos, reportes |
| `evolution` | Integración | Gestión de WhatsApp via Evolution API: mensajes, instancias, grupos, chats, webhooks |
| `chatwoot` | Integración | Gestión de Chatwoot: conversaciones, mensajes, contactos, reportes, inboxes, equipos |
| `memory` | Interna | Memoria de largo plazo del usuario: perfil (USER.md) y memoria de conversaciones (MEMORY.md) |

### Integraciones

Las credenciales de integraciones se envían en el campo `integrations` del request, no en los mensajes. El backend las inyecta directamente a la tool — el LLM nunca ve las credenciales.

```json
{
  "messages": [
    { "role": "system", "content": "Eres un asistente..." },
    { "role": "user", "content": "mensaje del usuario" }
  ],
  "integrations": {
    "woocommerce": {
      "siteUrl": "https://mitienda.com",
      "consumerKey": "ck_xxx",
      "consumerSecret": "cs_xxx"
    },
    "evolution": {
      "serverUrl": "https://evo.example.com",
      "apikey": "token123"
    }
  }
}
```

## Contexto inteligente

- El historial se gestiona en DB. El cliente solo envía el último mensaje.
- Fecha/hora UTC y datos del usuario se inyectan automáticamente en cada request.
- USER.md (perfil) y MEMORY.md (memoria) se inyectan como contexto al LLM.
- Cuando el contexto alcanza el 80% del límite del modelo, se recorta al 40%.
- Los pares eliminados se resumen por el LLM y se guardan en MEMORY.md.
- La DB conserva el historial completo del usuario.

## Administración

Panel SQLAdmin en `/dashboard` con login `admin` / `omnia2024!`. CRUD completo de usuarios, planes, proveedores LLM, configuración global, conversaciones y logs de uso.

## Ejecución

El servicio se ejecuta via systemd con autorecarga:

```bash
sudo systemctl start omnia
sudo systemctl stop omnia
sudo systemctl restart omnia
journalctl -u omnia -n 50 -f
```
