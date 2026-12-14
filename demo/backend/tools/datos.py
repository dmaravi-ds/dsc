"""Datos sintéticos de las Tools, 100 % ficticios (celda 48).

Clientes, ofertas, insumos y metas se regeneran con fechas relativas a hoy para que la
demo no caduque. Reclamos y eventos son archivos fijos.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

from ..config import RAIZ_REPO

DATA_DIR = Path(os.getenv("TOOLS_DATA_DIR", RAIZ_REPO / "tools_data"))
RUTA_CLIENTES = DATA_DIR / "maestro_clientes_demo.json"   # DNI -> id interno
RUTA_OFERTAS = DATA_DIR / "nba_output_demo.json"          # salida del optimizador NBA
RUTA_INSUMOS = DATA_DIR / "insumos_speech_demo.json"      # personalización del speech
RUTA_METAS = DATA_DIR / "metas_asesores_demo.json"        # metas comerciales de los asesores
RUTA_RECLAMOS = DATA_DIR / "reclamos_demo.json"           # archivo fijo
RUTA_EVENTOS = DATA_DIR / "eventos_demo.json"             # archivo fijo
ARCHIVOS_GENERADOS = (RUTA_CLIENTES, RUTA_OFERTAS, RUTA_INSUMOS, RUTA_METAS)


def cuota_referencial(monto, tea, meses):
    """Cuota francesa referencial (la calcula el 'sistema', nunca el LLM)."""
    tem = (1 + tea) ** (1 / 12) - 1
    return round(monto * tem / (1 - (1 + tem) ** -meses), 2)


def generar_datos_tools():
    """Genera clientes, ofertas, insumos y metas con fechas relativas a hoy (las pruebas no caducan)."""
    hoy = date.today()
    dia = lambda n: (hoy + timedelta(days=n)).isoformat()
    codmes = hoy.strftime("%Y%m")
    codmes_anterior = (hoy.replace(day=1) - timedelta(days=1)).strftime("%Y%m")

    clientes = [{"dni": f"0000000{i}", "id_cliente": f"CLI-000{i}", "nombre_trato": n} for i, n in enumerate(
        ["Rosa P.", "Luis M.", "Carmen T.", "Jorge R.", "Ana V.", "Pedro S.", "Lucía G."], start=1)]

    def oferta(cli, cod, prod, plan, tipo, monto, tea, plazo, prioridad, prob, canal, asesor, ini, fin, estado="pendiente"):
        return {"id_cliente": cli, "codmes_campana": codmes, "id_campana": f"CMP-{codmes}-{cod}",
                "cod_producto": cod, "producto": prod, "plan": plan, "tipo_oferta": tipo,
                "mto_oferta": monto, "plazo_meses": plazo, "tea_ref": tea,
                "mto_mensual_ref": cuota_referencial(monto, tea, plazo) if plazo else None,
                "prioridad": prioridad, "prob_cierre": prob, "canal": canal, "cod_asesor": asesor,
                "fecha_ini_vigencia": dia(ini), "fecha_fin_vigencia": dia(fin),
                "estado_gestion": estado, "version_modelo": "nba-sim-1.0"}

    ofertas = [
        oferta("CLI-0001", "CE", "Crédito Efectivo", "Libre disponibilidad", "pre-aprobada", 20000, 0.249, 24, 1, 0.81, "call_center", "AS-101", -5, 25),
        oferta("CLI-0001", "TC", "Tarjeta de Crédito", "Oro", "aprobada", 6000, 0.699, None, 2, 0.64, "agencia", "AS-101", -5, 10),
        oferta("CLI-0002", "TC", "Tarjeta de Crédito", "Platinum", "aprobada", 18000, 0.549, None, 1, 0.77, "agencia", "AS-102", -3, 12),
        oferta("CLI-0003", "CE", "Crédito Efectivo", "Libre disponibilidad", "aprobada", 8000, 0.219, 36, 1, 0.69, "call_center", "AS-101", -2, 13),
        oferta("CLI-0004", "CE", "Crédito Efectivo", "Libre disponibilidad", "pre-aprobada", 5000, 0.399, 24, 1, 0.58, "call_center", "AS-102", -40, -10),  # vencida
        oferta("CLI-0005", "TC", "Tarjeta de Crédito", "Oro", "aprobada", 4000, 0.699, None, 1, 0.60, "agencia", "AS-102", -4, 11, "contactado"),     # ya gestionada
        oferta("CLI-0007", "TC", "Tarjeta de Crédito", "Oro", "aprobada", 5000, 0.699, None, 1, 0.62, "agencia", "AS-101", -1, 14),                    # sin insumos
    ]  # CLI-0006: cliente sin oferta

    ficha_ce, ficha_tc = "03_BancAnalytics_Credito_Efectivo.pdf", "02_BancAnalytics_Tarjeta_de_Credito.pdf"
    insumos = [
        {"id_cliente": "CLI-0001", "id_campana": f"CMP-{codmes}-CE", "tono": "formal",
         "beneficios_clave": ["Cuotas fijas mensuales", "Sin comisión de desembolso ni de evaluación", "Pagos anticipados sin penalidad"],
         "insight_cliente": "Busca ordenar sus pagos en una sola cuota mensual",
         "objecion_probable": "No quiere endeudarse más", "respuesta_sugerida": "Puede elegir un monto menor y adelantar pagos sin penalidad",
         "cta": "Agendar la validación de identidad e ingresos", "fuente_beneficios": ficha_ce},
        {"id_cliente": "CLI-0002", "id_campana": f"CMP-{codmes}-TC", "tono": "formal",
         "beneficios_clave": ["4 accesos al año a salas VIP", "Seguro de viaje incluido", "2% de cashback en supermercados y grifos"],
         "insight_cliente": "Viaja 1 o 2 veces al año y consume en grifos",
         "objecion_probable": "La membresía anual", "respuesta_sugerida": "La membresía se exonera con S/ 3,000 de consumo al año",
         "cta": "Aceptar el upgrade y activar la tarjeta virtual en la App", "fuente_beneficios": ficha_tc},
        {"id_cliente": "CLI-0003", "id_campana": f"CMP-{codmes}-CE", "tono": "cercano",
         "beneficios_clave": ["Desembolso inmediato en la App", "Cuotas fijas mensuales", "Sin documentación adicional por ser oferta aprobada"],
         "insight_cliente": "Recibe su sueldo en BancAnalytics",
         "objecion_probable": "Prefiere pensarlo", "respuesta_sugerida": "La oferta está vigente unos días; puede elegir un monto menor",
         "cta": "Confirmar monto y plazo para el desembolso", "fuente_beneficios": ficha_ce},
    ]

    def meta(asesor, canal, periodo, meta_monto, colocado, meta_ventas, ventas):
        return {"cod_asesor": asesor, "canal": canal, "codmes": periodo,
                "meta_monto_colocado": meta_monto, "monto_colocado": colocado,
                "meta_ventas": meta_ventas, "ventas_cerradas": ventas}

    metas = [
        meta("AS-101", "call_center", codmes, 120000, 78500, 12, 7),             # en curso
        meta("AS-102", "agencia", codmes, 100000, 96000, 10, 9),                 # cerca de la meta
        meta("AS-103", "agencia", codmes, 80000, 12000, 8, 1),                   # sin leads asignados
        meta("AS-101", "call_center", codmes_anterior, 120000, 126000, 12, 13),  # mes cerrado y cumplido
    ]

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for ruta, tabla in [(RUTA_CLIENTES, clientes), (RUTA_OFERTAS, ofertas), (RUTA_INSUMOS, insumos), (RUTA_METAS, metas)]:
        ruta.write_text(json.dumps(tabla, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"fecha": hoy.isoformat(), "clientes": len(clientes), "ofertas": len(ofertas),
            "insumos": len(insumos), "metas": len(metas)}
