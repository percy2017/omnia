# Omnia Gateway — Agent Notes

Single-package FastAPI app. No tests, no lint, no CI. Todo debe funcionar sin errores. API y cliente (Next.js) hechos a medida.

**Repo:** https://github.com/percy2017/omnia

## Run

```bash
# El servicio corre via systemd (se inicia solo al arrancar)
sudo systemctl start omnia      # iniciar
sudo systemctl stop omnia       # detener
sudo systemctl restart omnia    # reiniciar
sudo systemctl status omnia     # ver estado
journalctl -u omnia -n 50 -f    # ver logs

# Los cambios se recargan automáticamente (--reload mode)
```

DB auto-initializes via `lifespan`. Variables de entorno via `.env` en la raíz del proyecto (cargado con `dotenv` desde `db/config.py`).

## Stack & Auth

- **Framework:** FastAPI + async SQLAlchemy/SQLModel. **DB:** SQLite via `aiosqlite` (`db/omnia.db`).
- **Upstream:** LLMs via HTTP (`httpx`). Each **Provider** has its own LLM and endpoint.
- **Streaming:** SSE (`text/event-stream`), ends with `data: [DONE]\n\n`.
- **Public API (`/v1/*`):** `Authorization: Bearer sk-omnia-<key>` or `x-api-key` header.
- **Admin:** SQLAdmin at `/dashboard`, login form with `admin`/`omnia2024!`. Full CRUD: Users, Plans, Providers, Config, Conversations, Usage logs.
- **Not OpenAI-compatible.** Custom response shape with `thinking` field.

## Endpoints públicos

| Método | Path | Auth | Descripción |
|--------|------|------|-------------|
| `POST` | `/v1/register` | No | Crear usuario y obtener API key |
| `POST` | `/v1/check-email` | No | Verificar si email existe (devuelve user + plan si existe) |
| `GET` | `/v1/plans` | No | Listar planes disponibles |
| `GET` | `/v1/profile` | Bearer | Perfil, plan y tokens del mes |
| `PUT` | `/v1/profile` | Bearer | Actualizar nombre, email, teléfono |
| `PUT` | `/v1/profile/plan` | Bearer | Cambiar de plan |
| `POST` | `/v1/chat/completions` | Bearer | Chat sync o streaming |
| `GET` | `/v1/conversation` | Bearer | Historial de conversación |
| `GET` | `/v1/conversation/export` | Bearer | Exportar historial (JSON o CSV) |
| `DELETE` | `/v1/conversation` | Bearer | Limpiar historial |

## Architecture

- 1 User → 1 Plan (tokens/mes, se recargan cada mes calendario)
- 1 Provider = 1 LLM endpoint. Failover por prioridad ascendente.
- **Historial gestionado en DB (`Conversation`)**. El cliente solo envía el último mensaje. El backend arma el payload completo desde la DB.
- **Contexto inteligente**: si el historial supera el 80% del `context_length` del proveedor, se recorta al 40%. Los pares eliminados se resumen por el LLM y se guardan en `MEMORY.md`. El summary se inyecta automáticamente en el siguiente request. La DB conserva el historial completo.
- **Configuración global** (`GlobalConfig`): system_prompt, temperature, stream. Se configura desde el dashboard. Si el cliente no envía system prompt, se inyecta el global.
- **Contexto inyectado automáticamente** en cada request: fecha/hora UTC + nombre/ID del usuario (como segundo mensaje `system` después del prompt).
- **Tool calling interno**: `webfetch` (interna), `woocommerce`, `evolution`, `chatwoot` (integraciones). Sin límite de turnos. Todos los tokens se contabilizan. La respuesta del chat incluye `history` con thinking, tool_calls y resultados de cada turno.
- **Integraciones**: el cliente envía credenciales en el campo `integrations` del request (no en messages). El backend las inyecta directamente a la tool — el LLM nunca ve las credenciales.
- **Logging estructurado** con `logging.getLogger("omnia.*")`. Cada request, tool call y error se loggean con nivel INFO/WARNING.
- Custom JSON format (not OpenAI-compatible).

## Directory structure

