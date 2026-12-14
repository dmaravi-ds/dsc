"""Tools de gestión del asesor (celda 52): obtener_leads y obtener_avance_meta."""
from __future__ import annotations

import calendar
import logging
import re
from datetime import date, timedelta
from typing import Annotated

from agent_framework import tool
from pydantic import Field

from .cliente import resumen_oferta, textos_obligatorios
from .comunes import a_json, enmascarar_dni, leer_fuente, respuesta
from .datos import RUTA_CLIENTES, RUTA_METAS, RUTA_OFERTAS

log = logging.getLogger(__name__)

PATRON_ASESOR = re.compile(r"^AS-\d{3}$")
PATRON_PERIODO = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")


# ----------------------------------------------------------------------------- lógica (sin LLM)
def _validar_asesor(cod_asesor):
    """Devuelve (codigo_normalizado, None) o (None, respuesta de error)."""
    cod = str(cod_asesor or "").strip().upper()
    if not PATRON_ASESOR.fullmatch(cod):
        return None, respuesta("ASESOR_INVALIDO", mensaje="El código de asesor debe tener el formato AS-999 (por ejemplo, AS-101).")
    metas, error = leer_fuente(RUTA_METAS)
    if error:
        return None, error
    if cod not in {m["cod_asesor"] for m in metas}:
        return None, respuesta("ASESOR_NO_ENCONTRADO", mensaje="El código no corresponde a un asesor de la base ficticia.")
    return cod, None


def consultar_leads(cod_asesor, cantidad=2) -> dict:
    cod, error = _validar_asesor(cod_asesor)
    if error:
        return error
    if isinstance(cantidad, bool) or not isinstance(cantidad, int) or not 1 <= cantidad <= 2:
        return respuesta("CANTIDAD_INVALIDA", mensaje="La cantidad de leads debe ser 1 o 2.")
    ofertas, error = leer_fuente(RUTA_OFERTAS)
    if error:
        return error
    clientes, error = leer_fuente(RUTA_CLIENTES)
    if error:
        return error
    por_id = {c["id_cliente"]: c for c in clientes}

    hoy = date.today()
    candidatas = [f for f in ofertas if f["cod_asesor"] == cod and f["estado_gestion"] == "pendiente"
                  and date.fromisoformat(f["fecha_ini_vigencia"]) <= hoy <= date.fromisoformat(f["fecha_fin_vigencia"])]
    if not candidatas:
        return respuesta("SIN_LEADS", cod_asesor=cod, mensaje="No tienes ofertas vigentes y pendientes asignadas. No inventes leads.")

    # Un lead por cliente (su oferta de mayor prioridad), ordenados por probabilidad de cierre
    mejor_por_cliente = {}
    for f in candidatas:
        actual = mejor_por_cliente.get(f["id_cliente"])
        if actual is None or f["prioridad"] < actual["prioridad"]:
            mejor_por_cliente[f["id_cliente"]] = f
    ordenadas = sorted(mejor_por_cliente.values(), key=lambda f: f["prob_cierre"], reverse=True)

    leads = []
    for orden, f in enumerate(ordenadas[:cantidad], start=1):
        cli = por_id.get(f["id_cliente"], {})
        r = resumen_oferta(f)
        leads.append({
            "orden": orden,
            "cliente": {"nombre_trato": cli.get("nombre_trato", "(sin nombre)"), "dni": enmascarar_dni(cli.get("dni", ""))},
            "oferta": {k: r[k] for k in ("producto", "plan", "tipo_oferta", "monto_o_linea", "campana")},
            "condiciones": {**{k: r[k] for k in ("tea_referencial", "plazo_meses", "cuota_mensual_referencial",
                                                 "vigente_hasta", "canal_asignado")},
                            "textos_obligatorios": textos_obligatorios(f)},
            "prob_cierre_solo_asesor": f"{f['prob_cierre']:.0%}",
        })
    return respuesta("OK", cod_asesor=cod, total_leads_disponibles=len(ordenadas), leads=leads,
                     indicaciones=["Antes de contactar, confirma la identidad del cliente.",
                                   "Para el detalle o el speech de un lead usa obtener_oferta_nba o speech_personalizado con su DNI."])


def _dias_habiles(desde: date, hasta: date) -> int:
    return sum(1 for n in range((hasta - desde).days + 1) if (desde + timedelta(days=n)).weekday() < 5)


