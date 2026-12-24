"""Reglas de la agenda: horarios de trabajo, horas libres, empalmes y creación de citas.

Todas las horas están en la zona del negocio (America/Mexico_City por defecto) y se manejan como fechas sin
zona ("hora de pared"), que es como piensan el cliente y el barbero.
"""
from __future__ import annotations

import datetime as dt
import secrets
import uuid

from fastapi import HTTPException

from . import config
from .db import Conexion, Empalme

ACTIVAS = ("confirmada", "completada")          # estados que ocupan la agenda
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

CONFIG_INICIAL = {
    "nombre": "Barbería El Filo",
    "lema": "Cortes clásicos y modernos en el centro",
    "telefono": "287 000 0000",
    "direccion": "Av. Independencia 100, Centro",
    "anticipacion_min": "60",       # minutos mínimos entre ahora y la cita
    "dias_max": "30",               # hasta cuántos días adelante se puede reservar
    "intervalo_min": "15",          # cada cuántos minutos se ofrecen horarios
    "horas_recordatorio": "24",     # cuántas horas antes se manda el recordatorio
    "cancelar_hasta_h": "2",        # el cliente puede cancelar o cambiar hasta X horas antes
}


def nuevo_id() -> str:
    return uuid.uuid4().hex


def nuevo_token() -> str:
    return secrets.token_urlsafe(18)


def ahora() -> dt.datetime:
    return dt.datetime.now(config.ZONA).replace(tzinfo=None, second=0, microsecond=0)


def iso(d: dt.datetime) -> str:
    return d.replace(microsecond=0).isoformat(timespec="seconds")


def fecha_hora(texto: str) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(texto).replace(tzinfo=None, second=0, microsecond=0)
    except (TypeError, ValueError):
        raise HTTPException(422, f"Fecha y hora inválidas: {texto!r}") from None


