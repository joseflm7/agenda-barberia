"""Reglas de la agenda: horas libres, empalmes, reservas simultáneas, cambios y cancelaciones."""
import datetime as dt
import threading

from app import agenda as A
from app.db import bd
from tests.conftest import manana, siembra


def reserva(c, inicio, servicio="corte", barbero=None, tel="2871112233", correo="cliente@example.com"):
    return c.post("/api/reservas", json={"servicio_id": servicio, "barbero_id": barbero, "inicio": inicio,
                                         "nombre": "Cliente Prueba", "telefono": tel, "correo": correo})


def test_horas_libres_respetan_turnos_y_descanso(cliente):
    fecha = manana()[:10]
    horas = [h["hora"] for h in cliente.get("/api/disponibilidad", params={"servicio": "barba", "fecha": fecha}).json()["horas"]]
    assert horas[0] == "09:00" and "13:00" in horas
    assert "13:15" not in horas and "14:00" not in horas      # no cabe una hora antes del descanso
    assert "15:00" in horas and horas[-1] == "18:00"          # la última termina justo a la salida


def test_no_se_puede_reservar_dos_veces_la_misma_hora(cliente):
    r1 = reserva(cliente, manana(), barbero="b1")
    assert r1.status_code == 201
    r2 = reserva(cliente, manana("10:15"), barbero="b1", tel="2879998877")   # se empalma con 10:00-10:30
    assert r2.status_code == 409
    r3 = reserva(cliente, manana("10:30"), barbero="b1", tel="2879998877")   # justo al terminar: sí
    assert r3.status_code == 201


def test_con_quien_este_libre_reparte_entre_barberos(cliente):
    a = reserva(cliente, manana(), tel="2871111111").json()
    b = reserva(cliente, manana(), tel="2872222222").json()
    assert {a["barbero_id"], b["barbero_id"]} == {"b1", "b2"}
    assert reserva(cliente, manana(), tel="2873333333").status_code == 409


