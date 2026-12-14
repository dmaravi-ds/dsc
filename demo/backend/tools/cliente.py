"""Tools de atención del cliente (celdas 50 y 51): validar_formato_dni, obtener_oferta_nba,
speech_personalizado, consulta_reclamo y obtener_eventos. Leen JSON locales ficticios."""
from __future__ import annotations

import logging
from datetime import date
from typing import Annotated, Literal

from agent_framework import tool
from pydantic import Field

from .comunes import DESC_DNI, a_json, comprobar_formato_dni, enmascarar_dni, leer_fuente, respuesta
from .datos import RUTA_CLIENTES, RUTA_EVENTOS, RUTA_INSUMOS, RUTA_OFERTAS, RUTA_RECLAMOS

log = logging.getLogger(__name__)

CANALES = ("agencia", "call_center")
REGLAS_SPEECH = [
    "Speech de 80 a 120 palabras para el canal indicado.",
    "Tono: 'formal' = trato de usted; 'cercano' = trato de tú.",
    "Menciona siempre el nombre del producto y el plan (por ejemplo, 'Crédito Efectivo de libre disponibilidad').",
    "Usa SOLO 'oferta' e 'insumos'; no cambies montos, tasas, plazos ni fechas.",
    "Pre-aprobada: di 'oferta pre-aprobada de hasta…, sujeta a validación'. Nunca digas 'aprobada'.",
    "Usa el insight como gancho implícito: nunca digas al cliente que conoces esa información.",
    "Incluye los textos obligatorios. No menciones ingresos, scores, probabilidades ni deudas con otras entidades.",
]


# ----------------------------------------------------------------------------- lógica (sin LLM)
def _validar_dni(dni):
    """Devuelve (dni_normalizado, None) o (None, respuesta de error)."""
    validacion = comprobar_formato_dni(dni)
    if validacion["estado"] != "OK":
        return None, validacion
    return str(dni).strip(), None


def resolver_cliente(dni):
    """DNI -> cliente del maestro. Devuelve (cliente, None) o (None, respuesta de error)."""
    dni, error = _validar_dni(dni)
    if error:
        return None, error
    clientes, error = leer_fuente(RUTA_CLIENTES)
    if error:
        return None, error
    encontrados = [c for c in clientes if c["dni"] == dni]
    if not encontrados:
        return None, respuesta("CLIENTE_NO_ENCONTRADO", mensaje="El DNI no corresponde a un cliente de la base ficticia.")
    if len(encontrados) > 1:
        return None, respuesta("CLIENTE_DUPLICADO", mensaje="Hay más de un registro para el DNI: escalar.")
    c = encontrados[0]
    return {"id_cliente": c["id_cliente"], "nombre_trato": c["nombre_trato"], "dni": enmascarar_dni(dni)}, None


def mejor_oferta(id_cliente):
    """Prioridad 1 entre las ofertas vigentes y pendientes. Devuelve (oferta, None) o (None, respuesta de error)."""
    ofertas, error = ofertas_vigentes(id_cliente, 1)
    if error:
        return None, error
    return ofertas[0], None


def ofertas_vigentes(id_cliente, n=None):
    """Ofertas vigentes y pendientes ordenadas por prioridad (las n primeras, o todas).
    Devuelve (lista, None) o (None, respuesta de error). Es la única regla de filtrado: la usan
    mejor_oferta (tools del agente) y resumen_cliente (pantalla del front)."""
    ofertas, error = leer_fuente(RUTA_OFERTAS)
    if error:
        return None, error
    hoy = date.today()
    propias = [f for f in ofertas if f["id_cliente"] == id_cliente]
    if not propias:
        return None, respuesta("SIN_OFERTA", mensaje="Sin ofertas en la campaña vigente. No ofrezcas nada.")
    vigentes = [f for f in propias
                if date.fromisoformat(f["fecha_ini_vigencia"]) <= hoy <= date.fromisoformat(f["fecha_fin_vigencia"])]
    if not vigentes:
        return None, respuesta("OFERTA_VENCIDA", mensaje="Las ofertas no están vigentes hoy. No las ofrezcas.")
    pendientes = [f for f in vigentes if f["estado_gestion"] == "pendiente"]
    if not pendientes:
        return None, respuesta("OFERTA_YA_GESTIONADA", mensaje="La oferta ya fue gestionada; no volver a contactar.")
    pendientes.sort(key=lambda f: f["prioridad"])
    return (pendientes if n is None else pendientes[:n]), None


def resumen_oferta(f) -> dict:
    return {"producto": f["producto"], "plan": f["plan"], "tipo_oferta": f["tipo_oferta"],
            "monto_o_linea": f"S/ {f['mto_oferta']:,.0f}", "tea_referencial": f"{f['tea_ref']:.1%}",
            "plazo_meses": f["plazo_meses"],
            "cuota_mensual_referencial": f"S/ {f['mto_mensual_ref']:,.2f}" if f["mto_mensual_ref"] else None,
            "canal_asignado": f["canal"], "vigente_hasta": f["fecha_fin_vigencia"], "campana": f["id_campana"]}


