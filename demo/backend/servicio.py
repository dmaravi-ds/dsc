"""Orquesta un turno del copiloto: es ejecutar_agente (celda 81) sin prints y con sesiones en disco."""
from __future__ import annotations

import time

from opentelemetry import trace

from .agente import estado_historial, mensajes_de
from .config import Config
from .costos import costo_usd, desglose_tokens
from .sesiones import AlmacenSesiones
from .telemetria import AGENT_NAME, TEAM_ID, ToolSpanMiddleware, ocultar_dni, registrar_tokens, trace_id_actual, tracer

CLAVE_METRICAS = "demo_metricas"  # acumulados de la sesión, guardados junto al historial


class Copiloto:
    def __init__(self, cfg: Config, agente, sesiones: AlmacenSesiones, telemetria: bool):
        self.cfg = cfg
        self.agente = agente
        self.sesiones = sesiones
        # Los spans de tools solo tienen sentido si se exportan
        self.middleware = [ToolSpanMiddleware()] if telemetria else None

    async def responder(self, mensaje: str, session_id: str | None = None, cod_asesor: str | None = None) -> dict:
        if session_id is None:
            session_id = self.sesiones.crear().session_id

        async with self.sesiones.lock(session_id):
            self.sesiones.verificar_acceso(session_id, cod_asesor)  # SesionAjena si es de otro asesor
            sesion = self.sesiones.cargar(session_id)
            inicio = time.perf_counter()
            with tracer.start_as_current_span("agent.execution") as span:
                trace_id = trace_id_actual(span)
                span.set_attribute("gen_ai.agent.name", AGENT_NAME)
                span.set_attribute("course.team", TEAM_ID)
                span.set_attribute("agent.name", AGENT_NAME)
                span.set_attribute("gen_ai.request.model", self.cfg.modelo_llm)
                span.set_attribute("agent.input.query", ocultar_dni(mensaje))
                try:
                    respuesta = await self.agente.run(mensaje, session=sesion, middleware=self.middleware)
                    texto = respuesta.text or ""
                    span.set_attribute("agent.output.response", ocultar_dni(texto)[:1200])
                    span.set_attribute("agent.output.length", len(texto))
                    span.set_attribute("agent.execution.status", "success")
                    registrar_tokens(span, respuesta)
                except Exception as exc:
                    span.record_exception(exc)
                    span.set_status(trace.Status(trace.StatusCode.ERROR, str(exc)))
                    span.set_attribute("agent.execution.status", "error")
                    raise
                finally:
                    duracion = round((time.perf_counter() - inicio) * 1000, 2)
                    span.set_attribute("agent.execution.duration_ms", duracion)

            tools = [c.name for m in respuesta.messages for c in m.contents if c.type == "function_call"]
            tokens = desglose_tokens(respuesta.usage_details or {})
            costo = costo_usd(tokens, self.cfg)  # descuenta el prompt caching de Azure

            metricas = sesion.state.setdefault(CLAVE_METRICAS, {"turnos": 0, "tokens_entrada": 0,
                                                                "tokens_salida": 0, "costo_usd": 0.0})
            metricas["turnos"] += 1
            metricas["tokens_entrada"] += tokens["entrada"]
            metricas["tokens_salida"] += tokens["salida"]
            metricas["costo_usd"] = round(metricas["costo_usd"] + costo, 6)

            self.sesiones.guardar(sesion)  # memoria persistida después de cada turno

        return {
            "session_id": session_id,
            "respuesta": texto,
            "tools": tools,
            "tokens": tokens,
            "costo_usd": costo,
            "costo_sesion_usd": metricas["costo_usd"],
            "turnos_sesion": metricas["turnos"],
            "duracion_ms": duracion,
            "trace_id": trace_id,
            "memoria": estado_historial(sesion),
        }

    def detalle(self, session_id: str, cod_asesor: str | None = None) -> dict:
        self.sesiones.verificar_acceso(session_id, cod_asesor)
        sesion = self.sesiones.cargar(session_id)
        mensajes = []
        for m in mensajes_de(sesion):
            texto = (m.text or "").strip()
            if m.role in ("user", "assistant") and texto:  # se omiten llamadas y resultados de Tools
                mensajes.append({"rol": m.role, "texto": texto,
                                 "excluido": bool((m.additional_properties or {}).get("_excluded"))})
        return {"session_id": session_id, "mensajes": mensajes,
                "metricas": sesion.state.get(CLAVE_METRICAS, {}), "memoria": estado_historial(sesion)}
