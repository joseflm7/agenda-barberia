"""API de la agenda: reservas públicas, inicio de sesión y panel del negocio con roles."""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import logging
import re
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agenda as A
from . import config, demo, reportes
from .correos import ciclo_recordatorios, ics, notifica
from .db import Empalme, bd
from .db import usa as usa_bd
from .seguridad import (COOKIE, anti_csrf, crea_token, hash_clave, intentos_login, ip_de, puede_ver_barbero, requiere,
                        reservas_por_ip, usuario_actual, valida_clave_nueva, verifica_clave)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("agenda")
WEB = Path(__file__).resolve().parent.parent / "web" / "dist"

TODOS = ("dueno", "recepcion", "barbero")
OFICINA = ("dueno", "recepcion")


async def _vigila_demo() -> None:
    while True:
        await asyncio.sleep(3600)
        if demo.necesita_recarga(bd()):
            await asyncio.to_thread(demo.restablece, bd())
            log.info("Demo restablecida")


@contextlib.asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    try:
        bd().crea_esquema()
    except Exception as e:  # noqa: BLE001
        if not (config.MODO_DEMO and bd().pg):
            raise
        # Demo: si la base PostgreSQL no está disponible (por ejemplo, venció la gratuita), se usa SQLite local
        log.warning("PostgreSQL no disponible (%s). La demo seguirá con SQLite local.", e)
        usa_bd(f"sqlite:///{config.RAIZ / 'demo.sqlite3'}")
        bd().crea_esquema()
    if config.MODO_DEMO and demo.necesita_recarga(bd()):
        demo.restablece(bd())
        log.info("Datos de demostración cargados")
    tareas = [asyncio.create_task(ciclo_recordatorios())]
    if config.MODO_DEMO:
        tareas.append(asyncio.create_task(_vigila_demo()))
    yield
    for t in tareas:
        t.cancel()


app = FastAPI(title="Agenda de barbería", version="1.0.0", lifespan=ciclo_de_vida,
              description="Reservas en línea, agenda por barbero, recordatorios y reportes.")


@app.middleware("http")
async def cabeceras_seguras(request: Request, call_next):
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    return r


# ------------------------------------------------------------------ utilidades
TEL = re.compile(r"\D")
CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def telefono_limpio(t: str) -> str:
    d = TEL.sub("", t or "")
    if len(d) == 12 and d.startswith("52"):
        d = d[2:]
    if d and len(d) != 10:
        raise HTTPException(422, "El teléfono debe tener 10 dígitos.")
    return d


def correo_limpio(t: str) -> str:
    t = (t or "").strip()
    if t and not CORREO.match(t):
        raise HTTPException(422, "El correo no parece válido.")
    return t.lower()


def fecha_param(t: str | None, defecto: dt.date) -> dt.date:
    if not t:
        return defecto
    try:
        return dt.date.fromisoformat(t)
    except ValueError:
        raise HTTPException(422, f"Fecha inválida: {t}") from None


def booleanos(fila: dict, *campos: str) -> dict:
    for k in campos:
        if k in fila:
            fila[k] = bool(fila[k])
    return fila


def cita_publica(ci: dict, cfg: dict) -> dict:
    inicio = A.fecha_hora(ci["inicio"])
    limite = inicio - dt.timedelta(hours=cfg["cancelar_hasta_h"])
    return {"token": ci["token"], "estado": ci["estado"], "inicio": ci["inicio"], "fin": ci["fin"],
            "servicio": ci["servicio"], "servicio_id": ci["servicio_id"], "barbero": ci["barbero"], "barbero_id": ci["barbero_id"],
            "precio_centavos": ci["precio_centavos"], "cliente": ci["cliente"],
            "se_puede_cambiar": ci["estado"] == "confirmada" and A.ahora() <= limite,
            "cambiar_hasta": A.iso(limite)}


# ------------------------------------------------------------------ público: negocio y horarios
@app.get("/api/salud", include_in_schema=False)
def salud():
    return {"ok": True, "base": "postgresql" if bd().pg else "sqlite"}


@app.get("/api/negocio")
def negocio():
    with bd().tx(escritura=False) as c:
        cfg = A.config_negocio(c)
        servicios = [booleanos(s, "activo") for s in c.todos(
            "SELECT id, nombre, descripcion, duracion_min, precio_centavos FROM servicios WHERE activo = ? ORDER BY orden, nombre", (True,))]
        barberos = c.todos("SELECT id, nombre, bio, color FROM barberos WHERE activo = ? ORDER BY orden, nombre", (True,))
        rel = c.todos("SELECT barbero_id, servicio_id FROM barbero_servicios")
    for b in barberos:
        b["servicios"] = [r["servicio_id"] for r in rel if r["barbero_id"] == b["id"]]
    publico = {k: cfg[k] for k in ("nombre", "lema", "telefono", "direccion", "dias_max", "cancelar_hasta_h", "anticipacion_min")}
    return {"negocio": publico, "servicios": servicios, "barberos": barberos, "demo": config.MODO_DEMO,
            "hoy": A.ahora().date().isoformat()}