```
omnia/
├── main.py                 # App factory, lifespan, SQLAdmin, router wiring, logging, exception handler global
├── db/
│   ├── config.py           # Env settings (DB_URL, admin creds, fallback plans)
│   ├── database.py         # Async engine + session factory
│   ├── dependencies.py     # API-key auth + quota enforcement
│   ├── models.py           # SQLModel tables (Plan, User, Provider, Conversation, UsageLog, GlobalConfig, File)
│   ├── schemas.py          # Pydantic request/response models + IntegrationCredentials
│   └── omnia.db            # SQLite database file
├── routers/
│   ├── chat.py             # /v1/chat/completions (sync + SSE, history, trimming, tool calling loop, contexto inyectado)
│   ├── profile.py          # /v1/profile
│   ├── public.py           # /v1/register, /v1/profile/plan
│   ├── conversation.py     # /v1/conversation (GET/DELETE)
│   └── admin/              # /api/admin CRUD (split into modules)
│       ├── __init__.py
│       ├── users.py        # Users CRUD
│       ├── plans.py        # Plans CRUD
│       ├── providers.py    # Providers CRUD + ollama-models endpoint
│       ├── usage.py        # Usage endpoint
│       ├── conversation.py # Conversation endpoint (admin)
│       ├── config.py       # Global config GET/PUT
│       └── stats.py        # Dashboard stats
├── tools/
│   ├── __init__.py         # Tool registry (REGISTRY, TOOLS_SCHEMAS, execute_tool(name, args, context))
│   ├── webfetch.py         # Tool interna: fetches URLs, converts to markdown/text/html
│   ├── woocommerce.py      # Tool integración: CRUD completo WooCommerce (productos, órdenes, clientes, cupones, atributos, tags, reseñas, reembolsos, impuestos, reportes)
│   ├── evolution.py        # Tool integración: WhatsApp via Evolution API (mensajes, instancias, grupos, chats, config)
│   ├── chatwoot.py         # Tool integración: Chatwoot (conversaciones, mensajes, contactos, reportes, inboxes, equipos)
│   └── memory.py           # Tool interna: gestiona USER.md (perfil) y MEMORY.md (memoria de largo plazo)
├── services/
│   └── ollama.py           # Raw LLM calls (sync + stream) with error handling
└── templates/sqladmin/     # Custom admin views (provider edit, user details, global config)
```

## WooCommerce Tool (`woocommerce`)

Tool completa para WooCommerce v3 REST API. Las credenciales (`site_url`, `consumer_key`, `consumer_secret`) se inyectan desde `integrations` en el request — el LLM nunca las maneja.

| Categoría | Acciones CRUD |
|-----------|---------------|
| **Productos** | `get_products`, `get_product`, `get_product_variations`, `create_product`, `update_product`, `delete_product` |
| **Órdenes** | `get_orders`, `get_order`, `create_order`, `update_order`, `delete_order`, `get_order_refunds`, `create_refund` |
| **Clientes** | `get_customers`, `get_customer`, `create_customer`, `update_customer`, `delete_customer` |
| **Cupones** | `get_coupons`, `get_coupon`, `create_coupon`, `update_coupon`, `delete_coupon` |
| **Atributos** | `get_attributes`, `get_attribute`, `create_attribute`, `update_attribute`, `delete_attribute` |
| **Tags** | `get_tags`, `get_tag`, `create_tag`, `update_tag`, `delete_tag` |
| **Impuestos** | `get_tax_rates`, `get_tax_classes` |
| **Otros** | `get_categories`, `get_reviews`, `get_payment_gateways`, `get_shipping_methods`, `get_store_info`, `get_reports` |
| **Reportes** | `get_sales_report` (calculado desde órdenes reales, compatible con cualquier moneda), `get_top_sellers` |

Parámetros de filtro: `search`, `status`, `limit` (max 100), `page`, `after` (ISO 8601), `before` (ISO 8601).

**Manejo de errores**: toda tool devuelve `{"error": "..."}` en lugar de lanzar excepciones. El LLM recibe el error como mensaje `role: "tool"` y decide qué hacer.

**Reporte de ventas**: el endpoint nativo `/reports/sales` de WC puede devolver $0 con monedas no-USD (BOB, etc.). La acción `get_sales_report` calcula desde las órdenes reales (`get_orders` paginado).

## Evolution API Tool (`evolution`)

Tool completa para WhatsApp via Evolution API v2. Las credenciales (`server_url`, `apikey`) se inyectan desde `integrations` — el LLM nunca las ve. La `instance` es un parámetro de la tool que el LLM descubre con `fetch_instances`.

| Categoría | Acciones |
|-----------|----------|
| **Instancia** | `get_info`, `connection_state`, `connect`, `logout`, `fetch_instances` |
| **Mensajes** | `send_text`, `send_media`, `send_audio`, `send_sticker`, `send_location`, `send_contact`, `send_buttons`, `send_list`, `send_poll`, `send_reaction`, `send_status` |
| **Chat** | `find_chats`, `find_messages`, `send_presence`, `mark_as_read`, `check_whatsapp`, `fetch_profile` |
| **Grupos** | `fetch_groups`, `create_group`, `find_participants` |
| **Config** | `get_settings`, `set_webhook` |

**Auth**: Header `apikey` (no Bearer). Errores se devuelven como `{"error": "..."}`.

## Memory Tool (`memory`)

Tool interna para gestionar la memoria de largo plazo del usuario. Archivos en `uploads/{user_id}/`:

| Archivo | Propósito |
|---------|-----------|
| `USER.md` | Perfil del usuario (inicializado desde DB, el LLM lo actualiza) |
| `MEMORY.md` | Memoria de conversaciones (el LLM escribe resúmenes y datos importantes) |