def a_minutos(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def config_negocio(c: Conexion) -> dict:
    datos = dict(CONFIG_INICIAL)
    datos.update({f["clave"]: f["valor"] for f in c.todos("SELECT clave, valor FROM negocio")})
    for k in ("anticipacion_min", "dias_max", "intervalo_min", "horas_recordatorio", "cancelar_hasta_h"):
        datos[k] = int(datos[k])
    return datos


# ------------------------------------------------------------------ consultas base
def servicio(c: Conexion, servicio_id: str, activo: bool = True) -> dict:
    s = c.uno("SELECT * FROM servicios WHERE id = ?", (servicio_id,))
    if not s or (activo and not s["activo"]):
        raise HTTPException(404, "Ese servicio no existe o ya no se ofrece.")
    return s


def barberos_para(c: Conexion, servicio_id: str) -> list[dict]:
    return c.todos("SELECT b.* FROM barberos b JOIN barbero_servicios bs ON bs.barbero_id = b.id "
                   "WHERE bs.servicio_id = ? AND b.activo = ? ORDER BY b.orden, b.nombre", (servicio_id, True))


def turnos(c: Conexion, barbero_id: str, dia: dt.date) -> list[tuple[int, int]]:
    filas = c.todos("SELECT inicio, fin FROM horarios WHERE barbero_id = ? AND dia_semana = ? ORDER BY inicio",
                    (barbero_id, dia.weekday()))
    return [(a_minutos(f["inicio"]), a_minutos(f["fin"])) for f in filas]


def ocupaciones(c: Conexion, barbero_id: str, desde: dt.datetime, hasta: dt.datetime,
                excluir_cita: str | None = None) -> list[tuple[dt.datetime, dt.datetime]]:
    """Intervalos ocupados del barbero (citas activas y bloqueos, propios o de todo el negocio)."""
    citas = c.todos("SELECT id, inicio, fin FROM citas WHERE barbero_id = ? AND estado IN (?, ?) "
                    "AND inicio < ? AND fin > ?", (barbero_id, *ACTIVAS, iso(hasta), iso(desde)))
    bloqueos = c.todos("SELECT inicio, fin FROM bloqueos WHERE (barbero_id = ? OR barbero_id IS NULL) "
                       "AND inicio < ? AND fin > ?", (barbero_id, iso(hasta), iso(desde)))
    return [(fecha_hora(x["inicio"]), fecha_hora(x["fin"])) for x in citas if x["id"] != excluir_cita] + \
           [(fecha_hora(x["inicio"]), fecha_hora(x["fin"])) for x in bloqueos]


def _empalma(a0: dt.datetime, a1: dt.datetime, ocupado: list[tuple[dt.datetime, dt.datetime]]) -> bool:
    return any(a0 < b1 and b0 < a1 for b0, b1 in ocupado)


# ------------------------------------------------------------------ horas libres
def huecos(c: Conexion, servicio_id: str, dia: dt.date, barbero_id: str | None = None,
           excluir_cita: str | None = None, ignorar_ventana: bool = False) -> list[dict]:
    """Horas en las que se puede empezar el servicio ese día, con los barberos libres en cada una."""
    cfg = config_negocio(c)
    s = servicio(c, servicio_id)
    candidatos = barberos_para(c, servicio_id)
    if barbero_id:
        candidatos = [b for b in candidatos if b["id"] == barbero_id]
    momento = ahora()
    limite_min = momento + dt.timedelta(minutes=cfg["anticipacion_min"])
    limite_max = dt.datetime.combine(momento.date() + dt.timedelta(days=cfg["dias_max"]), dt.time(23, 59))
    inicio_dia = dt.datetime.combine(dia, dt.time(0, 0))
    fin_dia = inicio_dia + dt.timedelta(days=1)
    dur = dt.timedelta(minutes=s["duracion_min"])
    paso = cfg["intervalo_min"]
    libres: dict[str, list[str]] = {}
    for b in candidatos:
        ocupado = ocupaciones(c, b["id"], inicio_dia, fin_dia, excluir_cita)
        for t0, t1 in turnos(c, b["id"], dia):
            m = t0 + (-t0) % paso
            while m + s["duracion_min"] <= t1:
                ini = inicio_dia + dt.timedelta(minutes=m)
                # En línea: con anticipación y dentro de los días permitidos. En el panel: cualquier hora desde ahora.
                permitido = ini >= momento if ignorar_ventana else limite_min <= ini <= limite_max
                if permitido and not _empalma(ini, ini + dur, ocupado):
                    libres.setdefault(ini.strftime("%H:%M"), []).append(b["id"])
                m += paso
    return [{"hora": h, "barberos": libres[h]} for h in sorted(libres)]


def dias_con_lugar(c: Conexion, servicio_id: str, desde: dt.date, dias: int, barbero_id: str | None = None) -> list[dict]:
    return [{"fecha": (desde + dt.timedelta(days=i)).isoformat(),
             "libres": len(huecos(c, servicio_id, desde + dt.timedelta(days=i), barbero_id))} for i in range(dias)]


def elige_barbero(c: Conexion, candidatos: list[str], dia: dt.date) -> str:
    """'Cualquiera': el barbero con menos citas ese día, para repartir el trabajo."""
    ini = dt.datetime.combine(dia, dt.time(0, 0))
    cuenta = {b: c.valor("SELECT COUNT(*) AS n FROM citas WHERE barbero_id = ? AND estado IN (?, ?) "
                         "AND inicio >= ? AND inicio < ?", (b, *ACTIVAS, iso(ini), iso(ini + dt.timedelta(days=1))))
              for b in candidatos}
    return min(candidatos, key=lambda b: (cuenta[b], candidatos.index(b)))


def valida_horario(c: Conexion, barbero_id: str, servicio_id: str, inicio: dt.datetime,
                   excluir_cita: str | None = None, desde_panel: bool = False) -> dt.datetime:
    """Revisa que el barbero haga el servicio, trabaje a esa hora y esté libre. Devuelve la hora de fin."""
    s = servicio(c, servicio_id)
    if not c.uno("SELECT 1 AS si FROM barbero_servicios bs JOIN barberos b ON b.id = bs.barbero_id "
                 "WHERE bs.barbero_id = ? AND bs.servicio_id = ? AND b.activo = ?", (barbero_id, servicio_id, True)):
        raise HTTPException(422, "Ese barbero no hace ese servicio.")
    fin = inicio + dt.timedelta(minutes=s["duracion_min"])
    if fin.date() != inicio.date():
        raise HTTPException(422, "La cita no puede pasar de un día a otro.")
    m0, m1 = inicio.hour * 60 + inicio.minute, fin.hour * 60 + fin.minute
    if not any(t0 <= m0 and m1 <= t1 for t0, t1 in turnos(c, barbero_id, inicio.date())):
        raise HTTPException(409, "A esa hora el barbero no trabaja.")
    if not desde_panel:
        cfg = config_negocio(c)
        momento = ahora()
        if inicio < momento + dt.timedelta(minutes=cfg["anticipacion_min"]):
            raise HTTPException(409, f"Las citas en línea se reservan con al menos {cfg['anticipacion_min']} minutos de anticipación.")
        if inicio.date() > momento.date() + dt.timedelta(days=cfg["dias_max"]):
            raise HTTPException(409, f"Solo se puede reservar hasta {cfg['dias_max']} días adelante.")
    if _empalma(inicio, fin, ocupaciones(c, barbero_id, inicio, fin, excluir_cita)):
        raise HTTPException(409, "Ese horario ya se ocupó. Elige otro.")
    return fin


def cliente_para(c: Conexion, nombre: str, telefono: str, correo: str) -> str:
    """Busca al cliente por teléfono o correo; si no existe lo crea. Actualiza datos vacíos."""
    existente = None
    if telefono:
        existente = c.uno("SELECT * FROM clientes WHERE telefono = ?", (telefono,))
    if not existente and correo:
        existente = c.uno("SELECT * FROM clientes WHERE lower(correo) = ?", (correo.lower(),))
    if existente:
        c.ejecuta("UPDATE clientes SET nombre = ?, telefono = CASE WHEN telefono = '' THEN ? ELSE telefono END, "
                  "correo = CASE WHEN correo = '' THEN ? ELSE correo END WHERE id = ?",
                  (nombre or existente["nombre"], telefono, correo, existente["id"]))
        return existente["id"]
    cid = nuevo_id()
    c.ejecuta("INSERT INTO clientes (id, nombre, telefono, correo, notas, creado) VALUES (?, ?, ?, ?, '', ?)",
              (cid, nombre, telefono, correo, iso(ahora())))
    return cid


def crea_cita(c: Conexion, *, cliente_id: str, barbero_id: str, servicio_id: str, inicio: dt.datetime,
              origen: str, notas: str = "", desde_panel: bool = False) -> dict:
    c.bloquea_barbero(barbero_id)
    fin = valida_horario(c, barbero_id, servicio_id, inicio, desde_panel=desde_panel)
    s = servicio(c, servicio_id)
    cita = {"id": nuevo_id(), "token": nuevo_token(), "inicio": iso(inicio), "fin": iso(fin)}
    momento = iso(ahora())
    try:
        c.ejecuta("INSERT INTO citas (id, cliente_id, barbero_id, servicio_id, inicio, fin, estado, precio_centavos, "
                  "origen, token, notas, recordatorio_enviado, creada, actualizada) "
                  "VALUES (?, ?, ?, ?, ?, ?, 'confirmada', ?, ?, ?, ?, ?, ?, ?)",
                  (cita["id"], cliente_id, barbero_id, servicio_id, cita["inicio"], cita["fin"], s["precio_centavos"],
                   origen, cita["token"], notas, False, momento, momento))
    except Empalme:
        raise HTTPException(409, "Ese horario ya se ocupó. Elige otro.") from None
    return cita


def detalle_cita(c: Conexion, where: str, valor: str) -> dict | None:
    return c.uno(
        "SELECT ci.*, cl.nombre AS cliente, cl.telefono, cl.correo, b.nombre AS barbero, b.color, "
        "s.nombre AS servicio, s.duracion_min FROM citas ci JOIN clientes cl ON cl.id = ci.cliente_id "
        f"JOIN barberos b ON b.id = ci.barbero_id JOIN servicios s ON s.id = ci.servicio_id WHERE ci.{where} = ?",
        (valor,))
