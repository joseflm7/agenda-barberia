"""Cada prueba usa una base limpia: SQLite temporal, o PostgreSQL si DATABASE_URL apunta a uno (GitHub Actions)."""
import datetime as dt
import os
import tempfile

import pytest

_TMP = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP}/pruebas.sqlite3")
os.environ["MODO_DEMO"] = "0"
os.environ.setdefault("SECRET_KEY", "clave-de-pruebas-con-longitud-suficiente-0123456789")

from app import agenda as A  # noqa: E402
from app.db import bd  # noqa: E402
from app.seguridad import hash_clave, intentos_login, reservas_por_ip  # noqa: E402

bd().crea_esquema()
CLAVE = "clave1234"


@pytest.fixture(autouse=True)
def base_limpia():
    bd().vacia()
    intentos_login.eventos.clear()
    reservas_por_ip.eventos.clear()
    yield


def siembra(dias_trabajo=range(7), turnos=(("09:00", "14:00"), ("15:00", "19:00"))):
    """Negocio mínimo: 2 barberos que trabajan todos los días, 2 servicios y 3 usuarios."""
    with bd().tx() as c:
        for k, v in A.CONFIG_INICIAL.items():
            c.ejecuta("INSERT INTO negocio (clave, valor) VALUES (?, ?)", (k, v))
        for i, (bid, nombre) in enumerate((("b1", "Uno"), ("b2", "Dos"))):
            c.ejecuta("INSERT INTO barberos (id, nombre, bio, color, activo, orden) VALUES (?, ?, '', '#123456', ?, ?)",
                      (bid, nombre, True, i))
            for d in dias_trabajo:
                for a, b in turnos:
                    c.ejecuta("INSERT INTO horarios (id, barbero_id, dia_semana, inicio, fin) VALUES (?, ?, ?, ?, ?)",
                              (A.nuevo_id(), bid, d, a, b))
        for sid, nombre, minutos, precio in (("corte", "Corte", 30, 150_00), ("barba", "Barba", 60, 250_00)):
            c.ejecuta("INSERT INTO servicios (id, nombre, descripcion, duracion_min, precio_centavos, activo, orden) "
                      "VALUES (?, ?, '', ?, ?, ?, 0)", (sid, nombre, minutos, precio, True))
            for bid in ("b1", "b2"):
                c.ejecuta("INSERT INTO barbero_servicios (barbero_id, servicio_id) VALUES (?, ?)", (bid, sid))
        h = hash_clave(CLAVE)
        for nombre, correo, rol, bid in (("Dueña", "dueno@x.mx", "dueno", None), ("Recepción", "recepcion@x.mx", "recepcion", None),
                                         ("Uno", "uno@x.mx", "barbero", "b1")):
            c.ejecuta("INSERT INTO usuarios (id, nombre, correo, hash, rol, barbero_id, activo, creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (A.nuevo_id(), nombre, correo, h, rol, bid, True, A.iso(A.ahora())))


def manana(hora="10:00", dias=2) -> str:
    d = A.ahora().date() + dt.timedelta(days=dias)
    return f"{d.isoformat()}T{hora}"


@pytest.fixture
def cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    siembra()
    with TestClient(app) as c:
        yield c


def entra(c, correo):
    r = c.post("/api/auth/entrar", json={"correo": correo, "clave": CLAVE})
    assert r.status_code == 200, r.text
    c.headers["X-Agenda"] = "1"
    return r.json()
