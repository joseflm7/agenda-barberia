"""Datos FICTICIOS para la demo pública: una barbería inventada con historial y citas futuras.

Todo se genera en relación con la fecha de hoy, así la agenda y los reportes siempre se ven "vivos".
En la demo los datos se restablecen cada 24 horas (cualquiera puede entrar como dueño y moverlos).
"""
from __future__ import annotations

import datetime as dt
import random

from .agenda import ACTIVAS, CONFIG_INICIAL, ahora, iso, nuevo_id, nuevo_token, turnos
from .db import BaseDatos
from .seguridad import hash_clave

CLAVE_DEMO = "demo1234"
USUARIOS_DEMO = [
    ("Jorge Salinas", "dueno@demo.mx", "dueno", None),
    ("Mariana López", "recepcion@demo.mx", "recepcion", None),
    ("Carlos Méndez", "carlos@demo.mx", "barbero", "b1"),
]
BARBEROS = [
    ("b1", "Carlos Méndez", "Fade y cortes modernos. 8 años de experiencia.", "#257de0"),
    ("b2", "Luis Ortega", "Afeitado clásico con navaja y toalla caliente.", "#f47230"),
    ("b3", "Ana Ruiz", "Cortes para niños y diseño de barba.", "#00b894"),
]
SERVICIOS = [  # id, nombre, descripción, minutos, precio, quiénes lo hacen
    ("s1", "Corte clásico", "Corte con tijera o máquina, lavado y peinado.", 40, 180_00, ("b1", "b2", "b3")),
    ("s2", "Corte y barba", "Corte completo más arreglo de barba con navaja.", 60, 280_00, ("b1", "b2", "b3")),
    ("s3", "Arreglo de barba", "Perfilado y rebajado de barba con aceite.", 30, 130_00, ("b1", "b2", "b3")),
    ("s4", "Afeitado clásico", "Afeitado con navaja, toalla caliente y bálsamo.", 45, 200_00, ("b2",)),
    ("s5", "Corte infantil", "Para menores de 12 años.", 30, 140_00, ("b1", "b3")),
    ("s6", "Fade de diseño", "Degradado con líneas o figura a elección.", 60, 260_00, ("b1",)),
]
PESOS_SERVICIO = {"s1": 34, "s2": 26, "s3": 14, "s4": 8, "s5": 10, "s6": 8}
# Horario por barbero: día (0 = lunes) → turnos; los lunes la barbería cierra
HORARIOS = {
    "b1": {d: [("10:00", "14:00"), ("15:00", "20:00")] for d in (1, 2, 3, 4, 5)} | {6: [("10:00", "15:00")]},
    "b2": {d: [("10:00", "14:00"), ("15:00", "20:00")] for d in (2, 3, 4, 5)} | {6: [("10:00", "15:00")]},
    "b3": {d: [("09:00", "13:00"), ("14:00", "18:00")] for d in (1, 2, 3, 4, 5)},
}
NOMBRES = ["Juan", "José", "Luis", "Miguel", "Jorge", "Fernando", "Ricardo", "Alejandro", "Diego", "Eduardo", "Raúl",
           "Óscar", "Andrés", "Javier", "Daniel", "Sergio", "Arturo", "Héctor", "Mario", "Roberto", "Emilio", "Iván",
           "Santiago", "Mateo", "Sofía", "Valeria", "Daniela", "Camila", "Paola", "Lucía"]
APELLIDOS = ["García", "Hernández", "Martínez", "López", "González", "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Cruz",
             "Flores", "Gómez", "Morales", "Vázquez", "Jiménez", "Reyes", "Díaz", "Torres", "Gutiérrez", "Ruiz",
             "Mendoza", "Aguilar", "Ortiz", "Castillo", "Romero", "Álvarez", "Chávez", "Ramos", "Domínguez", "Vargas"]


def _sin_acentos(t: str) -> str:
    return t.lower().translate(str.maketrans("áéíóúñ", "aeioun")).replace(" ", "")


