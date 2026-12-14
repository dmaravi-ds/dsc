"""Memoria persistente de las sesiones en la máquina local, fuera del repo.

Cada sesión se guarda como un JSON (AgentSession.to_dict) en SESSIONS_DIR, por defecto
~/.bancanalytics_copiloto/sesiones/. Se guarda el state completo (historial, exclusiones
y resúmenes de la compactación), así que al reiniciar el backend la conversación continúa
exactamente donde quedó.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from agent_framework import AgentSession


class SesionNoEncontrada(KeyError):
    pass


class AlmacenSesiones:
    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self.carpeta.mkdir(parents=True, exist_ok=True)
        os.chmod(self.carpeta, 0o700)  # el historial puede tener datos del cliente: solo el usuario local
        self._locks: dict[str, asyncio.Lock] = {}

    # Un turno a la vez por sesión (evita dos run() pisando el mismo historial)
    def lock(self, session_id: str) -> asyncio.Lock:
        return self._locks.setdefault(session_id, asyncio.Lock())

    def _ruta(self, session_id: str) -> Path:
        # Solo UUID: así un id malicioso no puede escribir fuera de la carpeta
        try:
            uuid.UUID(session_id)
        except (ValueError, TypeError):
            raise SesionNoEncontrada(session_id) from None
        return self.carpeta / f"{session_id}.json"

    def crear(self) -> AgentSession:
        sesion = AgentSession(session_id=str(uuid.uuid4()))
        self.guardar(sesion)
        return sesion

    def existe(self, session_id: str) -> bool:
        try:
            return self._ruta(session_id).exists()
        except SesionNoEncontrada:
            return False

    def cargar(self, session_id: str) -> AgentSession:
        ruta = self._ruta(session_id)
        if not ruta.exists():
            raise SesionNoEncontrada(session_id)
        return AgentSession.from_dict(json.loads(ruta.read_text(encoding="utf-8")))

    def guardar(self, sesion: AgentSession) -> None:
        ruta = self._ruta(sesion.session_id)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(sesion.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        temporal.replace(ruta)  # escritura atómica: no queda un JSON a medias si se corta el proceso

    def borrar(self, session_id: str) -> None:
        ruta = self._ruta(session_id)
        if not ruta.exists():
            raise SesionNoEncontrada(session_id)
        ruta.unlink()
        self._locks.pop(session_id, None)

    def listar(self) -> list[dict]:
        archivos = sorted(self.carpeta.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [{"session_id": p.stem,
                 "actualizado": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
                for p in archivos]