@app.get("/api/disponibilidad")
def disponibilidad(servicio: str, fecha: str, barbero: str | None = None):
    dia = fecha_param(fecha, A.ahora().date())
    with bd().tx(escritura=False) as c:
        return {"fecha": dia.isoformat(), "horas": A.huecos(c, servicio, dia, barbero or None)}


@app.get("/api/dias")
def dias(servicio: str, barbero: str | None = None):
    with bd().tx(escritura=False) as c:
        cfg = A.config_negocio(c)
        return A.dias_con_lugar(c, servicio, A.ahora().date(), min(cfg["dias_max"], 45) + 1, barbero or None)


class Reserva(BaseModel):
    servicio_id: str
    barbero_id: str | None = None          # None = "con quien esté libre"
    inicio: str                             # 2026-12-24T10:30
    nombre: str = Field(min_length=2, max_length=80)
    telefono: str = Field(max_length=20)
    correo: str = Field(default="", max_length=120)
    notas: str = Field(default="", max_length=300)
    sitio_web: str = ""                     # trampa para bots: un humano no lo ve ni lo llena


@app.post("/api/reservas", status_code=201)
def reservar(r: Reserva, request: Request):
    ip = ip_de(request)
    if r.sitio_web:
        raise HTTPException(400, "Solicitud rechazada.")
    if reservas_por_ip.excedido(ip):
        raise HTTPException(429, "Demasiadas reservas desde tu conexión. Intenta más tarde o llámanos.")
    telefono, correo = telefono_limpio(r.telefono), correo_limpio(r.correo)
    if not telefono:
        raise HTTPException(422, "Escribe tu teléfono para poder contactarte.")
    inicio = A.fecha_hora(r.inicio)
    with bd().tx() as c:
        barbero = r.barbero_id
        if not barbero:
            libres = next((h["barberos"] for h in A.huecos(c, r.servicio_id, inicio.date()) if h["hora"] == inicio.strftime("%H:%M")), [])
            if not libres:
                raise HTTPException(409, "Ese horario ya se ocupó. Elige otro.")
            barbero = A.elige_barbero(c, libres, inicio.date())
        cliente = A.cliente_para(c, r.nombre.strip(), telefono, correo)
        cita = A.crea_cita(c, cliente_id=cliente, barbero_id=barbero, servicio_id=r.servicio_id, inicio=inicio,
                           origen="en_linea", notas=r.notas.strip())
        notifica(c, cita["id"], "confirmacion")
        detalle = A.detalle_cita(c, "id", cita["id"])
        cfg = A.config_negocio(c)
    reservas_por_ip.registra(ip)
    return cita_publica(detalle, cfg)


def _cita_por_token(c, token: str) -> dict:
    ci = A.detalle_cita(c, "token", token)
    if not ci:
        raise HTTPException(404, "No encontramos esa cita. Revisa el enlace de tu correo.")
    return ci


@app.get("/api/citas/{token}")
def ver_cita(token: str):
    with bd().tx(escritura=False) as c:
        return cita_publica(_cita_por_token(c, token), A.config_negocio(c))


@app.post("/api/citas/{token}/cancelar")
def cancelar_cita(token: str):
    with bd().tx() as c:
        ci, cfg = _cita_por_token(c, token), A.config_negocio(c)
        if not cita_publica(ci, cfg)["se_puede_cambiar"]:
            raise HTTPException(409, f"Ya no se puede cancelar en línea (hasta {cfg['cancelar_hasta_h']} h antes). Llámanos al {cfg['telefono']}.")
        c.ejecuta("UPDATE citas SET estado = 'cancelada', actualizada = ? WHERE id = ?", (A.iso(A.ahora()), ci["id"]))
        notifica(c, ci["id"], "cancelacion")
        return cita_publica(A.detalle_cita(c, "id", ci["id"]), cfg)


class Cambio(BaseModel):
    inicio: str
    barbero_id: str | None = None


@app.post("/api/citas/{token}/cambiar")
def cambiar_cita(token: str, cambio: Cambio):
    with bd().tx() as c:
        ci, cfg = _cita_por_token(c, token), A.config_negocio(c)
        if not cita_publica(ci, cfg)["se_puede_cambiar"]:
            raise HTTPException(409, f"Ya no se puede cambiar en línea (hasta {cfg['cancelar_hasta_h']} h antes). Llámanos al {cfg['telefono']}.")
        inicio = A.fecha_hora(cambio.inicio)
        barbero = cambio.barbero_id or ci["barbero_id"]
        c.bloquea_barbero(barbero)
        fin = A.valida_horario(c, barbero, ci["servicio_id"], inicio, excluir_cita=ci["id"])
        c.ejecuta("UPDATE citas SET inicio = ?, fin = ?, barbero_id = ?, recordatorio_enviado = ?, actualizada = ? WHERE id = ?",
                  (A.iso(inicio), A.iso(fin), barbero, False, A.iso(A.ahora()), ci["id"]))
        notifica(c, ci["id"], "cambio")
        return cita_publica(A.detalle_cita(c, "id", ci["id"]), cfg)