def test_reservas_simultaneas_solo_una_gana(cliente):
    """20 personas intentan la misma hora con el mismo barbero al mismo tiempo."""
    resultados = []

    def intenta(i):
        resultados.append(reserva(cliente, manana("11:00"), barbero="b1", tel=f"28700000{i:02d}").status_code)

    hilos = [threading.Thread(target=intenta, args=(i,)) for i in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert resultados.count(201) == 1 and resultados.count(409) == 19
    with bd().tx(escritura=False) as c:
        assert c.valor("SELECT COUNT(*) AS n FROM citas WHERE barbero_id = 'b1'") == 1


def test_anticipacion_y_dias_maximos(cliente):
    momento = A.ahora() + dt.timedelta(minutes=20)
    assert reserva(cliente, momento.strftime("%Y-%m-%dT%H:%M")).status_code in (409, 422)
    assert reserva(cliente, manana(dias=45)).status_code == 409


def test_bloqueo_quita_horas(cliente):
    fecha = manana()[:10]
    with bd().tx() as c:
        c.ejecuta("INSERT INTO bloqueos (id, barbero_id, inicio, fin, motivo) VALUES ('x', NULL, ?, ?, 'Cerrado')",
                  (f"{fecha}T00:00:00", f"{fecha}T23:59:00"))
    assert cliente.get("/api/disponibilidad", params={"servicio": "corte", "fecha": fecha}).json()["horas"] == []
    assert reserva(cliente, manana()).status_code == 409


def test_datos_del_cliente_se_validan(cliente):
    r = cliente.post("/api/reservas", json={"servicio_id": "corte", "inicio": manana(), "nombre": "A", "telefono": "123"})
    assert r.status_code == 422
    r = reserva(cliente, manana(), tel="12345")
    assert r.status_code == 422 and "10 dígitos" in r.json()["detail"]
    r = cliente.post("/api/reservas", json={"servicio_id": "corte", "inicio": manana(), "nombre": "Bot", "telefono": "2871112233",
                                            "sitio_web": "http://spam"})
    assert r.status_code == 400


def test_mismo_telefono_es_el_mismo_cliente(cliente):
    reserva(cliente, manana("09:00"), tel="287 111 2233")
    reserva(cliente, manana("12:00"), tel="+52 2871112233")
    with bd().tx(escritura=False) as c:
        assert c.valor("SELECT COUNT(*) AS n FROM clientes") == 1


def test_cambiar_y_cancelar_con_el_enlace(cliente):
    cita = reserva(cliente, manana(), barbero="b1").json()
    t = cita["token"]
    libres = cliente.get(f"/api/citas/{t}/disponibilidad", params={"fecha": manana()[:10], "barbero": "b1"}).json()["horas"]
    assert any(h["hora"] == "10:00" for h in libres)          # su propio horario cuenta como libre al cambiar
    r = cliente.post(f"/api/citas/{t}/cambiar", json={"inicio": manana("16:00")})
    assert r.status_code == 200 and r.json()["inicio"].endswith("16:00:00")
    assert reserva(cliente, manana(), barbero="b1", tel="2875554433").status_code == 201   # la hora vieja quedó libre
    r = cliente.post(f"/api/citas/{t}/cancelar")
    assert r.json()["estado"] == "cancelada" and not r.json()["se_puede_cambiar"]
    assert cliente.post(f"/api/citas/{t}/cancelar").status_code == 409


def test_no_se_cancela_en_linea_a_ultima_hora(cliente):
    with bd().tx() as c:
        cl = A.cliente_para(c, "Ana", "2870000000", "")
        inicio = (A.ahora() + dt.timedelta(minutes=90)).replace(minute=0)
        dia = inicio.date().weekday()
        c.ejecuta("INSERT INTO horarios (id, barbero_id, dia_semana, inicio, fin) VALUES ('h', 'b2', ?, '00:00', '23:59')", (dia,))
        cita = A.crea_cita(c, cliente_id=cl, barbero_id="b2", servicio_id="corte", inicio=inicio, origen="recepcion", desde_panel=True)
    r = cliente.post(f"/api/citas/{cita['token']}/cancelar")
    assert r.status_code == 409 and "Llámanos" in r.json()["detail"]


def test_calendario_ics(cliente):
    t = reserva(cliente, manana()).json()["token"]
    ics = cliente.get(f"/api/citas/{t}/calendario.ics").text
    assert "BEGIN:VEVENT" in ics and "TZID=America/Mexico_City" in ics and "SUMMARY:Corte" in ics


def test_dias_con_lugar(cliente):
    dias = cliente.get("/api/dias", params={"servicio": "corte"}).json()
    assert len(dias) == 31 and dias[2]["libres"] > 20


def test_huecos_directo_sin_api():
    siembra(dias_trabajo=[(A.ahora().date() + dt.timedelta(days=3)).weekday()], turnos=(("10:00", "11:00"),))
    with bd().tx(escritura=False) as c:
        horas = A.huecos(c, "corte", A.ahora().date() + dt.timedelta(days=3))
    assert [h["hora"] for h in horas] == ["10:00", "10:15", "10:30"] and horas[0]["barberos"] == ["b1", "b2"]


def test_la_base_rechaza_empalmes_aunque_se_salte_la_aplicacion(cliente):
    """En PostgreSQL una restricción de exclusión impide dos citas activas empalmadas del mismo barbero."""
    import pytest

    from app.db import Empalme
    if not bd().pg:
        pytest.skip("La restricción de exclusión solo existe en PostgreSQL")
    with bd().tx() as c:
        cl = A.cliente_para(c, "Ana", "2870000000", "")
    sql = ("INSERT INTO citas (id, cliente_id, barbero_id, servicio_id, inicio, fin, estado, precio_centavos, origen, token, notas, "
           "recordatorio_enviado, creada, actualizada) VALUES (?, ?, 'b1', 'corte', ?, ?, 'confirmada', 100, 'recepcion', ?, '', ?, ?, ?)")
    ahora = A.iso(A.ahora())
    with bd().tx() as c:
        c.ejecuta(sql, ("a", cl, manana("10:00"), manana("10:30"), "t1", False, ahora, ahora))
    with pytest.raises(Empalme):
        with bd().tx() as c:
            c.ejecuta(sql, ("b", cl, manana("10:15"), manana("10:45"), "t2", False, ahora, ahora))
