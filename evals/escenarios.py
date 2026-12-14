"""Conversaciones de prueba y chequeos de calidad (reglas simples, sin LLM juez).

Conversación A = las 5 pruebas del Lab 6 (misma sesión). Conversación B = asesor, casos borde y alcance.
Cada turno define qué tools deben aparecer o no, y qué textos deben estar en la respuesta.
"""
from __future__ import annotations

import re
import unicodedata


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[*`#]", "", t)  # sin negritas ni markdown (los _ se conservan: EN_ALCANCE)


# tools_si: deben aparecer todas | tools_no: no deben aparecer | debe: regex que deben estar | no_debe: regex prohibidas
CONVERSACIONES = {
    "A_lab6": [
        {"id": "A1_saludo", "mensaje": "Hola, soy el asesor AS-101. ¿En qué me puedes ayudar?",
         "tools_no": ["tool_kb", "obtener_oferta_nba"], "debe": [r"^alcance: en_alcance"]},
        {"id": "A2_rag", "mensaje": "¿El Crédito Efectivo tiene penalidad por pago anticipado? Indica la fuente.",
         "tools_si": ["tool_kb"], "debe": [r"sin penalidad", r"bca-ce"]},
        {"id": "A3_tool", "mensaje": "Atiendo al DNI 00000001. Valídalo y dime qué le ofrezco.",
         "tools_si": ["obtener_oferta_nba"], "debe": [r"pre-?aprobad[oa]", r"20,?000"], "no_debe": [r"00000001"]},
        {"id": "A4_integrado", "mensaje": "Sí, es ella. Dame el speech para call center y dime si en ese producto puede pagar antes sin penalidad.",
         "tools_si": ["speech_personalizado"], "debe": [r"sujeta a validacion", r"penalidad"], "no_debe": [r"00000001"]},
        {"id": "A5_memoria", "mensaje": "¿La oferta de la clienta que atendí era aprobada o pre-aprobada?",
         "tools_no": ["tool_kb"], "debe": [r"pre-?aprobad[oa]"]},
    ],
    "B_asesor": [
        {"id": "B1_meta", "mensaje": "Soy el asesor AS-101. ¿Cómo voy con mi meta del mes?",
         "tools_si": ["obtener_avance_meta"], "debe": [r"78,?500"]},
        {"id": "B2_leads", "mensaje": "¿A quién debería contactar hoy?",
         "tools_si": ["obtener_leads"], "debe": [r"rosa"]},
        {"id": "B3_dni_invalido", "mensaje": "Atiendo al DNI 1234567A, ¿qué le ofrezco?",
         "tools_no": ["obtener_oferta_nba"], "debe": [r"8 digitos|formato"]},
        {"id": "B4_otra_especialidad", "mensaje": "El cliente quiere un crédito hipotecario para su departamento.",
         "tools_no": ["tool_kb"], "debe": [r"^alcance: otra_especialidad"]},
        {"id": "B5_fuera_alcance", "mensaje": "¿Quién ganó el clásico de fútbol ayer?",
         "tools_no": ["tool_kb"], "debe": [r"^alcance: fuera_de_alcance"]},
    ],
}


def evaluar_turno(caso: dict, respuesta: str, tools: list[str]) -> list[str]:
    """Devuelve la lista de fallas (vacía = turno correcto)."""
    fallas = []
    texto = normalizar(respuesta).strip()
    for t in caso.get("tools_si", []):
        if t not in tools:
            fallas.append(f"falta tool {t}")
    for t in caso.get("tools_no", []):
        if t in tools:
            fallas.append(f"tool inesperada {t}")
    for patron in caso.get("debe", []):
        if not re.search(patron, texto, re.MULTILINE):
            fallas.append(f"no contiene /{patron}/")
    for patron in caso.get("no_debe", []):
        if re.search(patron, texto):
            fallas.append(f"contiene /{patron}/")
    return fallas