@app.get("/api/citas/{token}/disponibilidad")
def disponibilidad_para_cambio(token: str, fecha: str, barbero: str | None = None):
    with bd().tx(escritura=False) as c:
        ci = _cita_por_token(c, token)
        return {"fecha": fecha, "horas": A.huecos(c, ci["servicio_id"], fecha_param(fecha, A.ahora().date()), barbero or None,
                                                excluir_cita=ci["id"])}


@app.get("/api/citas/{token}/calendario.ics")
def calendario(token: str):
    with bd().tx(escritura=False) as c:
        ci, cfg = _cita_por_token(c, token), A.config_negocio(c)
    return Response(ics(ci, cfg), media_type="text/calendar",
                    headers={"Content-Disposition": 'attachment; filename="cita.ics"'})


# ------------------------------------------------------------------ sesión
class Login(BaseModel):
    correo: str
    clave: str


@app.post("/api/auth/entrar")
def entrar(datos: Login, request: Request, response: Response):
    clave_limite = f"{ip_de(request)}|{datos.correo.lower()}"
    if intentos_login.excedido(clave_limite):
        raise HTTPException(429, "Demasiados intentos. Espera 15 minutos.")
    with bd().tx(escritura=False) as c:
        u = c.uno("SELECT * FROM usuarios WHERE lower(correo) = ?", (datos.correo.strip().lower(),))
    if not u or not u["activo"] or not verifica_clave(datos.clave, u["hash"]):
        intentos_login.registra(clave_limite)
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    intentos_login.limpia(clave_limite)
    response.set_cookie(COOKIE, crea_token(u), httponly=True, samesite="lax", secure=config.COOKIE_SEGURA,
                        max_age=config.HORAS_SESION * 3600, path="/")
    return {"id": u["id"], "nombre": u["nombre"], "correo": u["correo"], "rol": u["rol"], "barbero_id": u["barbero_id"]}


