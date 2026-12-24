"""Reportes del negocio: ingresos, servicios, ocupación por barbero, horas pico, faltas y clientes.

Se calculan en Python a partir de las citas del periodo (para una barbería son cientos o miles de filas), así
la misma lógica funciona igual en PostgreSQL y en SQLite.
"""
from __future__ import annotations

import datetime as dt
import io
from collections import Counter, defaultdict

from .agenda import a_minutos, fecha_hora, iso
from .db import Conexion


def _citas(c: Conexion, desde: dt.date, hasta: dt.date, barbero_id: str | None) -> list[dict]:
    sql = ("SELECT ci.id, ci.cliente_id, ci.barbero_id, ci.inicio, ci.fin, ci.estado, ci.precio_centavos, ci.origen, "
           "s.nombre AS servicio, b.nombre AS barbero, b.color FROM citas ci JOIN servicios s ON s.id = ci.servicio_id "
           "JOIN barberos b ON b.id = ci.barbero_id WHERE ci.inicio >= ? AND ci.inicio < ?")
    params: list = [iso(dt.datetime.combine(desde, dt.time())), iso(dt.datetime.combine(hasta + dt.timedelta(days=1), dt.time()))]
    if barbero_id:
        sql += " AND ci.barbero_id = ?"
        params.append(barbero_id)
    return c.todos(sql + " ORDER BY ci.inicio", params)


