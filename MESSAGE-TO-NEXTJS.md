# Omnia Gateway — Integración para Frontend (Next.js / ChatUI)

> **No es OpenAI-compatible.** No uses SDK de OpenAI. Tenemos formato propio.

---

## Filosofía

- **El cliente solo envía el último mensaje.** El backend gestiona todo el historial en DB.
- **El cliente no elige modelo ni proveedor.** Siempre es `omnia-v1`, el backend decide.
- **El backend tiene Configuración Global**: system prompt, temperature, streaming. Se configura desde el panel admin. El cliente no envía esos parámetros.
- **1 Usuario → 1 Plan** (X tokens/mes, se recargan cada mes calendario).

---

## Endpoints

### `POST /v1/register`

Crea un usuario y devuelve su API key. **No requiere auth.**

```json
// Request
{ "name": "Juan Pérez", "email": "juan@email.com", "phone": "+525512345678", "plan_id": 1 }
// Response
{ "id": 1, "name": "Juan Pérez", "email": "juan@email.com", "phone": "+525512345678", "api_key": "sk-omnia-xxx...", "plan_id": 1, "is_active": true }
```

### `GET /v1/profile`

Perfil del usuario autenticado + plan + tokens del mes.

```
Authorization: Bearer sk-omnia-xxx
```

```json
{
  "user": { "id": 1, "name": "...", "email": "...", "phone": null, "is_active": true },
  "plan": { "name": "Gratis", "monthly_price": 0.0, "included_tokens": 10000 },
  "usage": { "monthly_tokens": 1520, "monthly_requests": 12, "tokens_remaining": 8480 }
}
```

### `PUT /v1/profile/plan`

Cambia el plan del usuario autenticado.

```json
// Request
{ "plan_id": 2 }
// Response
{ "user_id": 1, "plan_id": 2, "plan_name": "Basico" }
```

### `POST /v1/chat/completions`

Chat sincrónico o streaming. **Body simplificado:**

```json
// Request
{
  "messages": [
    { "role": "system", "content": "Eres..." },   // Opcional
    { "role": "user", "content": "Hola" }           // Último mensaje
  ]
}
```

El backend:
- Si no hay `system`, inyecta el global del panel admin
- Busca el historial del usuario en DB y lo agrega
- Si el total excede el 90% del contexto del LLM, trunca los mensajes más viejos
- Envía al proveedor, guarda la respuesta en DB
- Devuelve `usage` con datos reales de nuestra BD (no del proveedor)

**Response sync:**
```json
{
  "message": {
    "role": "assistant",
    "content": "¡Hola! ¿En qué puedo ayudarte?",
    "thinking": "El usuario saluda, respondo amablemente...",
    "tool_calls": null
  },
  "usage": { "monthly_tokens": 78, "monthly_requests": 1, "tokens_remaining": 499922 }
}
```

**Streaming SSE (automático si el admin configuró stream=true):**
```
data: {"delta":{"role":"assistant","content":"Hola"},"finish_reason":null}
data: {"delta":{"role":"assistant","thinking":"El usuario saluda..."},"finish_reason":null}
data: {"delta":{},"finish_reason":"stop","usage":{"monthly_tokens":78,"monthly_requests":1,"tokens_remaining":499922}}
data: [DONE]
```

### `GET /v1/conversation`

Historial completo de la conversación del usuario.

```json
{
  "messages": [
    { "role": "user", "content": "Hola", "created_at": "..." },
    { "role": "assistant", "content": "¡Hola!", "thinking": "...", "tokens": 78, "created_at": "..." }
  ]
}
```

### `DELETE /v1/conversation`

Limpia todo el historial del usuario.

```json
{ "detail": "Historial eliminado correctamente" }
```

---

## Códigos de error

| Código | Causa |
|--------|-------|
| 401 | API key inválida o faltante |
| 402 | Sin plan activo |
| 413 | Historial demasiado largo para el modelo |
| 429 | Cuota mensual de tokens excedida |
| 502 | Error del proveedor LLM |
| 503 | Sin proveedores disponibles |
| 504 | LLM no respondió a tiempo |

---

## Diferencias con OpenAI

| Concepto | Omnia | OpenAI |
|----------|-------|--------|
| Contenido | `message.content` | `choices[0].message.content` |
| Razonamiento | `message.thinking` | no existe |
| Tool calls | `message.tool_calls` | `choices[0].message.tool_calls` |
| Uso (nuestro) | `usage.monthly_tokens` | `usage.total_tokens` |
| Modelo | No se devuelve | `model` en respuesta |
| Historial | Lo gestiona el backend | Lo envía el cliente |

**No hay `choices`, `model`, `created` ni `id` en la respuesta.**

---

## Ejemplo rápido en JS

```javascript
// 1. Registro
const reg = await fetch("https://<dominio>/v1/register", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ name: "Juan", email: "juan@email.com" }),
});
const { api_key } = await reg.json();

// 2. Perfil
const profile = await fetch("https://<dominio>/v1/profile", {
  headers: { "Authorization": `Bearer ${api_key}` },
});
const user = await profile.json();
console.log(`Plan: ${user.plan.name}, tokens: ${user.usage.tokens_remaining}`);

// 3. Chat sync (el cliente solo envía el último mensaje)
const chat = await fetch("https://<dominio>/v1/chat/completions", {
  method: "POST",
  headers: { "Authorization": `Bearer ${api_key}`, "Content-Type": "application/json" },
  body: JSON.stringify({
    messages: [{ role: "system", content: "Eres un bot" }, { role: "user", content: "Hola" }]
  }),
});
const data = await chat.json();
console.log("Respuesta:", data.message.content);
console.log("Tokens restantes:", data.usage.tokens_remaining);

// 4. Cargar historial al abrir la UI
const history = await fetch("https://<dominio>/v1/conversation", {
  headers: { "Authorization": `Bearer ${api_key}` },
});
const { messages } = await history.json();
messages.forEach(m => console.log(`${m.role}: ${m.content}`));
```

---

**Regla de oro:** No busques `choices`. No busques `model`. No envíes historial completo. Omnia es más simple: solo envía el último mensaje, el backend se encarga del resto.
