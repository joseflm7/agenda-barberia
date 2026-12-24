"""Correos al cliente: confirmación, recordatorio, cambio y cancelación.

Con SMTP configurado se envían de verdad; si no, quedan en la "bandeja de salida" del panel, que muestra
exactamente lo que recibiría el cliente. Cada correo lleva el enlace para cancelar o cambiar la cita y un
archivo .ics para agregarla al calendario del teléfono.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import html
import logging
import smtplib
from email.message import EmailMessage

from . import config
from .agenda import DIAS, ahora, config_negocio, detalle_cita, fecha_hora, iso, nuevo_id
from .db import Conexion, bd

log = logging.getLogger("agenda.correos")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def fecha_larga(texto: str) -> str:
    d = fecha_hora(texto)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}, {d.strftime('%H:%M')} h"


def pesos(centavos: int) -> str:
    return f"${centavos / 100:,.2f}"


def ics(cita: dict, negocio: dict) -> str:
    """Archivo de calendario (iCalendar) con la hora local del negocio."""
    zona = config.ZONA.key
    f = lambda t: fecha_hora(t).strftime("%Y%m%dT%H%M%S")  # noqa: E731
    texto = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Agenda Barberia//ES", "METHOD:PUBLISH", "BEGIN:VEVENT",
        f"UID:{cita['id']}@agenda-barberia", f"DTSTAMP:{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART;TZID={zona}:{f(cita['inicio'])}", f"DTEND;TZID={zona}:{f(cita['fin'])}",
        f"SUMMARY:{cita['servicio']} en {negocio['nombre']}",
        f"LOCATION:{negocio['direccion']}",
        f"DESCRIPTION:Con {cita['barbero']}. Cancelar o cambiar: {config.URL_PUBLICA}/#/cita/{cita['token']}",
        "BEGIN:VALARM", "TRIGGER:-PT1H", "ACTION:DISPLAY", "DESCRIPTION:Recordatorio de tu cita", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(texto) + "\r\n"


def _plantilla(titulo: str, intro: str, cita: dict, negocio: dict, cta: bool = True) -> str:
    e = html.escape
    enlace = f"{config.URL_PUBLICA}/#/cita/{cita['token']}"
    filas = [("Servicio", cita["servicio"]), ("Con", cita["barbero"]), ("Cuándo", fecha_larga(cita["inicio"])),
             ("Precio", pesos(cita["precio_centavos"])), ("Dónde", negocio["direccion"])]
    tabla = "".join(f"<tr><td style='padding:4px 12px 4px 0;color:#666'>{e(a)}</td><td><b>{e(b)}</b></td></tr>"
                    for a, b in filas)
    boton = (f"<p><a href='{e(enlace)}' style='display:inline-block;background:#1f2937;color:#fff;padding:10px 16px;"
             f"border-radius:8px;text-decoration:none'>Ver, cambiar o cancelar mi cita</a></p>") if cta else ""
    return (f"<div style='font-family:Arial,sans-serif;max-width:520px;color:#111'>"
            f"<h2 style='margin:0 0 8px'>{e(titulo)}</h2><p>Hola {e(cita['cliente'])}, {e(intro)}</p>"
            f"<table style='border-collapse:collapse;margin:12px 0'>{tabla}</table>{boton}"
            f"<p style='color:#666;font-size:13px'>{e(negocio['nombre'])} · {e(negocio['telefono'])}</p></div>")


def _envia_smtp(para: str, asunto: str, cuerpo_html: str, adjunto_ics: str | None) -> None:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = config.SMTP_REMITENTE, para, asunto
    m.set_content("Abre este correo en un programa que muestre HTML.")
    m.add_alternative(cuerpo_html, subtype="html")
    if adjunto_ics:
        m.add_attachment(adjunto_ics.encode(), maintype="text", subtype="calendar", filename="cita.ics")
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PUERTO, timeout=15) as s:
        s.starttls()
        if config.SMTP_USUARIO:
            s.login(config.SMTP_USUARIO, config.SMTP_CLAVE)
        s.send_message(m)


def notifica(c: Conexion, cita_id: str, tipo: str) -> None:
    """tipo: confirmacion | recordatorio | cambio | cancelacion. Sin correo del cliente no hace nada."""
    cita = detalle_cita(c, "id", cita_id)
    if not cita or not cita["correo"]:
        return
    negocio = config_negocio(c)
    textos = {
        "confirmacion": (f"Tu cita en {negocio['nombre']} está confirmada", "Cita confirmada", "tu cita quedó apartada."),
        "recordatorio": (f"Recordatorio: tu cita es {fecha_larga(cita['inicio'])}", "Te esperamos",
                         "te recordamos tu cita. Si no puedes venir, cancélala para liberar el horario."),
        "cambio": ("Tu cita cambió de horario", "Cita actualizada", "estos son los nuevos datos de tu cita."),
        "cancelacion": ("Tu cita fue cancelada", "Cita cancelada", "tu cita se canceló. Puedes reservar otra cuando quieras."),
    }
    asunto, titulo, intro = textos[tipo]
    cuerpo = _plantilla(titulo, intro, cita, negocio, cta=tipo != "cancelacion")
    estado, error = "en_bandeja", ""
    if config.SMTP_HOST:
        try:
            _envia_smtp(cita["correo"], asunto, cuerpo, None if tipo == "cancelacion" else ics(cita, negocio))
            estado = "enviado"
        except Exception as e:  # noqa: BLE001
            estado, error = "error", str(e)[:300]
            log.warning("No se pudo enviar el correo a %s: %s", cita["correo"], e)
    c.ejecuta("INSERT INTO correos (id, para, asunto, html, tipo, cita_id, estado, error, creado) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (nuevo_id(), cita["correo"], asunto, cuerpo, tipo, cita_id, estado, error,
               dt.datetime.now(config.ZONA).replace(tzinfo=None).isoformat(timespec="microseconds")))


def envia_recordatorios() -> int:
    """Manda el recordatorio a las citas confirmadas que empiezan dentro de las próximas N horas."""
    enviados = 0
    with bd().tx() as c:
        horas = config_negocio(c)["horas_recordatorio"]
        momento = ahora()
        pendientes = c.todos("SELECT id FROM citas WHERE estado = 'confirmada' AND recordatorio_enviado = ? "
                             "AND inicio > ? AND inicio <= ?",
                             (False, iso(momento), iso(momento + dt.timedelta(hours=horas))))
        for p in pendientes:
            notifica(c, p["id"], "recordatorio")
            c.ejecuta("UPDATE citas SET recordatorio_enviado = ? WHERE id = ?", (True, p["id"]))
            enviados += 1
    return enviados


async def ciclo_recordatorios(cada_segundos: int = 60) -> None:
    while True:
        try:
            n = await asyncio.to_thread(envia_recordatorios)
            if n:
                log.info("Recordatorios enviados: %d", n)
        except Exception as e:  # noqa: BLE001
            log.warning("Fallo al enviar recordatorios: %s", e)
        await asyncio.sleep(cada_segundos)