def consultar_avance_meta(cod_asesor, periodo=None) -> dict:
    cod, error = _validar_asesor(cod_asesor)
    if error:
        return error
    hoy = date.today()
    periodo = str(periodo).strip() if periodo else hoy.strftime("%Y%m")
    if not PATRON_PERIODO.fullmatch(periodo):
        return respuesta("PERIODO_INVALIDO", mensaje="El periodo debe tener el formato AAAAMM (por ejemplo, 202611).")
    metas, error = leer_fuente(RUTA_METAS)
    if error:
        return error
    meta = next((m for m in metas if m["cod_asesor"] == cod and m["codmes"] == periodo), None)
    if meta is None:
        return respuesta("SIN_META", cod_asesor=cod, periodo=periodo,
                         mensaje="No hay una meta registrada para ese asesor y periodo. No la estimes.")

    anio, mes = int(periodo[:4]), int(periodo[4:])
    inicio, fin = date(anio, mes, 1), date(anio, mes, calendar.monthrange(anio, mes)[1])
    total_habiles = _dias_habiles(inicio, fin)
    if periodo == hoy.strftime("%Y%m"):
        restantes = _dias_habiles(hoy, fin)              # incluye hoy
        avance_esperado = (total_habiles - restantes) / total_habiles
    else:
        restantes, avance_esperado = 0, 1.0               # mes cerrado

    avance_monto = meta["monto_colocado"] / meta["meta_monto_colocado"]
    avance_ventas = meta["ventas_cerradas"] / meta["meta_ventas"]
    faltante_monto = max(0, meta["meta_monto_colocado"] - meta["monto_colocado"])
    faltante_ventas = max(0, meta["meta_ventas"] - meta["ventas_cerradas"])
    semaforo = "CUMPLIDA" if avance_monto >= 1 else ("EN_CAMINO" if avance_monto >= avance_esperado else "EN_RIESGO")

    return respuesta(
        "OK", cod_asesor=cod, periodo=periodo, canal=meta["canal"],
        meta={"monto_colocado": f"S/ {meta['meta_monto_colocado']:,.0f}", "ventas": meta["meta_ventas"]},
        avance={"monto_colocado": f"S/ {meta['monto_colocado']:,.0f}", "ventas_cerradas": meta["ventas_cerradas"],
                "porcentaje_monto": f"{avance_monto:.0%}", "porcentaje_ventas": f"{avance_ventas:.0%}",
                "avance_esperado_a_la_fecha": f"{avance_esperado:.0%}"},
        faltante={"monto": f"S/ {faltante_monto:,.0f}", "ventas": faltante_ventas},
        dias_habiles_restantes=restantes,
        monto_diario_necesario=f"S/ {faltante_monto / restantes:,.0f}" if restantes and faltante_monto else None,
        semaforo=semaforo,
    )


# ----------------------------------------------------------------------------- Tools para el agente
@tool(name="obtener_leads", approval_mode="never_require",
      description=("Devuelve 1 o 2 leads FICTICIOS priorizados de un asesor, cada uno con su oferta y sus condiciones. "
                   "Úsala cuando el asesor pregunte a quién contactar o qué leads tiene; requiere su código (AS-999). "
                   "Si el estado no es OK, no inventes leads."))
def obtener_leads(
    cod_asesor: Annotated[str, Field(description="Código del asesor, por ejemplo AS-101.")],
    cantidad: Annotated[int, Field(description="Cuántos leads devolver: 1 o 2.")] = 2,
) -> str:
    log.info("[Tool ejecutada] obtener_leads")
    return a_json(consultar_leads(cod_asesor, cantidad))


@tool(name="obtener_avance_meta", approval_mode="never_require",
      description=("Devuelve el avance FICTICIO de la meta comercial de un asesor (monto colocado y ventas), lo que falta y el "
                   "ritmo diario necesario. Úsala cuando el asesor pregunte por su meta o su avance. Si el estado no es OK, no la estimes."))
def obtener_avance_meta(
    cod_asesor: Annotated[str, Field(description="Código del asesor, por ejemplo AS-101.")],
    periodo: Annotated[str | None, Field(description="Periodo AAAAMM; si no se indica, el mes actual.")] = None,
) -> str:
    log.info("[Tool ejecutada] obtener_avance_meta")
    return a_json(consultar_avance_meta(cod_asesor, periodo))
