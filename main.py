import logging
import time
import traceback
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from datetime import datetime
from starlette.middleware.sessions import SessionMiddleware
from db.database import init_db
from routers import chat, admin, profile, conversation, public
from db.config import ADMIN_USERNAME, ADMIN_PASSWORD

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("omnia")

from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from db.models import User, Plan, Provider, GlobalConfig, UsageLog, Conversation, File
from db.database import engine

class BasicAuthBackend(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username, password = form.get("username"), form.get("password")
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            request.session.update({"token": "admin"})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return request.session.get("token") == "admin"

# --- SQLAdmin Model Views ---

class UserAdmin(ModelView, model=User):
    name = "Usuario"
    name_plural = "Usuarios"
    icon = "fa-solid fa-users"
    column_list = [User.id, User.name, User.email, User.phone, User.plan, User.is_active, User.created_at]
    column_searchable_list = [User.name, User.email]
    column_type_formatters = {
        datetime: lambda dt: dt.strftime("%d/%m/%y"),
    }
    form_excluded_columns = [User.created_at]
    form_edit_rules = ["name", "email", "phone", "api_key", "plan", "is_active"]
    form_create_rules = ["name", "email", "phone", "plan", "is_active"]
    form_widget_args = {
        "api_key": {"readonly": True},
    }
    details_template = "sqladmin/user_details.html"

class PlanAdmin(ModelView, model=Plan):
    name = "Plan"
    name_plural = "Planes"
    icon = "fa-solid fa-layer-group"
    column_list = [Plan.id, Plan.name, Plan.description, Plan.monthly_price, Plan.included_tokens]
    form_excluded_columns = [Plan.users]

class ProviderAdmin(ModelView, model=Provider):
    name = "Proveedor"
    name_plural = "Proveedores"
    icon = "fa-solid fa-server"
    column_list = [Provider.id, Provider.name, Provider.endpoint_url, Provider.default_model, Provider.context_length, Provider.vision, Provider.priority, Provider.active]
    edit_template = "sqladmin/provider_edit.html"

class GlobalConfigAdmin(ModelView, model=GlobalConfig):
    name = "Configuración Global"
    name_plural = "Configuración Global"
    icon = "fa-solid fa-sliders"
    column_list = [GlobalConfig.system_prompt, GlobalConfig.temperature, GlobalConfig.stream]
    can_create = False
    can_delete = False
    can_view_details = False
    list_template = "sqladmin/global_config.html"

    async def is_visible(self, request):
        return True

    async def is_accessible(self, request):
        return True

class ConversationAdmin(ModelView, model=Conversation):
    name = "Conversación"
    name_plural = "Conversaciones"
    icon = "fa-solid fa-comments"
    column_list = [Conversation.id, Conversation.user_id, Conversation.role, Conversation.content, Conversation.tokens, Conversation.created_at]
    can_create = False
    can_edit = False
    can_delete = False

class UsageLogAdmin(ModelView, model=UsageLog):
    name = "Uso"
    name_plural = "Logs de Uso"
    icon = "fa-solid fa-chart-line"
    column_list = [UsageLog.id, UsageLog.user_id, UsageLog.total_tokens, UsageLog.created_at]
    can_create = False
    can_edit = False
    can_delete = False

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="Omnia Gateway", version="0.1.0", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key="omnia-secret-key-change-in-prod")

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log.error("Unhandled exception: %s %s\n%s",
              request.method, request.url.path,
              "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    return JSONResponse(status_code=500, content={"detail": "Error interno del servidor."})

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    body = None
    if request.method in ("POST", "PUT") and "application/json" in request.headers.get("content-type", ""):
        body = await request.body()
    response = await call_next(request)
    elapsed = time.time() - start
    log.info(
        "%s %s → %s (%.2fs) | client=%s",
        request.method, request.url.path, response.status_code, elapsed,
        request.client.host if request.client else "?",
    )
    if response.status_code >= 400 and body:
        log.warning("Request body (truncated): %s", body[:2000].decode("utf-8", errors="replace"))
    return response

# SQLAdmin
auth_backend = BasicAuthBackend(secret_key="omnia-secret-key-change-in-prod")
admin_panel = Admin(app, engine, authentication_backend=auth_backend, title="Omnia Admin", base_url="/dashboard")

admin_panel.add_view(UserAdmin)
admin_panel.add_view(PlanAdmin)
admin_panel.add_view(ProviderAdmin)
admin_panel.add_view(GlobalConfigAdmin)
admin_panel.add_view(ConversationAdmin)
admin_panel.add_view(UsageLogAdmin)

# Static uploads
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Public APIs
app.include_router(chat.router, tags=["Chat"])
app.include_router(profile.router, tags=["Usuarios"])
app.include_router(conversation.router, tags=["Conversation"])
app.include_router(public.router, tags=["Usuarios"])

# Admin API (hidden from docs)
app.include_router(admin.router, tags=["Admin"])

@app.get("/", include_in_schema=False)
async def root():
    return {"status": "Omnia Gateway is running", "version": "0.1.0"}

@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}
