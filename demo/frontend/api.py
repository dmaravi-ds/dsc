"""Cliente HTTP del backend (demo/backend/main.py). El front no llama al LLM ni lee datos directo:
todo pasa por la API.

Contrato de sesiones (README de demo):
- Abrir un cliente: GET /clientes/{dni}/resumen (sin LLM) + POST /sesiones {cod_asesor, dni}.
  El backend genera el session_id con uuid4() y devuelve la misma sesión si el par ya existe.
- Cada pregunta: POST /chat {mensaje, session_id, cod_asesor}. Siempre los tres.
- Logout: DELETE /asesores/{cod_asesor}/sesiones. El siguiente login genera sesiones nuevas.
"""
from __future__ import annotations

import os

import httpx

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
TIMEOUT_LECTURA = httpx.Timeout(10.0)
TIMEOUT_CHAT = httpx.Timeout(120.0, connect=10.0)  # el agente puede tardar varios segundos


class ApiError(Exception):
    """Error de la API con un mensaje listo para mostrar al asesor."""

    def __init__(self, status: int | None, mensaje: str, estado: str | None = None):
        super().__init__(mensaje)
        self.status = status
        self.mensaje = mensaje
        self.estado = estado


def _detalle(r: httpx.Response) -> tuple[str, str | None]:
    """Extrae el mensaje de error de FastAPI ({"detail": str | {estado, mensaje} | [errores]})."""
    try:
        detalle = r.json().get("detail")
    except ValueError:
        return r.text or f"Error {r.status_code}", None
    if isinstance(detalle, dict):
        return detalle.get("mensaje") or str(detalle), detalle.get("estado")
    if isinstance(detalle, list):
        return "Datos inválidos: " + "; ".join(e.get("msg", "") for e in detalle), None
    return str(detalle), None


def _llamar(metodo: str, ruta: str, timeout=TIMEOUT_LECTURA, **kwargs) -> httpx.Response:
    try:
        r = httpx.request(metodo, f"{BACKEND_URL}{ruta}", timeout=timeout, **kwargs)
    except httpx.TimeoutException:
        raise ApiError(None, "El backend tardó demasiado en responder. Intenta otra vez.") from None
    except httpx.HTTPError:
        raise ApiError(None, f"No se pudo conectar con el backend en {BACKEND_URL}. ¿Está levantado?") from None
    if r.status_code >= 400:
        mensaje, estado = _detalle(r)
        raise ApiError(r.status_code, mensaje, estado)
    return r


def salud() -> dict:
    return _llamar("GET", "/health").json()


def resumen_cliente(dni: str) -> dict:
    """Pantalla de atención sin LLM. 404 = DNI no existe, 422 = formato inválido."""
    return _llamar("GET", f"/clientes/{dni}/resumen").json()


def abrir_sesion(cod_asesor: str, dni: str) -> str:
    """session_id (uuid4 generado por el backend) de este asesor con este cliente."""
    return _llamar("POST", "/sesiones", json={"cod_asesor": cod_asesor, "dni": dni}).json()["session_id"]


def chat(mensaje: str, session_id: str, cod_asesor: str) -> dict:
    """Un turno del copiloto. Siempre envía la pregunta, la sesión y el asesor dueño (403 si no coincide)."""
    cuerpo = {"mensaje": mensaje, "session_id": session_id, "cod_asesor": cod_asesor}
    return _llamar("POST", "/chat", timeout=TIMEOUT_CHAT, json=cuerpo).json()


def cerrar_sesiones(cod_asesor: str) -> int:
    """Logout: borra todas las sesiones del asesor en el backend."""
    return _llamar("DELETE", f"/asesores/{cod_asesor}/sesiones").json().get("borradas", 0)
