"""tool_kb: el RAG del Laboratorio 3 convertido en Tool (celda 53).

Se arma con una fábrica porque necesita la BaseConocimiento ya abierta en el arranque.
"""
from __future__ import annotations

import logging
from typing import Annotated, Literal

from agent_framework import tool
from pydantic import Field

from ..rag import BaseConocimiento
from .comunes import a_json, respuesta

log = logging.getLogger(__name__)

CATEGORIAS_KB = ("Institucional", "Tarjeta de Crédito", "Crédito Efectivo")

# Cantidad FIJA de fragmentos por búsqueda. El modelo ya no la elige: en los evals de la Fase 1, cuando
# pidió top_k=3, el fragmento de Condiciones del Crédito Efectivo (bca-ce_chunk_03) quedó 4.º y el
# agente respondió sin el dato. Con 5 fijos la recuperación es la misma en cada llamada.
TOP_K = 5


async def buscar_en_kb(base: BaseConocimiento, pregunta, categoria=None) -> dict:
    """Reutiliza recuperar_fragmentos sobre la colección bancanalytics_estructura_v1."""
    pregunta = str(pregunta or "").strip()
    if not pregunta:
        return respuesta("PREGUNTA_VACIA", mensaje="Indica la pregunta que se debe buscar en los documentos.")
    if categoria is not None and categoria not in CATEGORIAS_KB:
        return respuesta("CATEGORIA_INVALIDA", mensaje=f"Categoría no válida. Usa: {', '.join(CATEGORIAS_KB)} o ninguna.")

    fragmentos = await base.recuperar_fragmentos(pregunta, categoria=categoria, top_k=TOP_K)
    if not fragmentos:
        return respuesta("SIN_INFORMACION", mensaje="No hay documentos cargados en la base de conocimiento.")
    return respuesta(
        "OK",
        categoria=categoria,
        fragmentos=[{
            "id": f["id"], "fuente": f["metadata"]["fuente"], "seccion": f["metadata"]["seccion"],
            "paginas": f["metadata"]["paginas"], "titulo": f["metadata"]["titulo"],
            "distancia": round(f["distancia"], 3), "contenido": f["text"],
        } for f in fragmentos],
        instruccion=("Responde solo con lo que esté escrito en estos fragmentos y cita id y fuente. "
                     "Un fragmento parecido puede no contener el dato: si no está, di que no dispones de información suficiente."),
    )


def crear_tool_kb(base: BaseConocimiento):
    @tool(name="tool_kb", approval_mode="never_require",
          description=("Busca en los documentos sintéticos de BancAnalytics (base vectorial ChromaDB) para responder preguntas sobre "
                       "productos (Tarjeta de Crédito, Crédito Efectivo), condiciones, requisitos, canales, horarios, reclamos o seguridad. "
                       "Úsala solo cuando la pregunta lo requiera; puedes filtrar por categoría y reintentar con otra. "
                       "No la uses para datos de clientes, leads ni metas."))
    async def tool_kb(
        pregunta: Annotated[str, Field(description="Pregunta a buscar, redactada de forma autocontenida.")],
        categoria: Annotated[Literal["Institucional", "Tarjeta de Crédito", "Crédito Efectivo"] | None,
                             Field(description="Filtro opcional por documento.")] = None,
    ) -> str:
        log.info("[Tool ejecutada] tool_kb")
        return a_json(await buscar_en_kb(base, pregunta, categoria))

    return tool_kb