| Acción | Descripción |
|--------|-------------|
| `read_profile` | Lee USER.md |
| `update_profile` | Reescribe USER.md completo |
| `read_memory` | Lee MEMORY.md |
| `update_memory` | Reescribe MEMORY.md completo |
| `append_memory` | Agrega texto al final de MEMORY.md |

**Inyección automática**: USER.md y MEMORY.md se inyectan como mensajes `system` en cada request. El LLM no necesita leerlos con tools (pero sí escribirlos).

## Formato del request del cliente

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

El campo `integrations` es opcional. El backend acepta tanto `serverUrl` como `url` y tanto `apikey` como `token` para Evolution (AliasChoices de Pydantic).

## Logging

```python
logging.basicConfig(level=INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
```

- `omnia` — middleware HTTP (método, path, status, tiempo, client IP). Loggea body si status ≥ 400.
- `omnia.chat` — request del usuario, tool calls, tool results, errores.
- `omnia.tools` — ejecución de tools (args, resultado, éxito/error).

Exception handler global en `main.py` captura cualquier excepción no manejada, loggea traceback completo y devuelve 500.

## Custom error messages

| Code | Message |
|------|---------|
| 401 | `API key no proporcionada...` / `API key inválida o usuario bloqueado...` |
| 402 | `No tienes un plan activo...` / `Tu plan ya no está disponible...` |
| 413 | `El historial de la conversación es demasiado largo...` |
| 429 | `Alcanzaste tu límite mensual de tokens...` |
| 500 | `Error interno del servidor.` (con traceback en logs) |
| 502 | `Error del proveedor LLM...` / `No se pudo conectar...` |
| 503 | `Servicio temporalmente no disponible...` |
| 504 | `El LLM no respondió a tiempo...` |

## Provider model

- `Provider.api_key` stores the actual API key string.
- `Provider.default_model` is the model name sent to the LLM.
- `Provider.context_length` is the model's context window (auto-filled when selecting model in admin).
- Ollama models are fetched live from `/api/admin/providers/{id}/ollama-models` using `/api/tags` + `/api/show`. Shows vision, tools, thinking capabilities and context length. Filtra solo modelos con vision + tools + thinking.

## SQLAdmin + SQLModel traps (DO NOT REPEAT)

### 1. ForeignKey dropdown in forms
Use **relationship name** (`"plan"`) in form rules, not column name (`"plan_id"`). Requires `lazy="selectin"` and `__str__` on parent model.

### 2. List column display
Use `User.plan_id` in `column_list`. Formatters on relationships crash with `DetachedInstanceError` (session closed).

### 3. Detail view
Exclude FK columns with `column_details_exclude_list = [User.plan_id]`.

### 4. ALTER TABLE for new columns
`init_db()` only creates new tables, does NOT migrate. Must run raw SQL:
```sql
ALTER TABLE provider ADD COLUMN context_length INTEGER DEFAULT 4096;
```

### 5. SessionMiddleware required before SQLAdmin
```python
app.add_middleware(SessionMiddleware, secret_key="...")
```

### 6. Custom templates in `templates/sqladmin/`
Custom views (provider edit, user details, global config) use `edit_template`, `details_template`, `list_template`. They are portable — stored inside the project.

## Traps

- `favicon.ico` is not served — expect 404 (harmless).
- `PLAN_INFO` in `db/config.py` is a hardcoded fallback; live plan data comes from `Plan` DB table.
- `services/billing.py`, `services/proxy_chat.py`, `services/proxy_ollama.py`, `services/router.py`, `routers/images.py`, `tools/user_info.py` have been deleted (dead code).
- `require_active_plan` returns `(user, plan, tokens_remaining)` tuple.
- `GlobalConfig` uses list_template override at `/dashboard/global-config/list` not the standard table view.
- `_chat_loop` history build: assistant entries en `tool_history` deben ser `HistoryEntry`, NO `ChatMessageOutput` (error Pydantic ValidationError).
- El endpoint `/reports/sales` de WooCommerce devuelve $0 con monedas no-USD. Usar `_calculate_sales_from_orders()`.
- Las credenciales de integraciones NO deben ir en el system prompt — el LLM las alucina. Van en `integrations` del request.
- `IntegrationCredentials` usa `AliasChoices` para aceptar `serverUrl`/`url` y `apikey`/`token`. Usar `model_dump(exclude_none=True, by_alias=False)` para limpiar None.
- `thinking` del LLM se guarda en DB y se muestra al cliente, pero **NO** se reenvía al LLM en el historial.
- Los mensajes `user` en GET /v1/conversation solo incluyen `role`, `content`, `created_at` (sin fields basura).
- Trim de contexto: trigger al 80%, recorta al 40% y genera summary vía LLM que se guarda en MEMORY.md.

## What Not to Add Without Asking

- No test runner, formatter, typechecker, Makefile, CI, or OpenAI-compatible wrappers.
