# Omnia Gateway

Gateway FastAPI de **2 endpoints públicos** apuntado a **Ollama Cloud** (`deepseek-v4-pro`). Para vender suscripciones de LLM con gestión de cuotas.

**No es OpenAI-compatible.** Tiene formato propio.

---

## Stack

- **Framework:** FastAPI (Python)
- **Base de datos:** SQLite + aiosqlite
- **ORM:** SQLModel
- **Upstream LLM:** Ollama Cloud (`deepseek-v4-pro`)
- **Streaming:** SSE (`text/event-stream`)
- **Admin:** HTML vanilla + Tailwind CSS (vía CDN)

---

## Instalación local

```bash
cd /home/openflow-api/omnia
python3 -m venv venv
source venv/bin/activate
pip install fastapi uvicorn sqlmodel aiosqlite httpx
```

## Ejecutar (con recarga automática)

```bash
cd /home/openflow-api/omnia
source venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 9000 --reload
```

---

## Endpoints Públicos (2)

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `POST` | `/v1/chat/completions` | Chat (stream o JSON completo) |
| `POST` | `/v1/profile` | Ver plan y tokens restantes |

**Admin (oculto en docs):**

| Método | Endpoint | Auth | Descripción |
|--------|----------|------|-------------|
| `GET` | `/dashboard` | Basic Auth | Panel administrativo HTML |
| `POST` | `/api/admin/users` | Basic Auth | Crear usuario |
| `GET` | `/api/admin/users` | Basic Auth | Listar usuarios |
| `POST` | `/api/admin/plans` | Basic Auth | Crear plan |
| Otros... | — | — | CRUD interno |

---

## Chat

### Request

```json
POST /v1/chat/completions
Content-Type: application/json

{
  "messages": [{"role": "user", "content": "Hola mundo"}],
  "stream": false,
  "temperature": 0.7,
  "tools": []
}
```

### Response

```json
{
  "model": "omnia-v1",
  "message": {
    "role": "assistant",
    "content": "Hola! Que tal?",
    "thinking": "El usuario saluda...",
    "tool_calls": null
  },
  "usage": {
    "prompt_tokens": 7,
    "completion_tokens": 121,
    "total_tokens": 128
  },
  "provider": "ollama"
}
```

---

## Profile (ver plan y tokens)

### Request

```json
POST /v1/profile
Content-Type: application/json

{
  "api_key": "sk-omnia-XXXXXXXX"
}
```

### Response

```json
{
  "user": {
    "id": 1,
    "name": "Usuario Demo",
    "email": "demo@omnia.ai"
  },
  "plan": {
    "name": "Gratis",
    "monthly_price": 0.0,
    "included_tokens": 10000
  },
  "usage": {
    "monthly_tokens": 1520,
    "monthly_requests": 12,
    "tokens_remaining": 8480
  }
}
```

---

## Modelo de datos (simplificado)

```
User (name, email, api_key, plan_id, is_active)
  └── Plan (name, monthly_price, included_tokens)
  └── UsageLog (prompt_tokens, completion_tokens, total_tokens)
```

**Regla:** Un usuario = un plan + un api_key. Sin tablas intermedias.

---

## Planes disponibles

| Plan | Precio/mes | Tokens/mes |
|------|-----------|------------|
| Gratis | $0.00 | 10,000 |
| Básico | $9.99 | 100,000 |
| Plus | $29.99 | 500,000 |
| Premium | $99.99 | 2,000,000 |

---

## Variables de entorno

| Variable | Default | Descripción |
|----------|---------|-------------|
| `OLLAMA_API_KEY` | hardcoded | Token Ollama Cloud |
| `OLLAMA_BASE_URL` | `https://ollama.com/api` | URL base |
| `OLLAMA_MODEL` | `deepseek-v4-pro` | Modelo |
| `DATABASE_URL` | `sqlite+aiosqlite:///./omnia.db` | SQLite |
| `ADMIN_USERNAME` | `admin` | Dashboard user |
| `ADMIN_PASSWORD` | `omnia2024!` | Dashboard pass |

---

## Decisiones clave

1. **2 endpoints publicos nada mas.** Admin oculto en docs.
2. **Formato propio.** No imitamos a OpenAI.
3. **El usuario tiene plan+key directamente.** Sin `subscriptions` ni `apikeys` tabla aparte.
4. **Thinking field.** DeepSeek v4-pro expone su razonamiento interno.
5. **Tool calling.** Soportado nativamente por Ollama.
6. **Streaming SSE.** Eventos `text/event-stream` con deltas.

---

## Estado

- Chat + Profile funcionando
- Dashboard con 4 planes
- Auth por api_key en `/v1/profile` (body JSON)
- Sin auth todavia en `/v1/chat/completions`
