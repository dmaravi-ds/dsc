"""Utilidades comunes de las Tools (celda 50): contrato de respuesta, lectura de fuentes y DNI."""
from __future__ import annotations

import json
from datetime import date

from .datos import ARCHIVOS_GENERADOS, generar_datos_tools

AVISO_SIMULADO = "Datos simulados: BancAnalytics y sus clientes son ficticios."
DESC_DNI = "DNI del cliente: exactamente 8 dígitos."


def respuesta(estado, **datos) -> dict:
    """Contrato común de todas las Tools: estado + datos + aviso."""
    return {"estado": estado, **datos, "aviso": AVISO_SIMULADO}


def a_json(resultado: dict) -> str:
    return json.dumps(resultado, ensure_ascii=False, indent=2)


def leer_fuente(ruta):
    """Devuelve (datos, None) o (None, respuesta de error). Regenera los archivos generados si son de otro día."""
    try:
        if ruta in ARCHIVOS_GENERADOS and (not ruta.exists() or date.fromtimestamp(ruta.stat().st_mtime) != date.today()):
            generar_datos_tools()
        return json.loads(ruta.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as e:
        return None, respuesta("FUENTE_NO_DISPONIBLE", mensaje=f"No se pudo leer {ruta.name} ({type(e).__name__}).")


def enmascarar_dni(dni: str) -> str:
    return "XXXX" + dni[-4:] if len(dni) >= 4 else "XXXX"


def comprobar_formato_dni(dni) -> dict:
    """Regla única del proyecto: exactamente 8 caracteres y todos dígitos. No valida identidad."""
    dni = str(dni or "").strip()  # solo se quitan los espacios de los extremos
    if not dni:
        return respuesta("DNI_VACIO", mensaje="Falta el DNI. Pídelo al asesor.")
    if len(dni) != 8 or not dni.isdigit():
        return respuesta("DNI_FORMATO_INVALIDO",
                         mensaje="El DNI debe tener exactamente 8 dígitos, sin letras ni símbolos.")
    return respuesta("OK", dni=enmascarar_dni(dni), mensaje="Formato correcto: 8 dígitos. No se verificó la identidad.")
