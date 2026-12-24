"""Acceso a la base de datos: PostgreSQL en producción y SQLite para desarrollo y pruebas.

Las consultas se escriben una sola vez con marcadores `?`; la capa los adapta a cada motor. Las fechas se
guardan como TIMESTAMP en PostgreSQL y como texto ISO en SQLite; al leerlas siempre salen como texto
'AAAA-MM-DDTHH:MM:SS' en la hora local del negocio.

Las citas de un mismo barbero no se pueden empalmar. Se garantiza en dos niveles:
1. Al reservar se bloquea la fila del barbero (SELECT … FOR UPDATE) o toda la base en SQLite (BEGIN IMMEDIATE),
   así dos personas no pueden apartar la misma hora al mismo tiempo.
2. En PostgreSQL, además, una restricción de exclusión (btree_gist) rechaza cualquier empalme a nivel de base.
"""
from __future__ import annotations

import datetime as dt
import logging
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

log = logging.getLogger("agenda.db")


class Empalme(Exception):
    """La base rechazó una cita porque se empalma con otra del mismo barbero."""


def _a_texto(v: Any) -> Any:
    if isinstance(v, dt.datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


class Conexion:
    def __init__(self, crudo, pg: bool):
        self.crudo = crudo
        self.pg = pg

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def todos(self, sql: str, params: tuple | list = ()) -> list[dict]:
        cur = self.crudo.cursor()
        cur.execute(self._sql(sql), tuple(params))
        if cur.description is None:
            return []
        cols = [c[0] for c in cur.description]
        return [{k: _a_texto(v) for k, v in zip(cols, fila)} for fila in cur.fetchall()]

    def uno(self, sql: str, params: tuple | list = ()) -> dict | None:
        filas = self.todos(sql, params)
        return filas[0] if filas else None

    def valor(self, sql: str, params: tuple | list = ()):
        fila = self.uno(sql, params)
        return next(iter(fila.values())) if fila else None

    def ejecuta(self, sql: str, params: tuple | list = ()) -> int:
        cur = self.crudo.cursor()
        try:
            cur.execute(self._sql(sql), tuple(params))
        except Exception as e:  # noqa: BLE001
            if "sin_empalmes" in str(e) or "exclusion" in str(e).lower():
                raise Empalme(str(e)) from e
            raise
        return cur.rowcount

    def bloquea_barbero(self, barbero_id: str) -> None:
        """Serializa las reservas de un barbero (en SQLite ya está bloqueada toda la base)."""
        if self.pg:
            self.todos("SELECT id FROM barberos WHERE id = ? FOR UPDATE", (barbero_id,))


class BaseDatos:
    def __init__(self, url: str):
        self.url = url
        self.pg = url.startswith("postgresql")
        self._candado = threading.Lock()   # SQLite: una escritura a la vez dentro del proceso
        if not self.pg:
            self.ruta = url.split("sqlite:///", 1)[1] if url.startswith("sqlite:///") else url

    def _abre(self):
        if self.pg:
            import psycopg  # solo se necesita en producción

            return psycopg.connect(self.url, autocommit=False)
        c = sqlite3.connect(self.ruta, isolation_level=None, check_same_thread=False, timeout=15)
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        return c

    @contextmanager
    def tx(self, escritura: bool = True) -> Iterator[Conexion]:
        """Una transacción: se confirma al salir sin error y se deshace si hay excepción."""
        crudo = self._abre()
        con = Conexion(crudo, self.pg)
        candado = self._candado if (escritura and not self.pg) else None
        if candado:
            candado.acquire()
        try:
            if not self.pg:
                crudo.execute("BEGIN IMMEDIATE" if escritura else "BEGIN")
            yield con
            crudo.commit() if self.pg else crudo.execute("COMMIT")
        except Exception:
            try:
                crudo.rollback() if self.pg else crudo.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            if candado:
                candado.release()
            crudo.close()

    # ------------------------------------------------------------ esquema
    def crea_esquema(self) -> None:
        ts = "TIMESTAMP" if self.pg else "TEXT"
        bool_ = "BOOLEAN" if self.pg else "INTEGER"
        verdadero = "TRUE" if self.pg else "1"
        falso = "FALSE" if self.pg else "0"
        tablas = f"""
        CREATE TABLE IF NOT EXISTS negocio (
            clave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS barberos (
            id TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            bio TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '#3b6fd8',
            activo {bool_} NOT NULL DEFAULT {verdadero},
            orden INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS usuarios (
            id TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            correo TEXT NOT NULL UNIQUE,
            hash TEXT NOT NULL,
            rol TEXT NOT NULL CHECK (rol IN ('dueno', 'recepcion', 'barbero')),
            barbero_id TEXT REFERENCES barberos(id) ON DELETE SET NULL,
            activo {bool_} NOT NULL DEFAULT {verdadero},
            creado {ts} NOT NULL
        );
        CREATE TABLE IF NOT EXISTS servicios (
            id TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            descripcion TEXT NOT NULL DEFAULT '',
            duracion_min INTEGER NOT NULL CHECK (duracion_min BETWEEN 5 AND 480),
            precio_centavos INTEGER NOT NULL CHECK (precio_centavos >= 0),
            activo {bool_} NOT NULL DEFAULT {verdadero},
            orden INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS barbero_servicios (
            barbero_id TEXT NOT NULL REFERENCES barberos(id) ON DELETE CASCADE,
            servicio_id TEXT NOT NULL REFERENCES servicios(id) ON DELETE CASCADE,
            PRIMARY KEY (barbero_id, servicio_id)
        );
        CREATE TABLE IF NOT EXISTS horarios (
            id TEXT PRIMARY KEY,
            barbero_id TEXT NOT NULL REFERENCES barberos(id) ON DELETE CASCADE,
            dia_semana INTEGER NOT NULL CHECK (dia_semana BETWEEN 0 AND 6),
            inicio TEXT NOT NULL,
            fin TEXT NOT NULL,
            CHECK (inicio < fin)
        );
        CREATE TABLE IF NOT EXISTS bloqueos (
            id TEXT PRIMARY KEY,
            barbero_id TEXT REFERENCES barberos(id) ON DELETE CASCADE,
            inicio {ts} NOT NULL,
            fin {ts} NOT NULL,
            motivo TEXT NOT NULL DEFAULT '',
            CHECK (inicio < fin)
        );
        CREATE TABLE IF NOT EXISTS clientes (
            id TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            telefono TEXT NOT NULL DEFAULT '',
            correo TEXT NOT NULL DEFAULT '',
            notas TEXT NOT NULL DEFAULT '',
            creado {ts} NOT NULL
        );
        CREATE TABLE IF NOT EXISTS citas (
            id TEXT PRIMARY KEY,
            cliente_id TEXT NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
            barbero_id TEXT NOT NULL REFERENCES barberos(id),
            servicio_id TEXT NOT NULL REFERENCES servicios(id),
            inicio {ts} NOT NULL,
            fin {ts} NOT NULL,
            estado TEXT NOT NULL CHECK (estado IN ('confirmada', 'completada', 'cancelada', 'no_asistio')),
            precio_centavos INTEGER NOT NULL,
            origen TEXT NOT NULL CHECK (origen IN ('en_linea', 'recepcion', 'telefono')),
            token TEXT NOT NULL UNIQUE,
            notas TEXT NOT NULL DEFAULT '',
            recordatorio_enviado {bool_} NOT NULL DEFAULT {falso},
            creada {ts} NOT NULL,
            actualizada {ts} NOT NULL,
            CHECK (inicio < fin)
        );
        CREATE INDEX IF NOT EXISTS citas_barbero_inicio ON citas (barbero_id, inicio);
        CREATE INDEX IF NOT EXISTS citas_inicio ON citas (inicio);
        CREATE INDEX IF NOT EXISTS clientes_telefono ON clientes (telefono);
        CREATE INDEX IF NOT EXISTS clientes_correo ON clientes (correo);
        CREATE TABLE IF NOT EXISTS correos (
            id TEXT PRIMARY KEY,
            para TEXT NOT NULL,
            asunto TEXT NOT NULL,
            html TEXT NOT NULL,
            tipo TEXT NOT NULL,
            cita_id TEXT REFERENCES citas(id) ON DELETE SET NULL,
            estado TEXT NOT NULL CHECK (estado IN ('enviado', 'en_bandeja', 'error')),
            error TEXT NOT NULL DEFAULT '',
            creado {ts} NOT NULL
        );
        CREATE INDEX IF NOT EXISTS correos_creado ON correos (creado);
        """
        with self.tx() as c:
            for sentencia in [s.strip() for s in tablas.split(";") if s.strip()]:
                c.ejecuta(sentencia)
        if self.pg:
            self._restriccion_sin_empalmes()

    def _restriccion_sin_empalmes(self) -> None:
        try:
            with self.tx() as c:
                existe = c.valor("SELECT 1 FROM pg_constraint WHERE conname = 'sin_empalmes'")
                if not existe:
                    c.ejecuta("CREATE EXTENSION IF NOT EXISTS btree_gist")
                    c.ejecuta(
                        "ALTER TABLE citas ADD CONSTRAINT sin_empalmes EXCLUDE USING gist "
                        "(barbero_id WITH =, tsrange(inicio, fin) WITH &&) "
                        "WHERE (estado IN ('confirmada', 'completada'))")
        except Exception as e:  # noqa: BLE001
            log.warning("No se pudo crear la restricción de exclusión (se usa solo el bloqueo): %s", e)

    def vacia(self) -> None:
        """Borra todos los datos (para restablecer la demo y en las pruebas)."""
        with self.tx() as c:
            for t in ("correos", "citas", "clientes", "bloqueos", "horarios", "barbero_servicios", "servicios",
                      "usuarios", "barberos", "negocio"):
                c.ejecuta(f"DELETE FROM {t}")


_bd: BaseDatos | None = None


def bd() -> BaseDatos:
    global _bd
    if _bd is None:
        _bd = BaseDatos(config.DATABASE_URL)
    return _bd


def usa(url: str) -> BaseDatos:
    """Cambia la base (pruebas)."""
    global _bd
    _bd = BaseDatos(url)
    return _bd