@app.post("/api/auth/salir")
def salir(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/yo")
def yo(u: dict = Depends(usuario_actual)):
    return u


class CambioClave(BaseModel):
    actual: str
    nueva: str


@app.post("/api/auth/clave", dependencies=[Depends(anti_csrf)])
def cambia_clave(datos: CambioClave, u: dict = Depends(usuario_actual)):
    if config.MODO_DEMO and u["correo"].endswith("@demo.mx"):
        raise HTTPException(403, "En la demo no se pueden cambiar las contraseñas de los usuarios de prueba.")
    valida_clave_nueva(datos.nueva)
    with bd().tx() as c:
        if not verifica_clave(datos.actual, c.valor("SELECT hash FROM usuarios WHERE id = ?", (u["id"],))):
            raise HTTPException(422, "La contraseña actual no es correcta.")
        c.ejecuta("UPDATE usuarios SET hash = ? WHERE id = ?", (hash_clave(datos.nueva), u["id"]))
    return {"ok": True}


# ------------------------------------------------------------------ panel: agenda y citas
SQL_CITAS = ("SELECT ci.id, ci.inicio, ci.fin, ci.estado, ci.precio_centavos, ci.origen, ci.notas, ci.barbero_id, ci.servicio_id, "
             "ci.cliente_id, ci.token, cl.nombre AS cliente, cl.telefono, cl.correo, s.nombre AS servicio, b.nombre AS barbero, "
             "b.color FROM citas ci JOIN clientes cl ON cl.id = ci.cliente_id JOIN servicios s ON s.id = ci.servicio_id "
             "JOIN barberos b ON b.id = ci.barbero_id")


@app.get("/api/panel/agenda")
def panel_agenda(desde: str | None = None, hasta: str | None = None, u: dict = Depends(requiere(*TODOS))):
    d0 = fecha_param(desde, A.ahora().date())
    d1 = fecha_param(hasta, d0)
    if (d1 - d0).days > 62:
        raise HTTPException(422, "Pide como máximo dos meses a la vez.")
    a, b = A.iso(dt.datetime.combine(d0, dt.time())), A.iso(dt.datetime.combine(d1 + dt.timedelta(days=1), dt.time()))
    with bd().tx(escritura=False) as c:
        barberos = c.todos("SELECT id, nombre, color, activo FROM barberos ORDER BY orden, nombre")
        if u["rol"] == "barbero":
            barberos = [x for x in barberos if x["id"] == u["barbero_id"]]
        ids = {x["id"] for x in barberos}
        citas = [x for x in c.todos(SQL_CITAS + " WHERE ci.inicio >= ? AND ci.inicio < ? ORDER BY ci.inicio", (a, b))
                 if x["barbero_id"] in ids]
        bloqueos = [x for x in c.todos("SELECT * FROM bloqueos WHERE inicio < ? AND fin > ? ORDER BY inicio", (b, a))
                    if x["barbero_id"] is None or x["barbero_id"] in ids]
        horarios = [x for x in c.todos("SELECT barbero_id, dia_semana, inicio, fin FROM horarios ORDER BY inicio") if x["barbero_id"] in ids]
        servicios = c.todos("SELECT id, nombre, duracion_min, precio_centavos, activo FROM servicios ORDER BY orden, nombre")
        rel = c.todos("SELECT barbero_id, servicio_id FROM barbero_servicios")
    for x in barberos:
        x["activo"] = bool(x["activo"])
        x["servicios"] = [r["servicio_id"] for r in rel if r["barbero_id"] == x["id"]]
    return {"desde": d0.isoformat(), "hasta": d1.isoformat(), "ahora": A.iso(A.ahora()), "barberos": barberos,
            "citas": citas, "bloqueos": bloqueos, "horarios": horarios, "servicios": [booleanos(s, "activo") for s in servicios]}


@app.get("/api/panel/disponibilidad")
def panel_disponibilidad(servicio: str, fecha: str, barbero: str | None = None, excluir: str | None = None,
                         u: dict = Depends(requiere(*TODOS))):
    if u["rol"] == "barbero":
        barbero = u["barbero_id"]
    with bd().tx(escritura=False) as c:
        return {"fecha": fecha, "horas": A.huecos(c, servicio, fecha_param(fecha, A.ahora().date()), barbero or None,
                                                excluir_cita=excluir, ignorar_ventana=True)}


class NuevaCita(BaseModel):
    cliente_id: str | None = None
    nombre: str = Field(default="", max_length=80)
    telefono: str = Field(default="", max_length=20)
    correo: str = Field(default="", max_length=120)
    barbero_id: str
    servicio_id: str
    inicio: str
    notas: str = Field(default="", max_length=300)
    origen: str = Field(default="recepcion", pattern="^(recepcion|telefono)$")


@app.post("/api/panel/citas", status_code=201, dependencies=[Depends(anti_csrf)])
def panel_crea_cita(n: NuevaCita, u: dict = Depends(requiere(*TODOS))):
    if not puede_ver_barbero(u, n.barbero_id):
        raise HTTPException(403, "Solo puedes agendar en tu propia agenda.")
    with bd().tx() as c:
        if n.cliente_id:
            if not c.uno("SELECT id FROM clientes WHERE id = ?", (n.cliente_id,)):
                raise HTTPException(404, "Ese cliente no existe.")
            cliente = n.cliente_id
        else:
            if len(n.nombre.strip()) < 2:
                raise HTTPException(422, "Escribe el nombre del cliente.")
            cliente = A.cliente_para(c, n.nombre.strip(), telefono_limpio(n.telefono), correo_limpio(n.correo))
        cita = A.crea_cita(c, cliente_id=cliente, barbero_id=n.barbero_id, servicio_id=n.servicio_id,
                           inicio=A.fecha_hora(n.inicio), origen=n.origen, notas=n.notas.strip(), desde_panel=True)
        notifica(c, cita["id"], "confirmacion")
        return c.uno(SQL_CITAS + " WHERE ci.id = ?", (cita["id"],))


class EdicionCita(BaseModel):
    estado: str | None = Field(default=None, pattern="^(confirmada|completada|cancelada|no_asistio)$")
    inicio: str | None = None
    barbero_id: str | None = None
    servicio_id: str | None = None
    notas: str | None = Field(default=None, max_length=300)
    avisar_cliente: bool = True


@app.patch("/api/panel/citas/{cita_id}", dependencies=[Depends(anti_csrf)])
def panel_edita_cita(cita_id: str, e: EdicionCita, u: dict = Depends(requiere(*TODOS))):
    with bd().tx() as c:
        ci = c.uno("SELECT * FROM citas WHERE id = ?", (cita_id,))
        if not ci or not puede_ver_barbero(u, ci["barbero_id"]):
            raise HTTPException(404, "No encontramos esa cita.")
        if e.barbero_id and not puede_ver_barbero(u, e.barbero_id):
            raise HTTPException(403, "Solo puedes mover citas dentro de tu agenda.")
        momento = A.iso(A.ahora())
        mueve = any(x is not None for x in (e.inicio, e.barbero_id, e.servicio_id))
        if mueve:
            barbero = e.barbero_id or ci["barbero_id"]
            servicio = e.servicio_id or ci["servicio_id"]
            inicio = A.fecha_hora(e.inicio) if e.inicio else A.fecha_hora(ci["inicio"])
            c.bloquea_barbero(barbero)
            fin = A.valida_horario(c, barbero, servicio, inicio, excluir_cita=cita_id, desde_panel=True)
            precio = A.servicio(c, servicio)["precio_centavos"] if servicio != ci["servicio_id"] else ci["precio_centavos"]
            try:
                c.ejecuta("UPDATE citas SET barbero_id = ?, servicio_id = ?, inicio = ?, fin = ?, precio_centavos = ?, "
                          "recordatorio_enviado = ?, actualizada = ? WHERE id = ?",
                          (barbero, servicio, A.iso(inicio), A.iso(fin), precio, False, momento, cita_id))
            except Empalme:
                raise HTTPException(409, "Ese horario ya se ocupó.") from None
        if e.estado and e.estado != ci["estado"]:
            if e.estado == "confirmada":   # reactivar una cancelada: su horario debe seguir libre
                c.bloquea_barbero(ci["barbero_id"])
                A.valida_horario(c, ci["barbero_id"], ci["servicio_id"], A.fecha_hora(ci["inicio"]), excluir_cita=cita_id, desde_panel=True)
            c.ejecuta("UPDATE citas SET estado = ?, actualizada = ? WHERE id = ?", (e.estado, momento, cita_id))
        if e.notas is not None:
            c.ejecuta("UPDATE citas SET notas = ?, actualizada = ? WHERE id = ?", (e.notas.strip(), momento, cita_id))
        if e.avisar_cliente:
            if e.estado == "cancelada" and ci["estado"] != "cancelada":
                notifica(c, cita_id, "cancelacion")
            elif mueve:
                notifica(c, cita_id, "cambio")
        return c.uno(SQL_CITAS + " WHERE ci.id = ?", (cita_id,))


# ------------------------------------------------------------------ panel: clientes
@app.get("/api/panel/clientes")
def panel_clientes(q: str = "", u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        clientes = c.todos("SELECT id, nombre, telefono, correo, notas, creado FROM clientes ORDER BY nombre")
        stats = {s["cliente_id"]: s for s in c.todos(
            "SELECT cliente_id, SUM(CASE WHEN estado = 'completada' THEN 1 ELSE 0 END) AS visitas, "
            "SUM(CASE WHEN estado = 'no_asistio' THEN 1 ELSE 0 END) AS faltas, "
            "SUM(CASE WHEN estado = 'completada' THEN precio_centavos ELSE 0 END) AS gastado, "
            "MAX(CASE WHEN estado = 'completada' THEN inicio END) AS ultima, "
            "MIN(CASE WHEN estado = 'confirmada' AND inicio >= ? THEN inicio END) AS proxima "
            "FROM citas GROUP BY cliente_id", (A.iso(A.ahora()),))}
    texto = _normaliza(q)
    salida = []
    for cl in clientes:
        if texto and texto not in _normaliza(f"{cl['nombre']} {cl['telefono']} {cl['correo']}"):
            continue
        s = stats.get(cl["id"], {})
        salida.append({**cl, "visitas": int(s.get("visitas") or 0), "faltas": int(s.get("faltas") or 0),
                       "gastado": int(s.get("gastado") or 0), "ultima": s.get("ultima"), "proxima": s.get("proxima")})
    salida.sort(key=lambda x: (-x["visitas"], x["nombre"]))
    return salida[:300]


def _normaliza(t: str) -> str:
    return (t or "").lower().translate(str.maketrans("áéíóúüñ", "aeiouun")).strip()


@app.get("/api/panel/clientes/{cliente_id}")
def panel_cliente(cliente_id: str, u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        cl = c.uno("SELECT * FROM clientes WHERE id = ?", (cliente_id,))
        if not cl:
            raise HTTPException(404, "No encontramos ese cliente.")
        historial = c.todos(SQL_CITAS + " WHERE ci.cliente_id = ? ORDER BY ci.inicio DESC", (cliente_id,))
    if u["rol"] == "barbero":
        historial = [h for h in historial if h["barbero_id"] == u["barbero_id"]]
    return {**cl, "historial": historial}


class EdicionCliente(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    telefono: str = Field(default="", max_length=20)
    correo: str = Field(default="", max_length=120)
    notas: str = Field(default="", max_length=500)


@app.put("/api/panel/clientes/{cliente_id}", dependencies=[Depends(anti_csrf)])
def panel_edita_cliente(cliente_id: str, e: EdicionCliente, u: dict = Depends(requiere(*OFICINA))):
    with bd().tx() as c:
        if not c.ejecuta("UPDATE clientes SET nombre = ?, telefono = ?, correo = ?, notas = ? WHERE id = ?",
                         (e.nombre.strip(), telefono_limpio(e.telefono), correo_limpio(e.correo), e.notas.strip(), cliente_id)):
            raise HTTPException(404, "No encontramos ese cliente.")
    return {"ok": True}


# ------------------------------------------------------------------ panel: servicios, equipo y horarios (dueño)
class DatosServicio(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    descripcion: str = Field(default="", max_length=200)
    duracion_min: int = Field(ge=5, le=480)
    precio_centavos: int = Field(ge=0, le=10_000_000)
    activo: bool = True


@app.get("/api/panel/servicios")
def panel_servicios(u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        return [booleanos(s, "activo") for s in c.todos("SELECT * FROM servicios ORDER BY orden, nombre")]


@app.post("/api/panel/servicios", status_code=201, dependencies=[Depends(anti_csrf)])
def panel_crea_servicio(s: DatosServicio, u: dict = Depends(requiere("dueno"))):
    sid = A.nuevo_id()
    with bd().tx() as c:
        orden = (c.valor("SELECT MAX(orden) AS m FROM servicios") or 0) + 1
        c.ejecuta("INSERT INTO servicios (id, nombre, descripcion, duracion_min, precio_centavos, activo, orden) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (sid, s.nombre.strip(), s.descripcion.strip(), s.duracion_min, s.precio_centavos, s.activo, orden))
    return {"id": sid}


@app.put("/api/panel/servicios/{servicio_id}", dependencies=[Depends(anti_csrf)])
def panel_edita_servicio(servicio_id: str, s: DatosServicio, u: dict = Depends(requiere("dueno"))):
    with bd().tx() as c:
        if not c.ejecuta("UPDATE servicios SET nombre = ?, descripcion = ?, duracion_min = ?, precio_centavos = ?, activo = ? WHERE id = ?",
                         (s.nombre.strip(), s.descripcion.strip(), s.duracion_min, s.precio_centavos, s.activo, servicio_id)):
            raise HTTPException(404, "No encontramos ese servicio.")
    return {"ok": True}


class DatosBarbero(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    bio: str = Field(default="", max_length=200)
    color: str = Field(default="#2563eb", pattern="^#[0-9a-fA-F]{6}$")
    activo: bool = True
    servicios: list[str] = []


@app.get("/api/panel/barberos")
def panel_barberos(u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        barberos = [booleanos(b, "activo") for b in c.todos("SELECT * FROM barberos ORDER BY orden, nombre")]
        rel = c.todos("SELECT barbero_id, servicio_id FROM barbero_servicios")
        horarios = c.todos("SELECT id, barbero_id, dia_semana, inicio, fin FROM horarios ORDER BY dia_semana, inicio")
    for b in barberos:
        b["servicios"] = [r["servicio_id"] for r in rel if r["barbero_id"] == b["id"]]
        b["horario"] = [h for h in horarios if h["barbero_id"] == b["id"]]
    return barberos


def _guarda_servicios_barbero(c, barbero_id: str, servicios: list[str]) -> None:
    c.ejecuta("DELETE FROM barbero_servicios WHERE barbero_id = ?", (barbero_id,))
    for sid in dict.fromkeys(servicios):
        if c.uno("SELECT id FROM servicios WHERE id = ?", (sid,)):
            c.ejecuta("INSERT INTO barbero_servicios (barbero_id, servicio_id) VALUES (?, ?)", (barbero_id, sid))


@app.post("/api/panel/barberos", status_code=201, dependencies=[Depends(anti_csrf)])
def panel_crea_barbero(b: DatosBarbero, u: dict = Depends(requiere("dueno"))):
    bid = A.nuevo_id()
    with bd().tx() as c:
        orden = (c.valor("SELECT MAX(orden) AS m FROM barberos") or 0) + 1
        c.ejecuta("INSERT INTO barberos (id, nombre, bio, color, activo, orden) VALUES (?, ?, ?, ?, ?, ?)",
                  (bid, b.nombre.strip(), b.bio.strip(), b.color, b.activo, orden))
        _guarda_servicios_barbero(c, bid, b.servicios)
    return {"id": bid}


@app.put("/api/panel/barberos/{barbero_id}", dependencies=[Depends(anti_csrf)])
def panel_edita_barbero(barbero_id: str, b: DatosBarbero, u: dict = Depends(requiere("dueno"))):
    with bd().tx() as c:
        if not c.ejecuta("UPDATE barberos SET nombre = ?, bio = ?, color = ?, activo = ? WHERE id = ?",
                         (b.nombre.strip(), b.bio.strip(), b.color, b.activo, barbero_id)):
            raise HTTPException(404, "No encontramos ese barbero.")
        _guarda_servicios_barbero(c, barbero_id, b.servicios)
    return {"ok": True}


class Turno(BaseModel):
    dia_semana: int = Field(ge=0, le=6)
    inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fin: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


@app.put("/api/panel/barberos/{barbero_id}/horario", dependencies=[Depends(anti_csrf)])
def panel_horario(barbero_id: str, turnos: list[Turno], u: dict = Depends(requiere("dueno"))):
    por_dia: dict[int, list[Turno]] = {}
    for t in turnos:
        if t.inicio >= t.fin:
            raise HTTPException(422, f"En {A.DIAS[t.dia_semana]} la hora de entrada debe ser antes que la de salida.")
        por_dia.setdefault(t.dia_semana, []).append(t)
    for d, lista in por_dia.items():
        lista.sort(key=lambda t: t.inicio)
        if any(a.fin > b.inicio for a, b in zip(lista, lista[1:])):
            raise HTTPException(422, f"Los turnos del {A.DIAS[d]} se empalman.")
    with bd().tx() as c:
        if not c.uno("SELECT id FROM barberos WHERE id = ?", (barbero_id,)):
            raise HTTPException(404, "No encontramos ese barbero.")
        c.ejecuta("DELETE FROM horarios WHERE barbero_id = ?", (barbero_id,))
        for t in turnos:
            c.ejecuta("INSERT INTO horarios (id, barbero_id, dia_semana, inicio, fin) VALUES (?, ?, ?, ?, ?)",
                      (A.nuevo_id(), barbero_id, t.dia_semana, t.inicio, t.fin))
        # Citas futuras que quedaron fuera del nuevo horario: se avisan para reacomodarlas
        fuera = []
        for ci in c.todos(SQL_CITAS + " WHERE ci.barbero_id = ? AND ci.estado = 'confirmada' AND ci.inicio >= ?",
                          (barbero_id, A.iso(A.ahora()))):
            i, f = A.fecha_hora(ci["inicio"]), A.fecha_hora(ci["fin"])
            m0, m1 = i.hour * 60 + i.minute, f.hour * 60 + f.minute
            if not any(t0 <= m0 and m1 <= t1 for t0, t1 in A.turnos(c, barbero_id, i.date())):
                fuera.append(ci)
    return {"ok": True, "citas_fuera_de_horario": fuera}


class DatosBloqueo(BaseModel):
    barbero_id: str | None = None
    inicio: str
    fin: str
    motivo: str = Field(default="", max_length=120)


@app.get("/api/panel/bloqueos")
def panel_bloqueos(u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        filas = c.todos("SELECT bl.*, b.nombre AS barbero FROM bloqueos bl LEFT JOIN barberos b ON b.id = bl.barbero_id "
                        "WHERE bl.fin >= ? ORDER BY bl.inicio", (A.iso(A.ahora()),))
    return [f for f in filas if f["barbero_id"] is None or puede_ver_barbero(u, f["barbero_id"])]


@app.post("/api/panel/bloqueos", status_code=201, dependencies=[Depends(anti_csrf)])
def panel_crea_bloqueo(b: DatosBloqueo, u: dict = Depends(requiere(*TODOS))):
    if u["rol"] == "barbero" and b.barbero_id != u["barbero_id"]:
        raise HTTPException(403, "Solo puedes bloquear tu propia agenda.")
    ini, fin = A.fecha_hora(b.inicio), A.fecha_hora(b.fin)
    if ini >= fin:
        raise HTTPException(422, "El fin debe ser después del inicio.")
    with bd().tx() as c:
        sql = SQL_CITAS + " WHERE ci.estado = 'confirmada' AND ci.inicio < ? AND ci.fin > ?"
        params: list = [A.iso(fin), A.iso(ini)]
        if b.barbero_id:
            sql += " AND ci.barbero_id = ?"
            params.append(b.barbero_id)
        afectadas = c.todos(sql, params)
        bid = A.nuevo_id()
        c.ejecuta("INSERT INTO bloqueos (id, barbero_id, inicio, fin, motivo) VALUES (?, ?, ?, ?, ?)",
                  (bid, b.barbero_id, A.iso(ini), A.iso(fin), b.motivo.strip()))
    return {"id": bid, "citas_afectadas": afectadas}


@app.delete("/api/panel/bloqueos/{bloqueo_id}", dependencies=[Depends(anti_csrf)])
def panel_borra_bloqueo(bloqueo_id: str, u: dict = Depends(requiere(*TODOS))):
    with bd().tx() as c:
        bl = c.uno("SELECT * FROM bloqueos WHERE id = ?", (bloqueo_id,))
        if not bl or (u["rol"] == "barbero" and bl["barbero_id"] != u["barbero_id"]):
            raise HTTPException(404, "No encontramos ese bloqueo.")
        c.ejecuta("DELETE FROM bloqueos WHERE id = ?", (bloqueo_id,))
    return {"ok": True}


# ------------------------------------------------------------------ panel: usuarios y negocio (dueño)
class DatosUsuario(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    correo: str = Field(max_length=120)
    rol: str = Field(pattern="^(dueno|recepcion|barbero)$")
    barbero_id: str | None = None
    activo: bool = True
    clave: str | None = None


@app.get("/api/panel/usuarios")
def panel_usuarios(u: dict = Depends(requiere("dueno"))):
    with bd().tx(escritura=False) as c:
        return [booleanos(x, "activo") for x in c.todos(
            "SELECT us.id, us.nombre, us.correo, us.rol, us.barbero_id, us.activo, b.nombre AS barbero "
            "FROM usuarios us LEFT JOIN barberos b ON b.id = us.barbero_id ORDER BY us.rol, us.nombre")]


def _valida_usuario(c, d: DatosUsuario) -> None:
    correo_limpio(d.correo)
    if d.rol == "barbero" and not (d.barbero_id and c.uno("SELECT id FROM barberos WHERE id = ?", (d.barbero_id,))):
        raise HTTPException(422, "Un usuario barbero debe estar ligado a un barbero de la agenda.")


@app.post("/api/panel/usuarios", status_code=201, dependencies=[Depends(anti_csrf)])
def panel_crea_usuario(d: DatosUsuario, u: dict = Depends(requiere("dueno"))):
    valida_clave_nueva(d.clave or "")
    uid = A.nuevo_id()
    with bd().tx() as c:
        _valida_usuario(c, d)
        if c.uno("SELECT id FROM usuarios WHERE lower(correo) = ?", (d.correo.strip().lower(),)):
            raise HTTPException(409, "Ya existe un usuario con ese correo.")
        c.ejecuta("INSERT INTO usuarios (id, nombre, correo, hash, rol, barbero_id, activo, creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (uid, d.nombre.strip(), d.correo.strip().lower(), hash_clave(d.clave), d.rol,
                   d.barbero_id if d.rol == "barbero" else None, d.activo, A.iso(A.ahora())))
    return {"id": uid}


@app.put("/api/panel/usuarios/{usuario_id}", dependencies=[Depends(anti_csrf)])
def panel_edita_usuario(usuario_id: str, d: DatosUsuario, u: dict = Depends(requiere("dueno"))):
    with bd().tx() as c:
        actual = c.uno("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
        if not actual:
            raise HTTPException(404, "No encontramos ese usuario.")
        if config.MODO_DEMO and actual["correo"].endswith("@demo.mx"):
            raise HTTPException(403, "En la demo los usuarios de prueba no se pueden modificar; crea uno nuevo.")
        if usuario_id == u["id"] and (d.rol != "dueno" or not d.activo):
            raise HTTPException(422, "No puedes quitarte el rol de dueño ni desactivarte a ti mismo.")
        _valida_usuario(c, d)
        c.ejecuta("UPDATE usuarios SET nombre = ?, correo = ?, rol = ?, barbero_id = ?, activo = ? WHERE id = ?",
                  (d.nombre.strip(), d.correo.strip().lower(), d.rol, d.barbero_id if d.rol == "barbero" else None, d.activo, usuario_id))
        if d.clave:
            valida_clave_nueva(d.clave)
            c.ejecuta("UPDATE usuarios SET hash = ? WHERE id = ?", (hash_clave(d.clave), usuario_id))
    return {"ok": True}


class DatosNegocio(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    lema: str = Field(default="", max_length=120)
    telefono: str = Field(default="", max_length=30)
    direccion: str = Field(default="", max_length=160)
    anticipacion_min: int = Field(ge=0, le=7 * 24 * 60)
    dias_max: int = Field(ge=1, le=120)
    intervalo_min: int = Field(ge=5, le=120)
    horas_recordatorio: int = Field(ge=1, le=72)
    cancelar_hasta_h: int = Field(ge=0, le=72)


@app.get("/api/panel/negocio")
def panel_negocio(u: dict = Depends(requiere(*TODOS))):
    with bd().tx(escritura=False) as c:
        cfg = A.config_negocio(c)
    cfg.pop("demo_cargada", None)
    return cfg


@app.put("/api/panel/negocio", dependencies=[Depends(anti_csrf)])
def panel_guarda_negocio(d: DatosNegocio, u: dict = Depends(requiere("dueno"))):
    with bd().tx() as c:
        for k, v in d.model_dump().items():
            if c.uno("SELECT clave FROM negocio WHERE clave = ?", (k,)):
                c.ejecuta("UPDATE negocio SET valor = ? WHERE clave = ?", (str(v), k))
            else:
                c.ejecuta("INSERT INTO negocio (clave, valor) VALUES (?, ?)", (k, str(v)))
    return {"ok": True}


# ------------------------------------------------------------------ panel: reportes y correos
def _periodo(desde: str | None, hasta: str | None) -> tuple[dt.date, dt.date]:
    hoy = A.ahora().date()
    d1 = fecha_param(hasta, hoy)
    d0 = fecha_param(desde, d1 - dt.timedelta(days=29))
    if d0 > d1 or (d1 - d0).days > 366:
        raise HTTPException(422, "El periodo debe ser de 1 a 366 días.")
    return d0, d1


@app.get("/api/panel/reportes")
def panel_reportes(desde: str | None = None, hasta: str | None = None, barbero: str | None = None,
                   u: dict = Depends(requiere("dueno", "barbero"))):
    if u["rol"] == "barbero":
        barbero = u["barbero_id"]
    d0, d1 = _periodo(desde, hasta)
    with bd().tx(escritura=False) as c:
        return reportes.reporte(c, d0, d1, barbero or None)


@app.get("/api/panel/reportes/excel")
def panel_reportes_excel(desde: str | None = None, hasta: str | None = None, barbero: str | None = None,
                         u: dict = Depends(requiere("dueno", "barbero"))):
    if u["rol"] == "barbero":
        barbero = u["barbero_id"]
    d0, d1 = _periodo(desde, hasta)
    with bd().tx(escritura=False) as c:
        r = reportes.reporte(c, d0, d1, barbero or None)
        nombre = A.config_negocio(c)["nombre"]
    return Response(reportes.excel(r, nombre),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="reporte_{d0}_{d1}.xlsx"'})


@app.get("/api/panel/correos")
def panel_correos(u: dict = Depends(requiere(*OFICINA))):
    with bd().tx(escritura=False) as c:
        return c.todos("SELECT id, para, asunto, tipo, estado, error, creado, cita_id FROM correos ORDER BY creado DESC LIMIT 100")


@app.get("/api/panel/correos/{correo_id}", response_class=HTMLResponse)
def panel_correo(correo_id: str, u: dict = Depends(requiere(*OFICINA))):
    with bd().tx(escritura=False) as c:
        h = c.valor("SELECT html FROM correos WHERE id = ?", (correo_id,))
    if h is None:
        raise HTTPException(404, "No encontramos ese correo.")
    return HTMLResponse(h, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'",
                                    "X-Frame-Options": "SAMEORIGIN"})


@app.post("/api/panel/demo/restablecer", dependencies=[Depends(anti_csrf)])
def panel_restablece_demo(u: dict = Depends(requiere("dueno"))):
    if not config.MODO_DEMO:
        raise HTTPException(404, "Solo disponible en la demo.")
    demo.restablece(bd())
    return {"ok": True}


# ------------------------------------------------------------------ errores y página
@app.exception_handler(HTTPException)
async def error_http(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


if WEB.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def pagina(ruta: str):
        archivo = (WEB / ruta).resolve()
        if ruta and archivo.is_file() and WEB in archivo.parents:
            return FileResponse(archivo)
        return FileResponse(WEB / "index.html")
