"""Agente final del proyecto (celda 58): prompt + memoria + compactación + Tools.

La memoria vive en session.state (InMemoryHistoryProvider) y la compactación marca los
mensajes antiguos como excluidos y agrega un resumen. sesiones.py guarda ese state en
disco después de cada turno.
"""
from __future__ import annotations

from agent_framework import Agent, CompactionProvider, InMemoryHistoryProvider, SummarizationStrategy

from .prompt import PROMPT_RESUMEN_TOOLS, system_prompt_tools
from .telemetria import AGENT_NAME

TURNOS_ENTEROS = 6  # valor definido en la pregunta 2 del Laboratorio 2
FUENTE_HISTORIAL = "historial"


def crear_agente(chat_client, resumen_client, tools: list, instrucciones: str | None = None) -> Agent:
    historial = InMemoryHistoryProvider(FUENTE_HISTORIAL, load_messages=True, skip_excluded=True)
    estrategia = SummarizationStrategy(
        client=resumen_client,
        target_count=TURNOS_ENTEROS * 2,  # mensajes recientes que se conservan enteros
        threshold=4,                      # margen adicional antes de disparar la compactación
        prompt=PROMPT_RESUMEN_TOOLS,
    )
    compactacion = CompactionProvider(after_strategy=estrategia, history_source_id=historial.source_id)
    return Agent(
        client=chat_client,
        name=AGENT_NAME,
        instructions=instrucciones or system_prompt_tools(),
        tools=tools,
        default_options={"store": False},  # el historial lo gestiona el framework
        context_providers=[historial, compactacion],
    )


def mensajes_de(sesion, fuente: str = FUENTE_HISTORIAL) -> list:
    return sesion.state.get(fuente, {}).get("messages", [])


def estado_historial(sesion) -> dict:
    hist = mensajes_de(sesion)
    excluidos = sum(1 for m in hist if (m.additional_properties or {}).get("_excluded"))
    resumenes = sum(1 for m in hist if "_summary_of_message_ids" in (((m.additional_properties or {}).get("_group")) or {}))
    return {"almacenados": len(hist), "enviados_al_modelo": len(hist) - excluidos,
            "excluidos": excluidos, "resumenes": resumenes}
