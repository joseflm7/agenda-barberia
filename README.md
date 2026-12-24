# Agenda de barbería

Sistema de citas para una barbería: los clientes reservan en línea desde el celular, el negocio maneja la agenda de cada barbero con usuarios y permisos, se mandan confirmaciones y recordatorios, y el dueño ve reportes de ingresos, ocupación y horas pico.

**Demo:** https://agenda-barberia-t937.onrender.com · Panel: entra con uno de los usuarios de prueba que aparecen en la pantalla de inicio de sesión (dueño, recepción o barbero). El plan gratuito tarda ~1 minuto en despertar la primera vez. La barbería y todos sus datos son **ficticios** y se restablecen cada 24 horas.

![Reserva en línea desde el celular](docs/reservar.png)

## Qué hace

**Para el cliente (página pública, pensada para celular)**
- Reserva en 4 pasos: servicio → barbero (o "con quien esté libre") → día y hora → datos. Solo se ofrecen horas en las que el servicio cabe completo.
- Confirmación con archivo de calendario (.ics) y un enlace para **cambiar o cancelar** la cita sin llamar (hasta X horas antes, configurable).
- Correo de confirmación y **recordatorio automático** un día antes.

**Para el negocio (panel con inicio de sesión)**
- **Agenda por barbero**: vista de día con una columna por barbero (turnos, descansos, ausencias y la hora actual) y vista de semana. Clic en un hueco para agendar a alguien que llega o llama; clic en una cita para marcarla como atendida o falta, moverla de hora, de barbero o de servicio, o cancelarla avisando al cliente.
- **Clientes**: historial, visitas, faltas, lo que ha gastado y notas; búsqueda por nombre, teléfono o correo. Un cliente se reconoce por su teléfono aunque lo escriba con espacios o con +52.
- **Equipo**: barberos con su color, los servicios que hace y su horario semanal (con turnos partidos). Si un cambio de horario deja citas fuera, el sistema las lista para reacomodarlas.
- **Ausencias y días cerrados**: quitan esas horas de la reserva en línea y avisan qué citas ya estaban.
- **Reportes**: ingresos contra el periodo anterior, ticket promedio, tasa de faltas, clientes nuevos, ingresos por día, servicios más vendidos, ocupación del horario de cada barbero, horas pico y por dónde llegan las reservas. Descarga en Excel.
- **Correos**: bandeja con lo que recibió (o recibiría) cada cliente.

![Agenda del día por barbero](docs/agenda.png)

![Reportes](docs/reportes.png)

## Roles y permisos

| | Dueño | Recepción | Barbero |
|---|---|---|---|
| Agenda | de todos | de todos | solo la suya |
| Agendar, mover, cancelar | todos | todos | solo en su agenda |
| Clientes | ver y editar | ver y editar | ver |
| Reportes | todo el negocio | — | solo sus números |
| Correos | sí | sí | — |
| Equipo, servicios, usuarios, reglas | sí | — | — |

Los permisos se revisan en el servidor (no solo se esconden botones): un barbero que pida la cita de otro recibe 404.

## Detalles técnicos que importan

- **Sin citas empalmadas, ni con reservas simultáneas.** Al reservar se bloquea la fila del barbero (`SELECT … FOR UPDATE`) y además PostgreSQL tiene una **restricción de exclusión** (`EXCLUDE USING gist` sobre `tsrange(inicio, fin)` con `btree_gist`): aunque alguien insertara directo en la base, dos citas activas del mismo barbero no se pueden encimar. Una prueba lanza 20 reservas a la misma hora al mismo tiempo y verifica que solo una gana.
- **Seguridad**: contraseñas con scrypt y sal; sesión en cookie `httpOnly` + `SameSite=Lax` firmada (JWT); cabecera obligatoria contra CSRF en todo lo que modifica datos; límite de intentos de inicio de sesión y de reservas por IP; campo trampa contra bots; los correos se muestran en un iframe aislado con `Content-Security-Policy` restrictiva.
- **Horas en la zona del negocio** (`America/Mexico_City` por defecto), anticipación mínima, días máximos y cada cuántos minutos se ofrecen horarios, configurables desde el panel.
- **Recordatorios** con una tarea en segundo plano; con SMTP configurado se envían de verdad con el .ics adjunto, y sin él quedan en la bandeja del panel.
- **27 pruebas automáticas** (pytest) que en GitHub Actions corren dos veces: con SQLite y con **PostgreSQL 16 real**, más la compilación de la interfaz.

| Parte | Tecnología |
|---|---|
| Interfaz | React 19, Vite, Chart.js (sin librería de componentes) |
| API | Python, FastAPI, Pydantic |
| Base de datos | PostgreSQL (psycopg 3); SQLite para desarrollo |
| Sesión y seguridad | PyJWT, scrypt (hashlib) |
| Reportes | openpyxl (Excel) |
| Publicación | Docker (multi-etapa: Node compila la interfaz, Python la sirve) en Render |
| Calidad | pytest + GitHub Actions con servicio PostgreSQL |

```
app/
├── main.py        API: reservas públicas, sesión y panel
├── agenda.py      horas libres, empalmes, creación y validación de citas
├── db.py          PostgreSQL / SQLite, esquema y restricción de exclusión
├── seguridad.py   contraseñas, sesión, roles, CSRF, límites
├── correos.py     plantillas, SMTP o bandeja, .ics y recordatorios
├── reportes.py    ingresos, ocupación, horas pico, Excel
└── demo.py        barbería ficticia con 8 semanas de historial
web/src/
├── publico/       reserva y "mi cita" (cambiar o cancelar)
└── panel/         agenda, clientes, reportes, ausencias, correos, equipo, servicios, ajustes
scripts/crear_dueno.py   primer usuario en una instalación real
```

## Ejecutar

```bash
pip install -r requirements-dev.txt
MODO_DEMO=1 uvicorn app.main:app --reload        # API en :8000 con datos de demostración (SQLite)
cd web && npm install && npm run dev             # interfaz en :5173
pytest -v                                        # pruebas con SQLite
DATABASE_URL=postgresql://... pytest -v          # las mismas pruebas con PostgreSQL
```

Con Docker: `docker build -t agenda . && docker run -p 8000:8000 -e MODO_DEMO=1 agenda`.

Para un negocio real: `DATABASE_URL` (PostgreSQL), `SECRET_KEY` (texto aleatorio largo), `URL_PUBLICA` y, para enviar correos, `SMTP_HOST`, `SMTP_USUARIO`, `SMTP_CLAVE`, `SMTP_REMITENTE`. Sin `MODO_DEMO`, se crea el primer usuario con `python -m scripts.crear_dueno "Nombre" correo@negocio.mx`.

## Límites conocidos

- Los recordatorios salen por correo; por WhatsApp o SMS haría falta un proveedor de pago (Twilio, la API de WhatsApp Business).
- No cobra anticipos en línea.
- Un solo negocio por instalación.
- En la demo pública, si la base PostgreSQL gratuita de Render vence (dura 30 días), la demo sigue funcionando con SQLite.

Proyecto de José Francisco López Macías · Ingeniería en Sistemas Computacionales, TecNM campus Veracruz.
