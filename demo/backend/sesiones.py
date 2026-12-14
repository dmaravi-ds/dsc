"""Memoria persistente de las sesiones en la máquina local, fuera del repo.

Cada sesión se guarda como un JSON (AgentSession.to_dict) en SESSIONS_DIR, por defecto
~/.bancanalytics_copiloto/sesiones/. Se guarda el state completo (historial, exclusiones
y resúmenes de la compactación), así que al reiniciar el backend la conversación continúa
exactamente donde quedó.

Cada sesión puede tener un dueño: un asesor atendiendo a un cliente (state["demo_duenio"]).
Así varios asesores pueden atender al mismo cliente sin compartir memoria, y un asesor no
mezcla a dos clientes en el mismo historial. El DNI se guarda como hash, no en claro.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from agent_framework import AgentSession


CLAVE_DUENIO = "demo_duenio"


class SesionNoEncontrada(KeyError):
    pass


class SesionAjena(PermissionError):
    """La sesión pertenece a otro asesor."""


def huella_cliente(dni: str) -> str:
    # Hash corto del DNI: sirve para encontrar la sesión sin guardar el DNI en claro en los metadatos
    return hashlib.sha256(str(dni).strip().encode()).hexdigest()[:16]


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

    def crear(self, cod_asesor: str | None = None, dni: str | None = None) -> AgentSession:
        sesion = AgentSession(session_id=str(uuid.uuid4()))
        if cod_asesor:
            sesion.state[CLAVE_DUENIO] = {"cod_asesor": cod_asesor,
                                          "cliente": huella_cliente(dni) if dni else None}
        self.guardar(sesion)
        return sesion

    def _duenios(self):
        """(session_id, dueño) de todas las sesiones. Recorre los JSON: alcanza para el volumen de la demo."""
        for ruta in self.carpeta.glob("*.json"):
            try:
                estado = json.loads(ruta.read_text(encoding="utf-8")).get("state", {})
            except (OSError, json.JSONDecodeError):
                continue
            yield ruta.stem, estado.get(CLAVE_DUENIO)

    def buscar(self, cod_asesor: str, dni: str) -> str | None:
        """Sesión existente de ese asesor con ese cliente, o None."""
        huella = huella_cliente(dni)
        for session_id, duenio in self._duenios():
            if duenio and duenio["cod_asesor"] == cod_asesor and duenio.get("cliente") == huella:
                return session_id
        return None

    def duenio(self, session_id: str) -> dict | None:
        return self.cargar(session_id).state.get(CLAVE_DUENIO)

    def verificar_acceso(self, session_id: str, cod_asesor: str | None) -> None:
        """Una sesión con dueño solo la usa su asesor. Las sesiones sin dueño (curl, Swagger) siguen libres."""
        duenio = self.duenio(session_id)
        if duenio and duenio["cod_asesor"] != (cod_asesor or "").strip().upper():
            raise SesionAjena(session_id)

    def borrar_de_asesor(self, cod_asesor: str) -> int:
        """Logout: borra todas las sesiones de ese asesor."""
        ids = [s for s, d in self._duenios() if d and d["cod_asesor"] == cod_asesor]
        for session_id in ids:
            self.borrar(session_id)
        return len(ids)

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

    def listar(self, cod_asesor: str | None = None) -> list[dict]:
        duenios = dict(self._duenios())
        archivos = sorted(self.carpeta.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [{"session_id": p.stem,
                 "cod_asesor": (duenios.get(p.stem) or {}).get("cod_asesor"),
                 "actualizado": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
                for p in archivos
                if cod_asesor is None or (duenios.get(p.stem) or {}).get("cod_asesor") == cod_asesor]
