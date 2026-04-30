# Omnia Gateway — Agent Notes

Single-package FastAPI app. No tests, no lint, no CI.

## Run

```bash
cd /home/openflow-api/omnia
source venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 9000 --reload
```

DB auto-initializes via `lifespan`. Do not run outside the venv.

## Stack & Auth

- **Framework:** FastAPI + async SQLAlchemy/SQLModel. **DB:** SQLite via `aiosqlite` (`omnia.db`).
- **Upstream:** LLMs via HTTP (`httpx`). Each **Provider** has its own LLM and endpoint.
- **Streaming:** SSE (`text/event-stream`), ends with `data: [DONE]\n\n`.
- **Public API (`/v1/*`):** `Authorization: Bearer sk-omnia-<key>` or `x-api-key` header.
- **Admin:** SQLAdmin at `/dashboard`, login form with `admin`/`omnia2024!`. Full CRUD: Users, Plans, Providers, Config, Conversations, Usage logs.
- **Not OpenAI-compatible.** Custom response shape with `thinking` field.

## Endpoints públicos

| Método | Path | Auth | Descripción |
|--------|------|------|-------------|
| `POST` | `/v1/register` | No | Crear usuario y obtener API key |
| `GET` | `/v1/profile` | Bearer | Perfil, plan y tokens del mes |
| `PUT` | `/v1/profile/plan` | Bearer | Cambiar de plan |
| `POST` | `/v1/chat/completions` | Bearer | Chat sync o streaming |
| `GET` | `/v1/conversation` | Bearer | Historial de conversación |
| `DELETE` | `/v1/conversation` | Bearer | Limpiar historial |

## Architecture

- 1 User → 1 Plan (tokens/mes, se recargan cada mes calendario)
- 1 Provider = 1 LLM endpoint. Failover por prioridad ascendente.
- **Historial gestionado en DB (`Conversation`)**. El cliente solo envía el último mensaje. El backend arma el payload completo desde la DB.
- **Contexto inteligente**: si el historial supera el 90% del `context_length` del proveedor, se eliminan pares completos (user+assistant) más viejos.
- **Configuración global** (`GlobalConfig`): system_prompt, temperature, stream. Se configura desde el dashboard. Si el cliente no envía system prompt, se inyecta el global.
- Custom JSON format (not OpenAI-compatible).

## Key files

- `main.py` — app factory, lifespan, SQLAdmin setup, router wiring.
- `config.py` — env-based settings.
- `database.py` — async engine + session factory.
- `models.py` — SQLModel tables: `Plan`, `User`, `Provider`, `Conversation`, `UsageLog`, `GlobalConfig`.
- `schemas.py` — Pydantic models for chat requests/responses (custom format).
- `dependencies.py` — API-key auth + quota enforcement (402 no plan, 429 quota exceeded).
- `routers/chat.py` — `/v1/chat/completions`, sync + SSE streaming. Handles history + context trimming.
- `routers/profile.py` — `GET /v1/profile`.
- `routers/public.py` — `POST /v1/register`, `PUT /v1/profile/plan`.
- `routers/conversation.py` — `GET/DELETE /v1/conversation`.
- `routers/admin.py` — CRUD under `/api/admin` (hidden from docs). Global config endpoints. Ollama model listing.
- `services/ollama.py` — raw external LLM calls with custom error messages.
- `services/router.py` — provider failover by ascending `priority`.

## Custom error messages

| Code | Message |
|------|---------|
| 401 | `API key no proporcionada...` / `API key inválida o usuario bloqueado...` |
| 402 | `No tienes un plan activo...` / `Tu plan ya no está disponible...` |
| 413 | `El historial de la conversación es demasiado largo...` |
| 429 | `Alcanzaste tu límite mensual de tokens...` |
| 502 | `Error del proveedor LLM...` / `No se pudo conectar...` |
| 503 | `Servicio temporalmente no disponible...` |
| 504 | `El LLM no respondió a tiempo...` |

## Provider model

- `Provider.api_key` stores the actual API key string.
- `Provider.default_model` is the model name sent to the LLM.
- `Provider.context_length` is the model's context window (auto-filled when selecting model in admin).
- Ollama models are fetched live from `/api/admin/providers/{id}/ollama-models` using `/api/tags` + `/api/show`. Shows vision, tools, thinking capabilities and context length.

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
- `PLAN_INFO` in `config.py` is a hardcoded fallback; live plan data comes from `Plan` DB table.
- `services/billing.py`, `services/proxy_chat.py`, `services/proxy_ollama.py`, `routers/images.py` are dead code.
- `require_active_plan` returns `(user, plan, tokens_remaining)` tuple.
- `GlobalConfig` uses list_template override at `/dashboard/global-config/list` not the standard table view.

## What Not to Add Without Asking

- No test runner, formatter, typechecker, Makefile, CI, or OpenAI-compatible wrappers.
