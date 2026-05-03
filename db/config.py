import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./db/omnia.db")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "52b7e63f9e8c41eabebadd1b2b0ff7ff.AHChrVxPWDldQGZpxPOfTiME")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.com/api")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "deepseek-v4-pro")

# Admin credentials (override in production!)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin2026$")

# Hardcoded plans
PLAN_INFO = {
    "Gratis":  {"monthly_price": 0.0,  "included_tokens": 10000},
    "Basico":  {"monthly_price": 9.99, "included_tokens": 100000},
    "Plus":    {"monthly_price": 29.99,"included_tokens": 500000},
    "Premium": {"monthly_price": 99.99,"included_tokens": 2000000},
}
