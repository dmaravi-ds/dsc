"""Contratos de la API (request y response)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    mensaje: str = Field(min_length=1, max_length=4000, description="Mensaje del asesor.")
    session_id: str | None = Field(default=None, description="Si no se envía, se crea una sesión nueva.")
    cod_asesor: str | None = Field(default=None, description="Asesor dueño de la sesión (obligatorio si la sesión tiene dueño).")


class NuevaSesion(BaseModel):
    cod_asesor: str = Field(description="Código del asesor (AS-999).")
    dni: str = Field(description="DNI del cliente que se atiende: una sesión por asesor y cliente.")


class ResumenCliente(BaseModel):
    estado: str
    cliente: dict
    estado_ofertas: str
    mensaje_ofertas: str | None = None
    ofertas: list[dict]
    reclamos: dict
    eventos: dict
    alertas: list[str]
    aviso: str


class Tokens(BaseModel):
    entrada: int = 0
    cacheados: int = 0         # parte de la entrada leída de la caché de Azure (10 veces más barata)
    cache_escritura: int = 0
    salida: int = 0
    razonamiento: int = 0      # incluidos en salida
    total: int = 0


class Memoria(BaseModel):
    almacenados: int
    enviados_al_modelo: int
    excluidos: int
    resumenes: int


class ChatResponse(BaseModel):
    session_id: str
    respuesta: str
    tools: list[str]
    tokens: Tokens
    costo_usd: float
    costo_sesion_usd: float
    turnos_sesion: int
    duracion_ms: float
    trace_id: str | None
    memoria: Memoria


class MensajeHistorial(BaseModel):
    rol: str
    texto: str
    excluido: bool = False


class SesionDetalle(BaseModel):
    session_id: str
    mensajes: list[MensajeHistorial]
    metricas: dict
    memoria: Memoria
