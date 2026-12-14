"""API del Copiloto BancAnalytics (FastAPI).

Levantar desde la raíz del repo:
    .venv/bin/uvicorn demo.backend.main:app --reload
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Query, Response

from .agente import crear_agente
from .config import Config
from .esquemas import ChatRequest, ChatResponse, NuevaSesion, ResumenCliente, SesionDetalle
from .llm import crear_chat_client, crear_credencial, crear_embedding_client
from .rag import BaseConocimiento
from .servicio import Copiloto
from .sesiones import AlmacenSesiones, SesionAjena, SesionNoEncontrada
from .telemetria import cerrar_telemetria, configurar_telemetria
from .tools import crear_tools
from .tools.asesor import _validar_asesor
from .tools.cliente import resumen_cliente
from .tools.comunes import comprobar_formato_dni

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("copiloto")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = Config.desde_entorno()
    credential = crear_credencial()
    # Igual que la celda 78: primero el monitoreo y DESPUÉS los clientes y el agente
    telemetria = configurar_telemetria(cfg, credential)

    base = BaseConocimiento(cfg, crear_embedding_client(cfg, credential))
    agente = crear_agente(crear_chat_client(cfg, credential), crear_chat_client(cfg, credential), crear_tools(base))
    sesiones = AlmacenSesiones(cfg.sesiones_dir)

    app.state.cfg = cfg
    app.state.base = base
    app.state.telemetria = telemetria
    app.state.copiloto = Copiloto(cfg, agente, sesiones, telemetria)
    log.info("Copiloto listo | modelo %s | colección %s (%d chunks) | sesiones en %s",
             cfg.modelo_llm, cfg.coleccion, base.total_chunks(), cfg.sesiones_dir)
    yield
    if telemetria:
        cerrar_telemetria()  # envía las trazas pendientes


app = FastAPI(title="Copiloto BancAnalytics · Demo", version="0.1.0", lifespan=lifespan)


def _copiloto() -> Copiloto:
    return app.state.copiloto


@app.get("/health")
def health():
    cfg: Config = app.state.cfg
    return {"status": "ok", "modelo": cfg.modelo_llm, "embeddings": cfg.modelo_embedding,
            "coleccion": cfg.coleccion, "chunks": app.state.base.total_chunks(),
            "telemetria": app.state.telemetria, "sesiones_dir": str(cfg.sesiones_dir)}


# Estados de las tools -> código HTTP para el front
HTTP_POR_ESTADO = {"DNI_VACIO": 422, "DNI_FORMATO_INVALIDO": 422, "ASESOR_INVALIDO": 422,
                   "CLIENTE_NO_ENCONTRADO": 404, "ASESOR_NO_ENCONTRADO": 404,
                   "CLIENTE_DUPLICADO": 409, "FUENTE_NO_DISPONIBLE": 503}
SESION_AJENA = "La sesión pertenece a otro asesor"


def _error_si_falla(resultado: dict):
    if resultado["estado"] in HTTP_POR_ESTADO:
        raise HTTPException(HTTP_POR_ESTADO[resultado["estado"]],
                            {"estado": resultado["estado"], "mensaje": resultado.get("mensaje")})


def _asesor_valido(cod_asesor: str) -> str:
    cod, error = _validar_asesor(cod_asesor)
    if error:
        _error_si_falla(error)
    return cod


@app.get("/clientes/{dni}/resumen", response_model=ResumenCliente)
def resumen(dni: str):
    """Pantalla de atención en una sola lectura, sin LLM: cliente, hasta 2 ofertas, reclamos, eventos y alertas."""
    resultado = resumen_cliente(dni)
    _error_si_falla(resultado)
    return resultado


@app.post("/sesiones", status_code=201)
def crear_sesion(response: Response, datos: NuevaSesion | None = Body(default=None)):
    """Con {cod_asesor, dni}: una sesión por asesor y cliente (si ya existe, la devuelve). Sin body: sesión libre."""
    sesiones = _copiloto().sesiones
    if datos is None:
        return {"session_id": sesiones.crear().session_id, "nueva": True}
    cod = _asesor_valido(datos.cod_asesor)
    validacion = comprobar_formato_dni(datos.dni)
    _error_si_falla(validacion)
    dni = datos.dni.strip()
    existente = sesiones.buscar(cod, dni)
    if existente:
        response.status_code = 200
        return {"session_id": existente, "nueva": False}
    return {"session_id": sesiones.crear(cod, dni).session_id, "nueva": True}


@app.get("/sesiones")
def listar_sesiones(cod_asesor: str | None = Query(default=None)):
    return _copiloto().sesiones.listar(cod_asesor.strip().upper() if cod_asesor else None)


@app.get("/sesiones/{session_id}", response_model=SesionDetalle)
def ver_sesion(session_id: str, cod_asesor: str | None = Query(default=None)):
    try:
        return _copiloto().detalle(session_id, cod_asesor)
    except SesionNoEncontrada:
        raise HTTPException(404, "Sesión no encontrada") from None
    except SesionAjena:
        raise HTTPException(403, SESION_AJENA) from None


@app.delete("/sesiones/{session_id}", status_code=204)
def borrar_sesion(session_id: str, cod_asesor: str | None = Query(default=None)):
    sesiones = _copiloto().sesiones
    try:
        sesiones.verificar_acceso(session_id, cod_asesor)
        sesiones.borrar(session_id)
    except SesionNoEncontrada:
        raise HTTPException(404, "Sesión no encontrada") from None
    except SesionAjena:
        raise HTTPException(403, SESION_AJENA) from None
    return Response(status_code=204)


@app.delete("/asesores/{cod_asesor}/sesiones")
def logout_asesor(cod_asesor: str):
    """Logout: borra todas las sesiones del asesor (no deja datos de clientes en el equipo)."""
    return {"borradas": _copiloto().sesiones.borrar_de_asesor(_asesor_valido(cod_asesor))}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    copiloto = _copiloto()
    if req.session_id is not None and not copiloto.sesiones.existe(req.session_id):
        raise HTTPException(404, "Sesión no encontrada")
    try:
        return await copiloto.responder(req.mensaje, req.session_id, req.cod_asesor)
    except SesionAjena:
        raise HTTPException(403, SESION_AJENA) from None