def _minutos_disponibles(c: Conexion, barbero_id: str, desde: dt.date, hasta: dt.date) -> int:
    turnos = defaultdict(list)
    for h in c.todos("SELECT dia_semana, inicio, fin FROM horarios WHERE barbero_id = ?", (barbero_id,)):
        turnos[h["dia_semana"]].append(a_minutos(h["fin"]) - a_minutos(h["inicio"]))
    total = 0
    d = desde
    while d <= hasta:
        total += sum(turnos.get(d.weekday(), []))
        d += dt.timedelta(days=1)
    bloqueado = 0
    for b in c.todos("SELECT inicio, fin FROM bloqueos WHERE (barbero_id = ? OR barbero_id IS NULL) AND inicio < ? AND fin > ?",
                     (barbero_id, iso(dt.datetime.combine(hasta + dt.timedelta(days=1), dt.time())),
                      iso(dt.datetime.combine(desde, dt.time())))):
        bloqueado += int((fecha_hora(b["fin"]) - fecha_hora(b["inicio"])).total_seconds() // 60)
    return max(0, total - bloqueado)


def reporte(c: Conexion, desde: dt.date, hasta: dt.date, barbero_id: str | None = None) -> dict:
    citas = _citas(c, desde, hasta, barbero_id)
    hechas = [x for x in citas if x["estado"] == "completada"]
    faltas = [x for x in citas if x["estado"] == "no_asistio"]
    ingresos = sum(x["precio_centavos"] for x in hechas)

    # Periodo anterior del mismo largo, para comparar
    largo = (hasta - desde).days + 1
    previas = _citas(c, desde - dt.timedelta(days=largo), desde - dt.timedelta(days=1), barbero_id)
    ingresos_previos = sum(x["precio_centavos"] for x in previas if x["estado"] == "completada")

    por_dia = defaultdict(lambda: {"ingresos": 0, "citas": 0})
    d = desde
    while d <= hasta:
        por_dia[d.isoformat()]
        d += dt.timedelta(days=1)
    for x in hechas:
        k = x["inicio"][:10]
        por_dia[k]["ingresos"] += x["precio_centavos"]
        por_dia[k]["citas"] += 1

    servicios = defaultdict(lambda: {"cantidad": 0, "ingresos": 0})
    for x in hechas:
        servicios[x["servicio"]]["cantidad"] += 1
        servicios[x["servicio"]]["ingresos"] += x["precio_centavos"]

    barberos = []
    filtro = "WHERE id = ?" if barbero_id else ""
    for b in c.todos(f"SELECT id, nombre, color FROM barberos {filtro} ORDER BY orden, nombre", (barbero_id,) if barbero_id else ()):
        suyas = [x for x in citas if x["barbero_id"] == b["id"]]
        ocupados = sum(int((fecha_hora(x["fin"]) - fecha_hora(x["inicio"])).total_seconds() // 60)
                       for x in suyas if x["estado"] in ("confirmada", "completada"))
        disponibles = _minutos_disponibles(c, b["id"], desde, hasta)
        barberos.append({
            "id": b["id"], "nombre": b["nombre"], "color": b["color"],
            "citas": sum(1 for x in suyas if x["estado"] == "completada"),
            "ingresos": sum(x["precio_centavos"] for x in suyas if x["estado"] == "completada"),
            "faltas": sum(1 for x in suyas if x["estado"] == "no_asistio"),
            "ocupacion": round(100 * ocupados / disponibles, 1) if disponibles else 0.0,
        })

    # Horas pico: citas que sí ocupaban la silla (incluye faltas: el lugar estaba apartado)
    pico = Counter()
    for x in citas:
        if x["estado"] != "cancelada":
            i = fecha_hora(x["inicio"])
            pico[(i.weekday(), i.hour)] += 1
    horas = sorted({h for _, h in pico}) or list(range(9, 21))
    horas = list(range(min(horas), max(horas) + 1))

    primeras = {f["cliente_id"]: f["primera"] for f in c.todos(
        "SELECT cliente_id, MIN(inicio) AS primera FROM citas WHERE estado IN ('completada', 'confirmada', 'no_asistio') "
        "GROUP BY cliente_id")}
    atendidos = {x["cliente_id"] for x in hechas}
    inicio_periodo = iso(dt.datetime.combine(desde, dt.time()))
    nuevos = sum(1 for cid in atendidos if primeras.get(cid, "") >= inicio_periodo)

    return {
        "desde": desde.isoformat(), "hasta": hasta.isoformat(),
        "totales": {
            "ingresos": ingresos, "ingresos_previos": ingresos_previos,
            "citas_completadas": len(hechas), "ticket_promedio": round(ingresos / len(hechas)) if hechas else 0,
            "faltas": len(faltas), "canceladas": sum(1 for x in citas if x["estado"] == "cancelada"),
            "tasa_faltas": round(100 * len(faltas) / (len(hechas) + len(faltas)), 1) if (hechas or faltas) else 0.0,
            "por_venir": sum(1 for x in citas if x["estado"] == "confirmada"),
            "clientes_atendidos": len(atendidos), "clientes_nuevos": nuevos,
        },
        "por_dia": [{"fecha": k, **v} for k, v in sorted(por_dia.items())],
        "servicios": sorted(({"servicio": k, **v} for k, v in servicios.items()), key=lambda x: -x["ingresos"]),
        "barberos": barberos,
        "horas_pico": {"horas": horas, "dias": [[pico.get((d, h), 0) for h in horas] for d in range(7)]},
        "origen": dict(Counter(x["origen"] for x in citas if x["estado"] != "cancelada")),
    }


def excel(r: dict, negocio: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    negrita, fondo = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2937")

    def hoja(ws, titulo, encabezados, filas, formatos=None):
        ws.title = titulo
        ws.append(encabezados)
        for celda in ws[1]:
            celda.font, celda.fill = negrita, fondo
        for f in filas:
            ws.append(f)
        for i, fmt in (formatos or {}).items():
            for fila in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                for celda in fila:
                    celda.number_format = fmt
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(x.value or "")) for x in col) + 2))

    t = r["totales"]
    hoja(wb.active, "Resumen", ["Concepto", "Valor"], [
        ["Negocio", negocio], ["Periodo", f"{r['desde']} a {r['hasta']}"],
        ["Ingresos", t["ingresos"] / 100], ["Ingresos del periodo anterior", t["ingresos_previos"] / 100],
        ["Citas completadas", t["citas_completadas"]], ["Ticket promedio", t["ticket_promedio"] / 100],
        ["Faltas", t["faltas"]], ["Tasa de faltas (%)", t["tasa_faltas"]], ["Canceladas", t["canceladas"]],
        ["Clientes atendidos", t["clientes_atendidos"]], ["Clientes nuevos", t["clientes_nuevos"]]])
    hoja(wb.create_sheet(), "Por día", ["Fecha", "Citas", "Ingresos"],
         [[d["fecha"], d["citas"], d["ingresos"] / 100] for d in r["por_dia"]], {3: '"$"#,##0.00'})
    hoja(wb.create_sheet(), "Servicios", ["Servicio", "Cantidad", "Ingresos"],
         [[s["servicio"], s["cantidad"], s["ingresos"] / 100] for s in r["servicios"]], {3: '"$"#,##0.00'})
    hoja(wb.create_sheet(), "Barberos", ["Barbero", "Citas", "Ingresos", "Faltas", "Ocupación (%)"],
         [[b["nombre"], b["citas"], b["ingresos"] / 100, b["faltas"], b["ocupacion"]] for b in r["barberos"]], {3: '"$"#,##0.00'})
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    hoja(wb.create_sheet(), "Horas pico", ["Día"] + [f"{h}:00" for h in r["horas_pico"]["horas"]],
         [[dias[i]] + fila for i, fila in enumerate(r["horas_pico"]["dias"])])
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()
