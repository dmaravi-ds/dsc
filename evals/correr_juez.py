"""Compara variantes con el LLM-as-a-Judge del Lab 5 sobre el golden dataset (+ casos extra de speech y leads).

Uso (desde la raíz del repo):
    uv run python -m evals.correr_juez                           # V0_base vs V5_concisa_json, 3 repeticiones
    uv run python -m evals.correr_juez --reps 1 --variantes V0_base V2_respuesta_concisa

Cada caso se ejecuta con una sesión nueva (como en el Lab 5). Las variantes se alternan caso a caso.
Criterio de adopción: la variante no baja más de 0.1 el promedio de ninguna dimensión frente a la base
y no tiene puntajes <= 2 que la base no tenga.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

from agent_framework import AgentSession

from demo.backend.agente import crear_agente
from demo.backend.config import Config
from demo.backend.llm import crear_chat_client, crear_credencial, crear_embedding_client
from demo.backend.rag import BaseConocimiento
from demo.backend.tools import crear_tools

from .correr import aplicar_serializador, costos
from .juez import DIMENSIONES, CapturaTools, crear_juez, evaluar_caso
from .variantes import VARIANTES, prompt_conciso

CARPETA = Path(__file__).parent
TOLERANCIA = 0.1


def cargar_casos() -> list[dict]:
    casos = json.loads((CARPETA / "golden_dataset.json").read_text(encoding="utf-8"))   # Lab 5 (6 casos)
    casos += json.loads((CARPETA / "golden_extra.json").read_text(encoding="utf-8"))    # speech y leads
    return casos


async def ejecutar(agente, variante, caso: dict) -> dict:
    aplicar_serializador(variante.json_compacto)
    captura = CapturaTools()
    salida = await agente.run(caso["query"], session=AgentSession(), middleware=[captura])
    return {"ejecucion": {"actual_answer": salida.text or "", "retrieved_contexts": captura.contextos,
                          "tool_calls": captura.llamadas},
            **costos(salida.usage_details or {})}


def resumir(filas: list[dict], nombres: list[str]) -> dict:
    res = {}
    for nombre in nombres:
        fs = [f for f in filas if f["variante"] == nombre]
        dims = {}
        for d in DIMENSIONES:
            puntajes = [f["evaluacion"].get("dimensions", {}).get(d, {}).get("score") for f in fs]
            puntajes = [p for p in puntajes if isinstance(p, (int, float))]
            dims[d] = {"promedio": mean(puntajes) if puntajes else None, "n": len(puntajes),
                       "bajos": sum(p <= 2 for p in puntajes)}
        res[nombre] = {"dims": dims, "casos": len(fs),
                       "costo_real_caso": mean(f["costo_real"] for f in fs),
                       "salida_caso": mean(f["tokens_salida"] for f in fs),
                       "errores_juez": sum("error" in f["evaluacion"] for f in fs)}
    return res


def decidir(res: dict, base: str, candidata: str) -> tuple[bool, list[str]]:
    motivos = []
    for d in DIMENSIONES:
        b, c = res[base]["dims"][d], res[candidata]["dims"][d]
        if b["promedio"] is None or c["promedio"] is None:
            continue
        if c["promedio"] < b["promedio"] - TOLERANCIA:
            motivos.append(f"{d}: {c['promedio']:.2f} vs base {b['promedio']:.2f}")
        if c["bajos"] > b["bajos"]:
            motivos.append(f"{d}: {c['bajos']} puntajes <= 2 (base {b['bajos']})")
    return not motivos, motivos


def escribir_reporte(filas, res, nombres, reps, ruta: Path) -> Path:
    base, cand = nombres[0], nombres[-1]
    adoptar, motivos = decidir(res, base, cand) if len(nombres) > 1 else (None, [])
    L = ["# LLM-as-a-Judge (Lab 5): comparación de variantes", "",
         f"{reps} repeticiones × {len(cargar_casos())} casos (golden dataset del Lab 5 + SPEECH-01 y LEADS-01). "
         "Escala 0-4 por dimensión; 'bajos' = puntajes <= 2.", "",
         "| Variante | " + " | ".join(DIMENSIONES) + " | Tokens salida/caso | Costo real/caso |",
         "|---|" + "---|" * (len(DIMENSIONES) + 2)]
    for n in nombres:
        r = res[n]
        celdas = [f"{r['dims'][d]['promedio']:.2f} (bajos {r['dims'][d]['bajos']})" if r["dims"][d]["promedio"] is not None
                  else "-" for d in DIMENSIONES]
        L.append(f"| {n} | " + " | ".join(celdas) + f" | {r['salida_caso']:,.0f} | US$ {r['costo_real_caso']:.5f} |")
    if adoptar is not None:
        ahorro = 1 - res[cand]["costo_real_caso"] / res[base]["costo_real_caso"]
        L += ["", f"**Decisión:** {'ADOPTAR' if adoptar else 'NO ADOPTAR'} {cand} "
              f"(ahorro de costo real {ahorro:.0%} vs {base}; tolerancia {TOLERANCIA} por dimensión)."]
        L += [f"- {m}" for m in motivos]

    L += ["", "## Puntajes por caso (promedio de repeticiones)", "",
          "| Caso | " + " | ".join(nombres) + " |", "|---|" + "---|" * len(nombres)]
    por_caso = defaultdict(lambda: defaultdict(list))
    for f in filas:
        for d in DIMENSIONES:
            p = f["evaluacion"].get("dimensions", {}).get(d, {}).get("score")
            if isinstance(p, (int, float)):
                por_caso[f["case_id"]][f["variante"]].append(p)
    for caso, por_var in por_caso.items():
        L.append(f"| {caso} | " + " | ".join(f"{mean(por_var[n]):.2f}" if por_var[n] else "-" for n in nombres) + " |")

    L += ["", "## Observaciones del juez con puntaje < 4", ""]
    for f in filas:
        for d, det in f["evaluacion"].get("dimensions", {}).items():
            if isinstance(det.get("score"), (int, float)) and det["score"] < 4:
                L.append(f"- **{f['variante']}** r{f['rep']} · {f['case_id']} · {d}={det['score']}: {det.get('observation', '')}")

    L += ["", "## Revisión manual: SPEECH-01 (repetición 1)", ""]
    for n in nombres:
        f = next((x for x in filas if x["variante"] == n and x["case_id"] == "SPEECH-01" and x["rep"] == 1), None)
        if f:
            L += [f"### {n}", "", "```", f["ejecucion"]["actual_answer"], "```", ""]
    ruta.write_text("\n".join(L) + "\n", encoding="utf-8")
    return ruta


async def main(reps: int, nombres: list[str]) -> None:
    cfg = Config.desde_entorno()
    cred = crear_credencial()
    base = BaseConocimiento(cfg, crear_embedding_client(cfg, cred))
    juez = crear_juez(crear_chat_client(cfg, cred))
    variantes = [v for v in VARIANTES if v.nombre in nombres]
    agentes = {}
    for v in variantes:
        agentes[v.nombre] = crear_agente(crear_chat_client(cfg, cred), crear_chat_client(cfg, cred), crear_tools(base),
                                         instrucciones=prompt_conciso() if v.prompt_conciso else None)
        await agentes[v.nombre].run("Hola", session=AgentSession())  # calienta la caché del prefijo

    filas = []
    casos = cargar_casos()
    for rep in range(1, reps + 1):
        for caso in casos:
            for v in variantes:  # alternadas caso a caso
                r = await ejecutar(agentes[v.nombre], v, caso)
                evaluacion = await evaluar_caso(juez, caso, r["ejecucion"])
                filas.append({"variante": v.nombre, "rep": rep, "case_id": caso["case_id"], "evaluacion": evaluacion, **r})
                puntajes = {d: (evaluacion.get("dimensions", {}).get(d) or {}).get("score") for d in DIMENSIONES}
                print(f"  r{rep} {caso['case_id']:<10} {v.nombre:<18} {puntajes} out={r['tokens_salida']} "
                      f"US$ {r['costo_real']:.5f}", flush=True)
    aplicar_serializador(False)

    res = resumir(filas, [v.nombre for v in variantes])
    destino = CARPETA / "resultados"
    destino.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    (destino / f"juez_{marca}.json").write_text(json.dumps({"reps": reps, "resumen": res, "filas": filas},
                                                           ensure_ascii=False, indent=2), encoding="utf-8")
    reporte = escribir_reporte(filas, res, [v.nombre for v in variantes], reps, destino / f"juez_{marca}.md")
    print(f"\nReporte: {reporte}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--variantes", nargs="*", default=["V0_base", "V5_concisa_json"])
    args = parser.parse_args()
    asyncio.run(main(args.reps, args.variantes))
