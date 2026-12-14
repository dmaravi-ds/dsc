"""Vuelve a aplicar los chequeos de calidad sobre un resultados_*.json ya guardado (sin llamar al modelo).

Uso: uv run python -m evals.reevaluar evals/resultados/resultados_XXXX.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .escenarios import CONVERSACIONES, evaluar_turno
from .reporte import escribir_reporte
from .variantes import VARIANTES

ruta = Path(sys.argv[1])
datos = json.loads(ruta.read_text(encoding="utf-8"))
casos = {c["id"]: c for turnos in CONVERSACIONES.values() for c in turnos}
for f in datos["filas"]:
    f["fallas"] = evaluar_turno(casos[f["turno"]], f["respuesta"], f["tools"])
    f["ok"] = not f["fallas"]
ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
nombres = {v["nombre"] for v in datos["variantes"]}
reporte = escribir_reporte(datos["filas"], [v for v in VARIANTES if v.nombre in nombres], datos["reps"],
                           ruta.with_name(ruta.name.replace("resultados_", "reporte_").replace(".json", ".md")))
print("Reporte actualizado:", reporte)
