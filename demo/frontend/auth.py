"""Login de la demo: usuario + contraseña contra usuarios_demo.json.

En el repo solo hay sal + hash PBKDF2-SHA256, nunca la contraseña. Es un login de DEMO:
en el piloto el login sale de Microsoft Entra ID y el cod_asesor viene en el token.

Crear o cambiar un usuario (imprime la entrada JSON para pegar en usuarios_demo.json):
    uv run python demo/frontend/auth.py <usuario> "<Nombre>" <AS-999> <canal>
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import secrets
import sys
from pathlib import Path

RUTA_USUARIOS = Path(__file__).with_name("usuarios_demo.json")
ITERACIONES = 310_000  # recomendación OWASP para PBKDF2-HMAC-SHA256


def _hash(contrasena: str, sal: str, iteraciones: int = ITERACIONES) -> str:
    return hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal), iteraciones).hex()


def cargar_usuarios() -> dict[str, dict]:
    return {u["usuario"]: u for u in json.loads(RUTA_USUARIOS.read_text(encoding="utf-8"))}


def autenticar(usuario: str, contrasena: str) -> dict | None:
    """Datos públicos del asesor si las credenciales son correctas; None si no."""
    u = cargar_usuarios().get((usuario or "").strip().lower())
    if u is None:
        _hash(contrasena or "", "00" * 16)  # mismo costo si el usuario no existe: no revela cuáles existen
        return None
    if not hmac.compare_digest(_hash(contrasena or "", u["sal"], u["iteraciones"]), u["hash"]):
        return None
    return {k: u[k] for k in ("usuario", "nombre", "cod_asesor", "canal")}


def nueva_entrada(usuario: str, nombre: str, cod_asesor: str, canal: str, contrasena: str) -> dict:
    sal = secrets.token_hex(16)
    return {"usuario": usuario.lower(), "nombre": nombre, "cod_asesor": cod_asesor.upper(), "canal": canal,
            "sal": sal, "iteraciones": ITERACIONES, "hash": _hash(contrasena, sal)}


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    clave = getpass.getpass("Contraseña: ")
    print(json.dumps(nueva_entrada(*sys.argv[1:], clave), ensure_ascii=False, indent=2))
