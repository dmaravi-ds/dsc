"""Compara variantes de optimización de tokens con las mismas conversaciones.

Uso (desde la raíz del repo):
    uv run python -m evals.correr                 # todas las variantes, 2 repeticiones
    uv run python -m evals.correr --reps 1 --variantes V0_base V4_combinada

Por cada turno guarda tokens (entrada, cacheados, escritura de caché, salida, razonamiento),
costo sin caché y con caché, latencia, tools y fallas de calidad. Resultado en evals/resultados/.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from agent_framework import AgentSession

from demo.backend.agente import crear_agente
from demo.backend.config import Config
from demo.backend.llm import crear_chat_client, crear_credencial, crear_embedding_client
from demo.backend.rag import BaseConocimiento
from demo.backend.tools import asesor, cliente, crear_tools, kb

from .escenarios import CONVERSACIONES, evaluar_turno
from .reporte import escribir_reporte
from .variantes import VARIANTES, json_compacto, json_indentado, podar_historial, prompt_conciso

CARPETA_RESULTADOS = Path(__file__).parent / "resultados"

# Precios Azure Global Standard gpt-5.6-luna (USD por 1M de tokens)
PRECIO = {"entrada": 0.20, "cache_lectura": 0.02, "cache_escritura": 0.25, "salida": 1.20}


def costos(uso: dict) -> dict:
    entrada = uso.get("input_token_count") or 0
    salida = uso.get("output_token_count") or 0
    leidos = uso.get("cache_read_input_token_count") or 0
    escritos = uso.get("cache_creation_input_token_count") or 0
    sin_cache = max(0, entrada - leidos - escritos)
    return {
        "tokens_entrada": entrada, "tokens_cache_lectura": leidos, "tokens_cache_escritura": escritos,
        "tokens_salida": salida, "tokens_razonamiento": uso.get("reasoning_output_token_count") or 0,
        # Lo que calcula hoy el backend: toda la entrada a precio completo
        "costo_sin_cache": (entrada * PRECIO["entrada"] + salida * PRECIO["salida"]) / 1e6,
        # Lo que realmente factura Azure con prompt caching
        "costo_real": (sin_cache * PRECIO["entrada"] + leidos * PRECIO["cache_lectura"]
                       + escritos * PRECIO["cache_escritura"] + salida * PRECIO["salida"]) / 1e6,
    }


def aplicar_serializador(compacto: bool) -> None:
    """Las tools llaman a a_json por el nombre global de su módulo: basta con reemplazarlo ahí."""
    funcion = json_compacto if compacto else json_indentado
    for modulo in (cliente, asesor, kb):
        modulo.a_json = funcion


async def correr_variante(variante, cfg, cred, base, reps: int) -> list[dict]:
    aplicar_serializador(variante.json_compacto)
    agente = crear_agente(crear_chat_client(cfg, cred), crear_chat_client(cfg, cred), crear_tools(base),
                          instrucciones=prompt_conciso() if variante.prompt_conciso else None)
    # Calentamiento: deja el prefijo (prompt + tools) en la caché de Azure, como pasaría en producción
    await agente.run("Hola", session=AgentSession())

    filas = []
    for rep in range(1, reps + 1):
        for nombre_conv, turnos in CONVERSACIONES.items():
            sesion = AgentSession()
            for caso in turnos:
                inicio = time.perf_counter()
                respuesta = await agente.run(caso["mensaje"], session=sesion)
                duracion = round((time.perf_counter() - inicio) * 1000)
                if variante.podar_tools_historial:
                    podar_historial(sesion)
                tools = [c.name for m in respuesta.messages for c in m.contents if c.type == "function_call"]
                texto = respuesta.text or ""
                fallas = evaluar_turno(caso, texto, tools)
                filas.append({"variante": variante.nombre, "rep": rep, "conversacion": nombre_conv, "turno": caso["id"],
                              "tools": tools, "duracion_ms": duracion, "fallas": fallas, "ok": not fallas,
                              "respuesta": texto, **costos(respuesta.usage_details or {})})
                estado = "OK " if not fallas else "ERR"
                print(f"  [{variante.nombre} r{rep}] {caso['id']:<22} {estado} in={filas[-1]['tokens_entrada']:>6} "
                      f"cache={filas[-1]['tokens_cache_lectura']:>6} out={filas[-1]['tokens_salida']:>4} "
                      f"US$ {filas[-1]['costo_real']:.5f} {'; '.join(fallas)}", flush=True)
    return filas


async def main(reps: int, nombres: list[str] | None) -> None:
    cfg = Config.desde_entorno()
    cred = crear_credencial()
    base = BaseConocimiento(cfg, crear_embedding_client(cfg, cred))
    elegidas = [v for v in VARIANTES if not nombres or v.nombre in nombres]

    filas = []
    for variante in elegidas:
        print(f"\n=== {variante.nombre}: {variante.descripcion}", flush=True)
        filas += await correr_variante(variante, cfg, cred, base, reps)
    aplicar_serializador(False)

    CARPETA_RESULTADOS.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    salida_json = CARPETA_RESULTADOS / f"resultados_{marca}.json"
    salida_json.write_text(json.dumps({"precios_usd_1m": PRECIO, "reps": reps,
                                       "variantes": [v.__dict__ for v in elegidas], "filas": filas},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    reporte = escribir_reporte(filas, elegidas, reps, CARPETA_RESULTADOS / f"reporte_{marca}.md")
    print(f"\nResultados: {salida_json}\nReporte:    {reporte}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=2)
    parser.add_argument("--variantes", nargs="*")
    args = parser.parse_args()
    asyncio.run(main(args.reps, args.variantes))
