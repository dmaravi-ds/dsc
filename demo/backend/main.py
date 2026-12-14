"""API del Copiloto BancAnalytics (FastAPI).

Levantar desde la raíz del repo:
    .venv/bin/uvicorn demo.backend.main:app --reload
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response

from .agente import crear_agente
from .config import Config
from .esquemas import ChatRequest, ChatResponse, SesionDetalle
from .llm import crear_chat_client, crear_credencial, crear_embedding_client
from .rag import BaseConocimiento
from .servicio import Copiloto
from .sesiones import AlmacenSesiones, SesionNoEncontrada
from .telemetria import cerrar_telemetria, configurar_telemetria
from .tools import crear_tools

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


@app.post("/sesiones", status_code=201)
def crear_sesion():
    return {"session_id": _copiloto().sesiones.crear().session_id}


@app.get("/sesiones")
def listar_sesiones():
    return _copiloto().sesiones.listar()


@app.get("/sesiones/{session_id}", response_model=SesionDetalle)
def ver_sesion(session_id: str):
    try:
        return _copiloto().detalle(session_id)
    except SesionNoEncontrada:
        raise HTTPException(404, "Sesión no encontrada") from None


@app.delete("/sesiones/{session_id}", status_code=204)
def borrar_sesion(session_id: str):
    try:
        _copiloto().sesiones.borrar(session_id)
    except SesionNoEncontrada:
        raise HTTPException(404, "Sesión no encontrada") from None
    return Response(status_code=204)


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    copiloto = _copiloto()
    if req.session_id is not None and not copiloto.sesiones.existe(req.session_id):
        raise HTTPException(404, "Sesión no encontrada")
    return await copiloto.responder(req.mensaje, req.session_id)
