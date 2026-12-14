"""Arma un reporte Markdown comparando cada variante contra V0_base."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from statistics import mean


def _resumen(filas: list[dict], reps: int) -> dict:
    por_conv = len(filas) / reps  # turnos por repetición
    total = lambda campo: sum(f[campo] for f in filas) / reps  # promedio por repetición (10 turnos)
    return {
        "turnos": int(por_conv),
        "ok": sum(f["ok"] for f in filas), "n": len(filas),
        "entrada": total("tokens_entrada"), "cache": total("tokens_cache_lectura"),
        "salida": total("tokens_salida"), "razonamiento": total("tokens_razonamiento"),
        "costo_sin_cache": total("costo_sin_cache"), "costo_real": total("costo_real"),
        "latencia_ms": mean(f["duracion_ms"] for f in filas),
    }


def escribir_reporte(filas: list[dict], variantes, reps: int, ruta: Path) -> Path:
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["variante"]].append(f)
    res = {v.nombre: _resumen(grupos[v.nombre], reps) for v in variantes if grupos[v.nombre]}
    base = res.get("V0_base")

    def delta(valor, ref):
        return f"{(valor / ref - 1):+.0%}" if base and ref else "-"

    lineas = [
        "# Evals de optimización de tokens",
        "",
        f"{reps} repeticiones × {next(iter(res.values()))['turnos']} turnos (conversación Lab 6 + conversación de asesor/casos borde). "
        "Valores promedio **por repetición** (las 10 preguntas). Costo real = con prompt caching de Azure.",
        "",
        "| Variante | Calidad | Tokens entrada | % cacheado | Tokens salida | Costo sin caché | Costo real | Δ costo real vs base | Latencia media |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for v in variantes:
        r = res.get(v.nombre)
        if not r:
            continue
        lineas.append(
            f"| {v.nombre} | {r['ok']}/{r['n']} | {r['entrada']:,.0f} | {r['cache'] / r['entrada']:.0%} | "
            f"{r['salida']:,.0f} | US$ {r['costo_sin_cache']:.4f} | US$ {r['costo_real']:.4f} | "
            f"{delta(r['costo_real'], base['costo_real']) if base else '-'} | {r['latencia_ms'] / 1000:.1f} s |")

    lineas += ["", "## Fallas de calidad", ""]
    fallidas = [f for f in filas if not f["ok"]]
    if not fallidas:
        lineas.append("Ninguna.")
    for f in fallidas:
        lineas.append(f"- **{f['variante']}** r{f['rep']} · {f['turno']}: {'; '.join(f['fallas'])}")

    lineas += ["", "## Detalle por turno (promedio de repeticiones)", "",
               "| Variante | Turno | Entrada | Cacheados | Salida | Costo real |", "|---|---|---|---|---|---|"]
    por_turno = defaultdict(list)
    for f in filas:
        por_turno[(f["variante"], f["turno"])].append(f)
    for (variante, turno), fs in por_turno.items():
        lineas.append(f"| {variante} | {turno} | {mean(x['tokens_entrada'] for x in fs):,.0f} | "
                      f"{mean(x['tokens_cache_lectura'] for x in fs):,.0f} | {mean(x['tokens_salida'] for x in fs):,.0f} | "
                      f"US$ {mean(x['costo_real'] for x in fs):.5f} |")

    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta
