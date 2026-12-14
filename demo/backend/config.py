"""Configuración de la demo: variables de entorno y rutas.

Sale de la celda 5 del notebook_incremental (load_dotenv + FOUNDRY_*). Las rutas se
resuelven desde la raíz del repo, así el backend funciona sin importar desde dónde
se lance uvicorn.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ_REPO = Path(__file__).resolve().parents[2]

# Primero el .env local (no versionado); "env" es la plantilla del repo y solo completa lo que falte
load_dotenv(RAIZ_REPO / ".env")
load_dotenv(RAIZ_REPO / "env")


def _bool(nombre: str, defecto: bool = False) -> bool:
    return os.getenv(nombre, str(defecto)).strip().lower() in ("1", "true", "si", "sí", "yes")


@dataclass(frozen=True)
class Config:
    endpoint_llm: str
    modelo_llm: str
    modelo_embedding: str
    chroma_dir: Path
    coleccion: str
    sesiones_dir: Path
    telemetria: bool
    precio_entrada_1m: float
    precio_salida_1m: float
    precio_cache_lectura_1m: float
    precio_cache_escritura_1m: float

    @classmethod
    def desde_entorno(cls) -> "Config":
        return cls(
            endpoint_llm=os.environ["FOUNDRY_MODEL_ENDPOINT"],
            modelo_llm=os.environ["FOUNDRY_MODEL_DEPLOYMENT"],            # gpt-5.6-luna
            modelo_embedding=os.environ["FOUNDRY_EMBEDDING_DEPLOYMENT"],  # text-embedding-3-small
            # Índice ya construido en el Lab 3 (celda 23): solo se lee, nunca se reindexa
            chroma_dir=Path(os.getenv("CHROMA_DIR", RAIZ_REPO / "chroma_proyecto")),
            coleccion=os.getenv("CHROMA_COLLECTION", "bancanalytics_estructura_v1"),
            # La memoria de las sesiones se guarda en la máquina local, fuera del repo
            sesiones_dir=Path(os.getenv("SESSIONS_DIR", Path.home() / ".bancanalytics_copiloto" / "sesiones")).expanduser(),
            telemetria=_bool("ENABLE_TELEMETRY"),
            # Precio Azure Global Standard de gpt-5.6-luna (USD por 1M de tokens); se puede cambiar en el .env
            precio_entrada_1m=float(os.getenv("PRECIO_ENTRADA_USD_1M", "0.20")),
            precio_salida_1m=float(os.getenv("PRECIO_SALIDA_USD_1M", "1.20")),
            # Prompt caching de Azure: los tokens de entrada repetidos (prompt, tools, historial) cuestan 10 veces menos
            precio_cache_lectura_1m=float(os.getenv("PRECIO_CACHE_LECTURA_USD_1M", "0.02")),
            precio_cache_escritura_1m=float(os.getenv("PRECIO_CACHE_ESCRITURA_USD_1M", "0.25")),
        )
