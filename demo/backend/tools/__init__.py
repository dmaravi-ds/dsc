"""Las 8 Tools del agente, en el mismo orden que TOOLS_AGENTE (celda 58)."""
from ..rag import BaseConocimiento
from .asesor import obtener_avance_meta, obtener_leads
from .cliente import consulta_reclamo, obtener_eventos, obtener_oferta_nba, speech_personalizado, validar_formato_dni
from .kb import crear_tool_kb


def crear_tools(base: BaseConocimiento) -> list:
    return [crear_tool_kb(base), validar_formato_dni, obtener_leads, obtener_avance_meta,
            obtener_oferta_nba, speech_personalizado, consulta_reclamo, obtener_eventos]
