"""Panel del negocio: sesión, permisos por rol, citas, horarios, recordatorios y reportes."""
import datetime as dt

from app import agenda as A
from app.correos import envia_recordatorios
from app.db import bd
from app.seguridad import hash_clave, verifica_clave
from tests.conftest import entra, manana


def test_contrasenas_con_sal():
    a, b = hash_clave("secreto123"), hash_clave("secreto123")
    assert a != b and a.startswith("scrypt$")
    assert verifica_clave("secreto123", a) and not verifica_clave("otra", a)


def test_sesion_y_limite_de_intentos(cliente):
    assert cliente.get("/api/panel/agenda").status_code == 401
    for _ in range(5):
        assert cliente.post("/api/auth/entrar", json={"correo": "dueno@x.mx", "clave": "mala"}).status_code == 401
    assert cliente.post("/api/auth/entrar", json={"correo": "dueno@x.mx", "clave": "clave1234"}).status_code == 429


def test_la_cookie_es_httponly(cliente):
    r = cliente.post("/api/auth/entrar", json={"correo": "dueno@x.mx", "clave": "clave1234"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_cambios_requieren_cabecera_anti_csrf(cliente):
    entra(cliente, "dueno@x.mx")
    del cliente.headers["X-Agenda"]
    r = cliente.post("/api/panel/servicios", json={"nombre": "Tinte", "duracion_min": 60, "precio_centavos": 30000})
    assert r.status_code == 403
    cliente.headers["X-Agenda"] = "1"
    assert cliente.post("/api/panel/servicios", json={"nombre": "Tinte", "duracion_min": 60, "precio_centavos": 30000}).status_code == 201


def test_permisos_por_rol(cliente):
    entra(cliente, "uno@x.mx")                       # barbero b1
    assert cliente.get("/api/panel/usuarios").status_code == 403
    assert cliente.post("/api/panel/servicios", json={"nombre": "X", "duracion_min": 30, "precio_centavos": 1}).status_code == 403
    r = cliente.post("/api/panel/citas", json={"nombre": "Ana", "telefono": "2870001111", "barbero_id": "b2",
                                               "servicio_id": "corte", "inicio": manana()})
    assert r.status_code == 403                      # no puede agendar en la silla de otro
    r = cliente.post("/api/panel/citas", json={"nombre": "Ana", "telefono": "2870001111", "barbero_id": "b1",
                                               "servicio_id": "corte", "inicio": manana()})
    assert r.status_code == 201
    assert cliente.get("/api/panel/reportes").json()["barberos"][0]["id"] == "b1"   # sus propios números
    cliente.post("/api/auth/salir")
    entra(cliente, "recepcion@x.mx")
    assert cliente.get("/api/panel/reportes").status_code == 403    # recepción no ve ingresos
    assert len(cliente.get("/api/panel/agenda", params={"desde": manana()[:10]}).json()["barberos"]) == 2


def test_barbero_solo_ve_su_agenda(cliente):
    entra(cliente, "recepcion@x.mx")
    for b, tel in (("b1", "2871110000"), ("b2", "2872220000")):
        cliente.post("/api/panel/citas", json={"nombre": "Cliente", "telefono": tel, "barbero_id": b, "servicio_id": "corte",
                                               "inicio": manana()})
    cliente.post("/api/auth/salir")
    entra(cliente, "uno@x.mx")
    agenda = cliente.get("/api/panel/agenda", params={"desde": manana()[:10]}).json()
    assert {c["barbero_id"] for c in agenda["citas"]} == {"b1"}
    with bd().tx(escritura=False) as c:
        ajena = c.valor("SELECT id FROM citas WHERE barbero_id = 'b2'")
    assert cliente.patch(f"/api/panel/citas/{ajena}", json={"estado": "completada"}).status_code == 404


def test_mover_cita_y_estados(cliente):
    entra(cliente, "recepcion@x.mx")
    a = cliente.post("/api/panel/citas", json={"nombre": "Ana", "telefono": "2870001111", "barbero_id": "b1",
                                               "servicio_id": "corte", "inicio": manana("10:00")}).json()
    b = cliente.post("/api/panel/citas", json={"nombre": "Beto", "telefono": "2870002222", "barbero_id": "b1",
                                               "servicio_id": "corte", "inicio": manana("11:00")}).json()
    assert cliente.patch(f"/api/panel/citas/{b['id']}", json={"inicio": manana("10:15")}).status_code == 409
    r = cliente.patch(f"/api/panel/citas/{b['id']}", json={"barbero_id": "b2", "inicio": manana("10:00")})
    assert r.status_code == 200 and r.json()["barbero_id"] == "b2"
    r = cliente.patch(f"/api/panel/citas/{a['id']}", json={"servicio_id": "barba"})
    assert r.json()["precio_centavos"] == 250_00 and r.json()["fin"].endswith("11:00:00")
    assert cliente.patch(f"/api/panel/citas/{a['id']}", json={"estado": "cancelada"}).json()["estado"] == "cancelada"
    # otra cita toma el lugar; reactivar la cancelada ya no se puede
    cliente.post("/api/panel/citas", json={"nombre": "Caro", "telefono": "2870003333", "barbero_id": "b1",
                                           "servicio_id": "corte", "inicio": manana("10:00")})
    assert cliente.patch(f"/api/panel/citas/{a['id']}", json={"estado": "confirmada"}).status_code == 409


def test_horario_invalido_y_citas_fuera(cliente):
    entra(cliente, "recepcion@x.mx")
    cliente.post("/api/panel/citas", json={"nombre": "Ana", "telefono": "2870001111", "barbero_id": "b1",
                                           "servicio_id": "corte", "inicio": manana("17:00")})
    cliente.post("/api/auth/salir")
    entra(cliente, "dueno@x.mx")
    dia = A.fecha_hora(manana()).weekday()
    r = cliente.put("/api/panel/barberos/b1/horario", json=[{"dia_semana": dia, "inicio": "10:00", "fin": "09:00"}])
    assert r.status_code == 422
    r = cliente.put("/api/panel/barberos/b1/horario", json=[{"dia_semana": dia, "inicio": "09:00", "fin": "13:00"},
                                                            {"dia_semana": dia, "inicio": "12:00", "fin": "16:00"}])
    assert r.status_code == 422 and "empalman" in r.json()["detail"]
    r = cliente.put("/api/panel/barberos/b1/horario", json=[{"dia_semana": dia, "inicio": "09:00", "fin": "14:00"}])
    assert r.status_code == 200 and len(r.json()["citas_fuera_de_horario"]) == 1


def test_bloqueo_avisa_citas_afectadas(cliente):
    entra(cliente, "dueno@x.mx")
    cliente.post("/api/panel/citas", json={"nombre": "Ana", "telefono": "2870001111", "barbero_id": "b2",
                                           "servicio_id": "corte", "inicio": manana("12:00")})
    r = cliente.post("/api/panel/bloqueos", json={"barbero_id": "b2", "inicio": manana("11:00"), "fin": manana("13:00"),
                                                  "motivo": "Doctor"})
    assert r.status_code == 201 and len(r.json()["citas_afectadas"]) == 1


def test_correos_y_recordatorios(cliente):
    r = cliente.post("/api/reservas", json={"servicio_id": "corte", "inicio": manana(dias=1), "nombre": "Ana",
                                            "telefono": "2870001111", "correo": "ana@example.com"})
    assert r.status_code == 201
    with bd().tx() as c:   # la cita empieza dentro de las próximas 24 h → toca recordatorio
        c.ejecuta("UPDATE citas SET inicio = ?, fin = ?", (A.iso(A.ahora() + dt.timedelta(hours=3)),
                                                            A.iso(A.ahora() + dt.timedelta(hours=3, minutes=30))))
    assert envia_recordatorios() == 1
    assert envia_recordatorios() == 0                # no se repite
    entra(cliente, "recepcion@x.mx")
    correos = cliente.get("/api/panel/correos").json()
    assert [c["tipo"] for c in correos] == ["recordatorio", "confirmacion"] and correos[0]["estado"] == "en_bandeja"
    html = cliente.get(f"/api/panel/correos/{correos[1]['id']}")
    assert "Cita confirmada" in html.text and "/#/cita/" in html.text
    assert "default-src 'none'" in html.headers["content-security-policy"]


def test_reportes_cuadran(cliente):
    hoy = A.ahora().date()
    with bd().tx() as c:
        cl = A.cliente_para(c, "Ana", "2870001111", "")
        for i, (estado, servicio, precio) in enumerate((("completada", "corte", 150_00), ("completada", "barba", 250_00),
                                                        ("no_asistio", "corte", 150_00), ("cancelada", "corte", 150_00))):
            ini = dt.datetime.combine(hoy - dt.timedelta(days=3), dt.time(9 + i))
            c.ejecuta("INSERT INTO citas (id, cliente_id, barbero_id, servicio_id, inicio, fin, estado, precio_centavos, origen, token, "
                      "notas, recordatorio_enviado, creada, actualizada) VALUES (?, ?, 'b1', ?, ?, ?, ?, ?, 'en_linea', ?, '', ?, ?, ?)",
                      (A.nuevo_id(), cl, servicio, A.iso(ini), A.iso(ini + dt.timedelta(minutes=30)), estado, precio, A.nuevo_token(),
                       True, A.iso(ini), A.iso(ini)))
    entra(cliente, "dueno@x.mx")
    r = cliente.get("/api/panel/reportes", params={"desde": (hoy - dt.timedelta(days=6)).isoformat(), "hasta": hoy.isoformat()}).json()
    t = r["totales"]
    assert t["ingresos"] == 400_00 and t["citas_completadas"] == 2 and t["ticket_promedio"] == 200_00
    assert t["faltas"] == 1 and t["canceladas"] == 1 and t["tasa_faltas"] == 33.3
    assert t["clientes_nuevos"] == 1
    assert r["servicios"][0] == {"servicio": "Barba", "cantidad": 1, "ingresos": 250_00}
    b1 = next(b for b in r["barberos"] if b["id"] == "b1")
    assert b1["ocupacion"] == round(100 * 60 / (7 * 9 * 60), 1)      # 2 citas de 30 min en 7 días de 9 h
    assert sum(map(sum, r["horas_pico"]["dias"])) == 3                 # la cancelada no cuenta
    x = cliente.get("/api/panel/reportes/excel")
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_usuarios_y_negocio(cliente):
    entra(cliente, "dueno@x.mx")
    r = cliente.post("/api/panel/usuarios", json={"nombre": "Nuevo", "correo": "nuevo@x.mx", "rol": "barbero", "clave": "corta"})
    assert r.status_code == 422
    r = cliente.post("/api/panel/usuarios", json={"nombre": "Nuevo", "correo": "nuevo@x.mx", "rol": "barbero", "clave": "segura123"})
    assert r.status_code == 422 and "ligado" in r.json()["detail"]
    r = cliente.post("/api/panel/usuarios", json={"nombre": "Nuevo", "correo": "nuevo@x.mx", "rol": "barbero",
                                                  "barbero_id": "b2", "clave": "segura123"})
    assert r.status_code == 201
    yo = cliente.get("/api/auth/yo").json()
    assert cliente.put(f"/api/panel/usuarios/{yo['id']}", json={"nombre": "Dueña", "correo": "dueno@x.mx", "rol": "recepcion"}).status_code == 422
    cfg = cliente.get("/api/panel/negocio").json()
    cfg.update(nombre="Barbería Prueba", dias_max=10)
    assert cliente.put("/api/panel/negocio", json=cfg).status_code == 200
    assert cliente.get("/api/negocio").json()["negocio"]["nombre"] == "Barbería Prueba"
    assert cliente.post("/api/reservas", json={"servicio_id": "corte", "inicio": manana(dias=15), "nombre": "Ana",
                                               "telefono": "2870001111"}).status_code == 409


def test_demo_completa_carga():
    from app import demo
    demo.restablece(bd())
    with bd().tx(escritura=False) as c:
        assert c.valor("SELECT COUNT(*) AS n FROM citas") > 500
        assert c.valor("SELECT COUNT(*) AS n FROM usuarios") == 3
        empalmes = c.valor("SELECT COUNT(*) AS n FROM citas a JOIN citas b ON a.barbero_id = b.barbero_id AND a.id < b.id "
                           "AND a.inicio < b.fin AND b.inicio < a.fin AND a.estado IN ('confirmada', 'completada', 'no_asistio') "
                           "AND b.estado IN ('confirmada', 'completada', 'no_asistio')")
    assert empalmes == 0
