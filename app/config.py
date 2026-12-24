"""Configuración por variables de entorno (con valores seguros para desarrollo)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent

# postgresql://usuario:clave@host:5432/base  ·  sin variable: SQLite local (desarrollo y pruebas)
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{RAIZ / 'agenda.sqlite3'}")
if DATABASE_URL.startswith("postgres://"):          # algunos proveedores usan el esquema viejo
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]

# Llave para firmar las sesiones. En producción SIEMPRE por variable de entorno.
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

ZONA = ZoneInfo(os.environ.get("ZONA_HORARIA", "America/Mexico_City"))

# Demo pública: carga datos ficticios, los restablece cada 24 h y muestra los usuarios de prueba
MODO_DEMO = os.environ.get("MODO_DEMO", "0") == "1"

# Dirección pública (para los enlaces de los correos)
URL_PUBLICA = os.environ.get("URL_PUBLICA", "http://localhost:8000").rstrip("/")

# Correo: si no hay SMTP configurado, los correos quedan en la bandeja de salida del panel
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PUERTO = int(os.environ.get("SMTP_PUERTO", "587"))
SMTP_USUARIO = os.environ.get("SMTP_USUARIO", "")
SMTP_CLAVE = os.environ.get("SMTP_CLAVE", "")
SMTP_REMITENTE = os.environ.get("SMTP_REMITENTE", SMTP_USUARIO or "citas@localhost")

# Cookies seguras (solo HTTPS) cuando la dirección pública es https
COOKIE_SEGURA = URL_PUBLICA.startswith("https://")
HORAS_SESION = 12