def textos_obligatorios(f) -> list[str]:
    textos = ["Las tasas son referenciales; la TCEA se informa en la cartilla."]
    if f["tipo_oferta"] == "pre-aprobada":
        textos.insert(0, "Oferta pre-aprobada: sujeta a validación de identidad e ingresos.")
    return textos


def consultar_oferta_nba(dni) -> dict:
    cliente, error = resolver_cliente(dni)
    if error:
        return error
    datos_cliente = {"nombre_trato": cliente["nombre_trato"], "dni": cliente["dni"]}
    f, error = mejor_oferta(cliente["id_cliente"])
    if error:
        return {**error, "cliente": datos_cliente}
    indicaciones = ["Confirma la identidad con el asesor antes de redactar mensajes al cliente."]
    if f["tipo_oferta"] == "pre-aprobada":
        indicaciones.append("Oferta PRE-APROBADA: sujeta a validación; no presentarla como aprobada.")
    return respuesta("OK", cliente=datos_cliente, oferta=resumen_oferta(f),
                     prob_cierre_solo_asesor=f"{f['prob_cierre']:.0%}", indicaciones=indicaciones)


def preparar_insumos_speech(dni, canal=None) -> dict:
    if canal and canal.strip().lower() not in CANALES:
        return respuesta("CANAL_INVALIDO", mensaje=f"Canal no válido. Usa: {', '.join(CANALES)}.")
    cliente, error = resolver_cliente(dni)
    if error:
        return error
    f, error = mejor_oferta(cliente["id_cliente"])
    if error:
        return {**error, "mensaje": "No se genera speech. " + error["mensaje"]}
    insumos, error = leer_fuente(RUTA_INSUMOS)
    if error:
        return error
    ins = next((i for i in insumos if i["id_cliente"] == f["id_cliente"] and i["id_campana"] == f["id_campana"]), None)
    if ins is None:
        return respuesta("SIN_INSUMOS", mensaje="Sin insumos aprobados para esta oferta. No improvises un speech.")
    return respuesta("OK", cliente={"nombre_trato": cliente["nombre_trato"], "dni": cliente["dni"]},
                     canal=(canal or f["canal"]).strip().lower(), oferta=resumen_oferta(f),
                     insumos={k: v for k, v in ins.items() if k not in ("id_cliente", "id_campana")},
                     textos_obligatorios=textos_obligatorios(f), reglas_redaccion=REGLAS_SPEECH)


def consultar_reclamos(dni) -> dict:
    dni, error = _validar_dni(dni)
    if error:
        return error
    reclamos, error = leer_fuente(RUTA_RECLAMOS)
    if error:
        return error
    cliente = {"dni": enmascarar_dni(dni)}
    propios = [r for r in reclamos if r["dni"] == dni]
    if not propios:
        return respuesta("SIN_RECLAMOS", cliente=cliente, mensaje="No se encontraron reclamos para este DNI.")
    campos = ("codigo_reclamo", "tipo", "descripcion", "fecha", "estado", "respuesta", "monto_pagado")
    return respuesta("OK", cliente=cliente, reclamos=[{k: r[k] for k in campos} for r in propios])


def consultar_eventos(dni, dias=30) -> dict:
    dni, error = _validar_dni(dni)
    if error:
        return error
    if isinstance(dias, bool) or not isinstance(dias, int) or not 1 <= dias <= 365:
        return respuesta("DIAS_INVALIDO", mensaje="El periodo debe ser un número entero de días entre 1 y 365.")
    eventos, error = leer_fuente(RUTA_EVENTOS)
    if error:
        return error
    cliente = {"dni": enmascarar_dni(dni)}
    seleccionados = sorted((e for e in eventos if e["dni"] == dni and e["dias_desde_evento"] <= dias),
                           key=lambda e: e["dias_desde_evento"])
    if not seleccionados:
        return respuesta("SIN_EVENTOS", cliente=cliente, mensaje=f"No hay eventos en los últimos {dias} días.")
    campos = ("codigo_evento", "tipo_evento", "descripcion", "fecha", "prioridad", "accion_sugerida", "requiere_revision_humana")
    return respuesta("OK", cliente=cliente, periodo_dias=dias, eventos=[{k: e[k] for k in campos} for e in seleccionados])


