"""Contraseñas, sesiones y permisos.

- Contraseñas con scrypt (biblioteca estándar), cada una con su propia sal; nunca se guardan en texto.
- La sesión es un JWT firmado en una cookie httpOnly (el JavaScript de la página no la puede leer) con
  SameSite=Lax. Las peticiones que cambian datos además deben traer la cabecera X-Agenda, que un sitio ajeno
  no puede enviar sin permiso de CORS: así se evita CSRF.
- Intentos de inicio de sesión limitados por correo e IP.
- Permisos por rol: dueño (todo), recepción (agenda y clientes de todos), barbero (solo lo suyo).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request

from . import config
from .db import bd

COOKIE = "sesion_agenda"
ROLES = ("dueno", "recepcion", "barbero")


# ------------------------------------------------------------------ contraseñas
def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def verifica_clave(clave: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, h = guardado.split("$")
        calc = hashlib.scrypt(clave.encode(), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:  # noqa: BLE001
        return False


def valida_clave_nueva(clave: str) -> None:
    if len(clave) < 8 or clave.isdigit() or clave.isalpha():
        raise HTTPException(422, "La contraseña debe tener al menos 8 caracteres, con letras y números.")


# ------------------------------------------------------------------ límite de intentos
class Limitador:
    """Cuenta eventos por clave en una ventana de tiempo (en memoria del proceso)."""

    def __init__(self, maximo: int, segundos: int):
        self.maximo, self.segundos = maximo, segundos
        self.eventos: dict[str, deque] = defaultdict(deque)

    def excedido(self, clave: str) -> bool:
        q = self.eventos[clave]
        ahora = time.monotonic()
        while q and ahora - q[0] > self.segundos:
            q.popleft()
        return len(q) >= self.maximo

    def registra(self, clave: str) -> None:
        self.eventos[clave].append(time.monotonic())

    def limpia(self, clave: str) -> None:
        self.eventos.pop(clave, None)


intentos_login = Limitador(5, 15 * 60)
reservas_por_ip = Limitador(12, 60 * 60)


def ip_de(request: Request) -> str:
    reenviada = request.headers.get("x-forwarded-for", "")
    return reenviada.split(",")[0].strip() or (request.client.host if request.client else "?")


# ------------------------------------------------------------------ sesión
def crea_token(usuario: dict) -> str:
    ahora = int(time.time())
    datos = {"sub": usuario["id"], "rol": usuario["rol"], "iat": ahora, "exp": ahora + config.HORAS_SESION * 3600}
    return jwt.encode(datos, config.SECRET_KEY, algorithm="HS256")


def usuario_actual(sesion_agenda: str | None = Cookie(None)) -> dict:
    if not sesion_agenda:
        raise HTTPException(401, "Inicia sesión.")
    try:
        datos = jwt.decode(sesion_agenda, config.SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Tu sesión expiró. Vuelve a iniciar sesión.") from None
    with bd().tx(escritura=False) as c:
        u = c.uno("SELECT id, nombre, correo, rol, barbero_id, activo FROM usuarios WHERE id = ?", (datos["sub"],))
    if not u or not u["activo"]:
        raise HTTPException(401, "Tu usuario ya no está activo.")
    u["activo"] = bool(u["activo"])
    return u


def anti_csrf(x_agenda: str | None = Header(None)) -> None:
    if x_agenda != "1":
        raise HTTPException(403, "Petición rechazada (falta la cabecera de la aplicación).")


def requiere(*roles: str):
    def dependencia(u: dict = Depends(usuario_actual)) -> dict:
        if u["rol"] not in roles:
            raise HTTPException(403, "Tu usuario no tiene permiso para esto.")
        return u
    return dependencia


def puede_ver_barbero(u: dict, barbero_id: str | None) -> bool:
    """Un barbero solo ve lo suyo; dueño y recepción ven a todos."""
    return u["rol"] != "barbero" or (barbero_id is not None and barbero_id == u["barbero_id"])
