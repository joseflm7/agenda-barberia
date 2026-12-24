"""Crea el primer usuario dueño en una instalación nueva (sin datos de demostración).

Uso:  DATABASE_URL=postgresql://... python -m scripts.crear_dueno "Nombre" correo@negocio.mx
La contraseña se pide en la terminal (no queda en el historial).
"""
import getpass
import sys

from app import agenda as A
from app.db import bd
from app.seguridad import hash_clave


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    nombre, correo = sys.argv[1], sys.argv[2].strip().lower()
    clave = getpass.getpass("Contraseña (8 o más, con letras y números): ")
    if len(clave) < 8 or clave.isdigit() or clave.isalpha():
        sys.exit("Contraseña demasiado débil.")
    bd().crea_esquema()
    with bd().tx() as c:
        if c.uno("SELECT id FROM usuarios WHERE lower(correo) = ?", (correo,)):
            sys.exit("Ya existe un usuario con ese correo.")
        c.ejecuta("INSERT INTO usuarios (id, nombre, correo, hash, rol, barbero_id, activo, creado) VALUES (?, ?, ?, ?, 'dueno', NULL, ?, ?)",
                  (A.nuevo_id(), nombre, correo, hash_clave(clave), True, A.iso(A.ahora())))
    print(f"Listo: {correo} ya puede entrar al panel.")


if __name__ == "__main__":
    main()