def resumen_cliente(dni) -> dict:
    """Todo lo que pinta la pantalla de atención en una sola lectura, SIN LLM (endpoint /clientes/{dni}/resumen).
    Reutiliza las mismas funciones que las tools, así que los datos y los estados son los mismos que ve el agente."""
    cliente, error = resolver_cliente(dni)
    if error:
        return error
    dni = str(dni).strip()

    ofertas, error_ofertas = ofertas_vigentes(cliente["id_cliente"], 2)
    insumos, _ = leer_fuente(RUTA_INSUMOS)
    beneficios = {(i["id_cliente"], i["id_campana"]): i.get("beneficios_clave", []) for i in (insumos or [])}
    tarjetas = [{**resumen_oferta(f), "prioridad": f["prioridad"],
                 "prob_cierre_solo_asesor": f"{f['prob_cierre']:.0%}",
                 "beneficios_clave": beneficios.get((f["id_cliente"], f["id_campana"]), []),
                 "textos_obligatorios": textos_obligatorios(f)} for f in (ofertas or [])]

    reclamos = consultar_reclamos(dni)
    eventos = consultar_eventos(dni, 30)

    alertas = []
    for r in reclamos.get("reclamos", []):
        if r["estado"].lower() != "resuelto":
            alertas.append(f"Reclamo {r['codigo_reclamo']} en revisión: {r['tipo']}.")
    for t in tarjetas:
        if t["tipo_oferta"] == "pre-aprobada":
            alertas.append(f"{t['producto']}: oferta pre-aprobada, sujeta a validación de identidad e ingresos.")
    for e in eventos.get("eventos", []):
        if e["prioridad"] == "Alta":
            alertas.append(f"Evento de prioridad alta: {e['descripcion']}")

    return respuesta(
        "OK", cliente={"nombre_trato": cliente["nombre_trato"], "dni": cliente["dni"]},
        estado_ofertas=error_ofertas["estado"] if error_ofertas else "OK",
        mensaje_ofertas=error_ofertas["mensaje"] if error_ofertas else None,
        ofertas=tarjetas,
        reclamos={"estado": reclamos["estado"], "items": reclamos.get("reclamos", [])},
        eventos={"estado": eventos["estado"], "items": eventos.get("eventos", [])},
        alertas=alertas)


# ----------------------------------------------------------------------------- Tools para el agente
@tool(name="validar_formato_dni", approval_mode="never_require",
      description=("Valida SOLO el formato de un DNI peruano: exactamente 8 dígitos, sin letras. Úsala cuando el asesor "
                   "brinde un DNI o cuando se lo pidas, antes de consultar otras Tools con ese DNI. "
                   "No valida la identidad ni consulta RENIEC."))
def validar_formato_dni(dni: Annotated[str, Field(description=DESC_DNI)]) -> str:
    log.info("[Tool ejecutada] validar_formato_dni")
    return a_json(comprobar_formato_dni(dni))


@tool(name="obtener_oferta_nba", approval_mode="never_require",
      description=("Devuelve la mejor oferta vigente (prioridad 1 del NBA) de un cliente FICTICIO a partir de su DNI. "
                   "Úsala cuando el asesor pregunte qué ofrecer a un cliente. Si el estado no es OK, no ofrezcas nada."))
def obtener_oferta_nba(dni: Annotated[str, Field(description=DESC_DNI)]) -> str:
    log.info("[Tool ejecutada] obtener_oferta_nba")
    return a_json(consultar_oferta_nba(dni))


@tool(name="speech_personalizado", approval_mode="never_require",
      description=("Entrega los insumos aprobados y las reglas para redactar el speech de la mejor oferta de un cliente "
                   "FICTICIO. Úsala cuando el asesor pida el speech o el mensaje comercial. Si el estado no es OK, no redactes ningún speech."))
def speech_personalizado(
    dni: Annotated[str, Field(description=DESC_DNI)],
    canal: Annotated[Literal["agencia", "call_center"] | None, Field(description="Canal del contacto; si no se indica, el asignado.")] = None,
) -> str:
    log.info("[Tool ejecutada] speech_personalizado")
    return a_json(preparar_insumos_speech(dni, canal))


@tool(name="consulta_reclamo", approval_mode="never_require",
      description=("Devuelve el historial y el estado de los reclamos FICTICIOS de un cliente a partir de su DNI. "
                   "Úsala cuando el asesor pregunte por reclamos. Si el estado no es OK, no inventes reclamos."))
def consulta_reclamo(dni: Annotated[str, Field(description=DESC_DNI)]) -> str:
    log.info("[Tool ejecutada] consulta_reclamo")
    return a_json(consultar_reclamos(dni))


@tool(name="obtener_eventos", approval_mode="never_require",
      description=("Devuelve los gatillos financieros FICTICIOS recientes de un cliente y la acción sugerida. Úsala cuando el "
                   "asesor pregunte por transacciones, eventos o gatillos. Las acciones requieren revisión humana."))
def obtener_eventos(
    dni: Annotated[str, Field(description=DESC_DNI)],
    dias: Annotated[int, Field(description="Periodo de búsqueda en días (1 a 365).")] = 30,
) -> str:
    log.info("[Tool ejecutada] obtener_eventos")
    return a_json(consultar_eventos(dni, dias))