def carga(bd: BaseDatos, semanas_atras: int = 8, dias_adelante: int = 14, semilla: int | None = None) -> None:
    rnd = random.Random(semilla if semilla is not None else ahora().date().toordinal())
    momento = ahora()
    hoy = momento.date()
    with bd.tx() as c:
        for k, v in CONFIG_INICIAL.items():
            c.ejecuta("INSERT INTO negocio (clave, valor) VALUES (?, ?)", (k, v))
        c.ejecuta("INSERT INTO negocio (clave, valor) VALUES (?, ?)", ("demo_cargada", iso(momento)))
        for i, (bid, nombre, bio, color) in enumerate(BARBEROS):
            c.ejecuta("INSERT INTO barberos (id, nombre, bio, color, activo, orden) VALUES (?, ?, ?, ?, ?, ?)",
                      (bid, nombre, bio, color, True, i))
            for dia, rangos in HORARIOS[bid].items():
                for a, b in rangos:
                    c.ejecuta("INSERT INTO horarios (id, barbero_id, dia_semana, inicio, fin) VALUES (?, ?, ?, ?, ?)",
                              (nuevo_id(), bid, dia, a, b))
        for i, (sid, nombre, desc, minutos, precio, quienes) in enumerate(SERVICIOS):
            c.ejecuta("INSERT INTO servicios (id, nombre, descripcion, duracion_min, precio_centavos, activo, orden) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (sid, nombre, desc, minutos, precio, True, i))
            for bid in quienes:
                c.ejecuta("INSERT INTO barbero_servicios (barbero_id, servicio_id) VALUES (?, ?)", (bid, sid))
        clave = hash_clave(CLAVE_DEMO)
        for nombre, correo, rol, bid in USUARIOS_DEMO:
            c.ejecuta("INSERT INTO usuarios (id, nombre, correo, hash, rol, barbero_id, activo, creado) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (nuevo_id(), nombre, correo, clave, rol, bid, True, iso(momento)))

        # Días cerrados y una ausencia
        for fecha, motivo in ((dt.date(hoy.year, 12, 25), "Navidad: cerrado"), (dt.date(hoy.year + 1, 1, 1), "Año Nuevo: cerrado")):
            if hoy <= fecha <= hoy + dt.timedelta(days=dias_adelante):
                c.ejecuta("INSERT INTO bloqueos (id, barbero_id, inicio, fin, motivo) VALUES (?, NULL, ?, ?, ?)",
                          (nuevo_id(), iso(dt.datetime.combine(fecha, dt.time(0))),
                           iso(dt.datetime.combine(fecha + dt.timedelta(days=1), dt.time(0))), motivo))
        ausencia = hoy + dt.timedelta(days=(1 - hoy.weekday()) % 7 + 7)       # martes de la próxima semana
        c.ejecuta("INSERT INTO bloqueos (id, barbero_id, inicio, fin, motivo) VALUES (?, 'b3', ?, ?, ?)",
                  (nuevo_id(), iso(dt.datetime.combine(ausencia, dt.time(0))),
                   iso(dt.datetime.combine(ausencia + dt.timedelta(days=1), dt.time(0))), "Curso de capacitación"))
        bloqueos = [(x["barbero_id"], x["inicio"], x["fin"]) for x in c.todos("SELECT barbero_id, inicio, fin FROM bloqueos")]

        # Clientes: unos pocos frecuentes y muchos ocasionales
        clientes = []
        usados = set()
        for i in range(420):
            nombre = f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)}"
            while nombre in usados:
                nombre = f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)}"
            usados.add(nombre)
            correo = f"{_sin_acentos(nombre).replace('.', '')}{rnd.randint(1, 99)}@example.com" if rnd.random() < 0.65 else ""
            telefono = f"287{rnd.randint(1000000, 9999999)}"
            cid = nuevo_id()
            creado = momento - dt.timedelta(days=rnd.randint(semanas_atras * 7, semanas_atras * 7 + 300))
            c.ejecuta("INSERT INTO clientes (id, nombre, telefono, correo, notas, creado) VALUES (?, ?, ?, ?, ?, ?)",
                      (cid, nombre, telefono, correo, "", iso(creado)))
            clientes.append(cid)
        pesos_cliente = [1 / (i + 25) ** 0.9 for i in range(len(clientes))]

        servicios = {s[0]: s for s in SERVICIOS}
        inicio = hoy - dt.timedelta(days=semanas_atras * 7)
        d = inicio
        while d <= hoy + dt.timedelta(days=dias_adelante):
            for bid, _, _, _ in BARBEROS:
                propios = [s for s in servicios.values() if bid in s[5]]
                for t0, t1 in turnos(c, bid, d):
                    m = t0
                    while m < t1:
                        hora = m // 60
                        # Más demanda en la tarde y los fines de semana; el futuro se va llenando con el tiempo
                        base = 0.55 + (0.15 if hora >= 17 else 0) + (0.2 if d.weekday() in (4, 5) else 0)
                        if d > hoy:
                            base *= max(0.08, 0.5 - 0.06 * (d - hoy).days)
                        if rnd.random() > base:
                            m += 15
                            continue
                        s = rnd.choices(propios, weights=[PESOS_SERVICIO[x[0]] for x in propios])[0]
                        if m + s[3] > t1:
                            m += 15
                            continue
                        ini = dt.datetime.combine(d, dt.time(m // 60, m % 60))
                        fin = ini + dt.timedelta(minutes=s[3])
                        if any((b is None or b == bid) and iso(ini) < f and a < iso(fin) for b, a, f in bloqueos):
                            m += 15
                            continue
                        if fin <= momento:
                            estado = rnd.choices(["completada", "no_asistio", "cancelada"], [88, 6, 6])[0]
                        else:
                            estado = rnd.choices(["confirmada", "cancelada"], [95, 5])[0]
                        origen = rnd.choices(["en_linea", "recepcion", "telefono"], [58, 30, 12])[0]
                        creada = ini - dt.timedelta(hours=rnd.randint(2, 24 * 9))
                        c.ejecuta(
                            "INSERT INTO citas (id, cliente_id, barbero_id, servicio_id, inicio, fin, estado, precio_centavos, "
                            "origen, token, notas, recordatorio_enviado, creada, actualizada) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?)",
                            (nuevo_id(), rnd.choices(clientes, pesos_cliente)[0], bid, s[0], iso(ini), iso(fin), estado,
                             s[4], origen, nuevo_token(), fin <= momento, iso(min(creada, momento)), iso(min(creada, momento))))
                        # una cancelada deja el lugar libre: a veces alguien más lo toma
                        m += s[3] if estado in ACTIVAS or estado == "no_asistio" else 15
            d += dt.timedelta(days=1)


def necesita_recarga(bd: BaseDatos, horas: int = 24) -> bool:
    try:
        with bd.tx(escritura=False) as c:
            cargada = c.valor("SELECT valor FROM negocio WHERE clave = 'demo_cargada'")
    except Exception:  # noqa: BLE001
        return True
    if not cargada:
        return True
    return ahora() - dt.datetime.fromisoformat(cargada) > dt.timedelta(hours=horas)


def restablece(bd: BaseDatos) -> None:
    bd.vacia()
    carga(bd)
    # Algunos correos de ejemplo en la bandeja: confirmaciones de las próximas citas en línea
    from .correos import notifica
    with bd.tx() as c:
        proximas = c.todos("SELECT ci.id FROM citas ci JOIN clientes cl ON cl.id = ci.cliente_id WHERE ci.estado = 'confirmada' "
                           "AND ci.origen = 'en_linea' AND cl.correo <> '' ORDER BY ci.creada DESC LIMIT 6")
        for p in proximas:
            notifica(c, p["id"], "confirmacion")
