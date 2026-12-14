"""Variantes de optimización de tokens que se comparan contra la línea base.

Cada variante decide: (1) el system prompt, (2) cómo se serializa la salida de las tools y
(3) si se podan del historial las llamadas/resultados de tools de turnos anteriores.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from demo.backend import prompt

# Mismo formato de 5 secciones (para no romper al asesor ni a los chequeos), pero con tope de extensión
FORMATO_CONCISO_EXTRA = (
    "\nEXTENSIÓN: sé breve. Cada sección en 1 o 2 líneas (el speech puede ocupar lo que pidan sus reglas). "
    "Sin introducciones, sin repetir datos entre secciones y sin listas largas. "
    "Si una sección no aplica, escribe 'No aplica'."
)


def prompt_conciso() -> str:
    return prompt.PLANTILLA_PROMPT.format(
        rol=prompt.ROL,
        objetivo=prompt.OBJETIVO,
        contexto=prompt.CONTEXTO_TOOLS,
        restricciones=prompt.RESTRICCIONES_LAB2 + prompt.REGLA_RAG_TOOL + prompt.REGLA_TOOLS,
        formato_salida=prompt.formato_salida("[bca-tc_chunk_02 | 02_BancAnalytics_Tarjeta_de_Credito.pdf]") + FORMATO_CONCISO_EXTRA,
    )


def json_indentado(resultado: dict) -> str:   # lo que hace hoy comunes.a_json
    return json.dumps(resultado, ensure_ascii=False, indent=2)


def json_compacto(resultado: dict) -> str:
    return json.dumps(resultado, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Variante:
    nombre: str
    descripcion: str
    json_compacto: bool = False
    prompt_conciso: bool = False
    podar_tools_historial: bool = False


VARIANTES = [
    Variante("V0_base", "Backend actual sin cambios"),
    Variante("V1_json_compacto", "Resultados de tools en JSON sin indentación", json_compacto=True),
    Variante("V2_respuesta_concisa", "Mismo formato de 5 secciones con tope de extensión", prompt_conciso=True),
    Variante("V3_historial_sin_tools", "Se quitan del historial las llamadas y resultados de tools ya respondidos",
             podar_tools_historial=True),
    Variante("V4_combinada", "V1 + V2 + V3", json_compacto=True, prompt_conciso=True, podar_tools_historial=True),
    # Candidata de la Fase 1: lo que más ahorra sin tocar la memoria (V3 queda fuera)
    Variante("V5_concisa_json", "V1 + V2: respuesta concisa y JSON compacto", json_compacto=True, prompt_conciso=True),
]


def podar_historial(sesion) -> None:
    """Deja en el historial solo los mensajes con texto (asesor y respuestas finales).

    Los datos clave sobreviven porque la respuesta final del copiloto ya los resume
    (tipo de oferta, monto, DNI enmascarado...). Lo que se pierde es el JSON crudo.
    """
    hist = sesion.state.get("historial", {})
    mensajes = hist.get("messages", [])
    hist["messages"] = [m for m in mensajes if m.role in ("user", "assistant")
                        and any(c.type == "text" and (c.text or "").strip() for c in m.contents)]
