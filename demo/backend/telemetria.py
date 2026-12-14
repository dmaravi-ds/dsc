"""Monitoreo opcional con OpenTelemetry + Application Insights (celdas 78, 80 y 81).

Si ENABLE_TELEMETRY no es true, no se configura ningún proveedor: los spans que abren
rag.py y servicio.py son no-op (no cuestan nada y no generan Trace ID) y la demo no
depende de Application Insights.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable

from agent_framework import FunctionInvocationContext, FunctionMiddleware
from opentelemetry import trace

from .config import Config

log = logging.getLogger(__name__)

AGENT_NAME = "CopilotoAsesorBancAnalytics"  # mismo nombre del Agent (filtro "Filter by agent" del portal)
TEAM_ID = os.getenv("TEAM_ID", "BancAnalytics_dmaravi")

# ProxyTracer: si después se activa el proveedor, estos spans pasan a exportarse solos
tracer = trace.get_tracer("agent-monitoring")


def ocultar_dni(texto) -> str:
    """Nada de DNI completos en la telemetría compartida: 00000001 -> XXXX0001."""
    return re.sub(r"\b\d{4}(\d{4})\b", r"XXXX\1", str(texto))


def trace_id_actual(span) -> str | None:
    """Trace ID en hex; None cuando el span es no-op (telemetría apagada)."""
    ctx = span.get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


def registrar_tokens(span, response) -> None:
    uso = getattr(response, "usage_details", None) or {}
    if not isinstance(uso, dict):
        return
    for campo, atributo in {"input_token_count": "gen_ai.usage.input_tokens",
                            "output_token_count": "gen_ai.usage.output_tokens",
                            "total_token_count": "agent.tokens.total"}.items():
        if isinstance(uso.get(campo), int):
            span.set_attribute(atributo, uso[campo])


def _connection_string(credential) -> str:
    """Primero APPLICATIONINSIGHTS_CONNECTION_STRING; si no está, se busca el recurso como en la celda 78."""
    directa = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if directa:
        return directa
    from azure.mgmt.applicationinsights import ApplicationInsightsManagementClient

    componente = ApplicationInsightsManagementClient(
        credential=credential, subscription_id=os.environ["INSIGHTS_SUBSCRIPTION_ID"]
    ).components.get(resource_group_name=os.environ["INSIGHTS_RESOURCE_GROUP"],
                     resource_name=os.environ["INSIGHTS_APP_NAME"])
    return componente.connection_string


def configurar_telemetria(cfg: Config, credential) -> bool:
    """Activa el exportador a Application Insights. Debe llamarse ANTES de crear clientes y agente."""
    if not cfg.telemetria:
        log.info("Telemetría desactivada (ENABLE_TELEMETRY != true)")
        return False

    os.environ["AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING"] = "true"
    os.environ["OTEL_SEMCONV_STABILITY_OPT_IN"] = "gen_ai_latest_experimental"
    os.environ["OTEL_TRACES_SAMPLER"] = "always_on"

    from microsoft.opentelemetry import use_microsoft_opentelemetry  # import perezoso: solo si se usa

    use_microsoft_opentelemetry(
        enable_azure_monitor=True,
        azure_monitor_connection_string=_connection_string(credential),
        azure_monitor_exporter_credential=credential,
        enable_console=False,
        instrumentation_options={"agent_framework": {"enabled": True}},
    )
    log.info("Telemetría activa → Application Insights | equipo: %s | agente: %s", TEAM_ID, AGENT_NAME)
    return True


def cerrar_telemetria() -> None:
    proveedor = trace.get_tracer_provider()
    if hasattr(proveedor, "force_flush"):
        proveedor.force_flush()


def _texto_resultado(resultado) -> str:
    if isinstance(resultado, list):
        return "\n".join(str(getattr(c, "text", None) or c) for c in resultado)
    return str(getattr(resultado, "text", None) or resultado)


class ToolSpanMiddleware(FunctionMiddleware):
    """Un span tool.<nombre> por cada ejecución de Tool (celda 80), sin modificar las Tools."""

    async def process(self, context: FunctionInvocationContext, call_next: Callable[[], Awaitable[None]]) -> None:
        nombre = context.function.name
        argumentos = context.arguments if isinstance(context.arguments, dict) else dict(context.arguments or {})
        inicio = time.perf_counter()
        with tracer.start_as_current_span(f"tool.{nombre}") as span:
            span.set_attribute("gen_ai.agent.name", AGENT_NAME)
            span.set_attribute("course.team", TEAM_ID)
            span.set_attribute("tool.name", nombre)
            for clave, valor in argumentos.items():
                span.set_attribute(f"tool.input.{clave}", ocultar_dni(valor))
            try:
                await call_next()
                salida = ocultar_dni(_texto_resultado(context.result))
                span.set_attribute("tool.output.text", salida[:1200])
                span.set_attribute("tool.output.length", len(salida))
                try:
                    datos = json.loads(salida)
                    span.set_attribute("tool.output.estado", str(datos.get("estado")))
                    if nombre == "tool_kb":
                        span.set_attribute("tool.output.results_count", len(datos.get("fragmentos", [])))
                except (ValueError, AttributeError):
                    pass
                span.set_attribute("tool.status", "success")
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(trace.Status(trace.StatusCode.ERROR, str(exc)))
                span.set_attribute("tool.status", "error")
                raise
            finally:
                span.set_attribute("tool.duration_ms", round((time.perf_counter() - inicio) * 1000, 2))
