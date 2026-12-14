"""Recuperación sobre ChromaDB (celdas 25 y 79).

El índice se construyó en el Lab 3 (celda 23). Aquí solo se ABRE con get_collection:
no hay get_or_create, upsert ni cálculo de embeddings de documentos. Si la colección
no existe, el backend falla al arrancar en vez de reprocesar.
"""
from __future__ import annotations

import time

import chromadb
from chromadb.config import Settings
from opentelemetry import trace

from .config import Config
from .telemetria import AGENT_NAME, TEAM_ID, ocultar_dni, tracer


class BaseConocimiento:
    def __init__(self, cfg: Config, cliente_embeddings):
        if not (cfg.chroma_dir / "chroma.sqlite3").exists():
            raise RuntimeError(f"No se encontró el índice de ChromaDB en {cfg.chroma_dir}. "
                               "Ejecuta primero la sección 6 del notebook (no se reindexa desde la demo).")
        self._chroma = chromadb.PersistentClient(path=str(cfg.chroma_dir),
                                                 settings=Settings(anonymized_telemetry=False))
        self.coleccion = self._chroma.get_collection(cfg.coleccion)  # lanza error si no existe
        self.cliente_embeddings = cliente_embeddings
        self.modelo_embedding = cfg.modelo_embedding

    def total_chunks(self) -> int:
        return self.coleccion.count()

    async def recuperar_fragmentos(self, pregunta: str, categoria: str | None = None, top_k: int = 3) -> list[dict]:
        """Misma recuperar_fragmentos() de la sección 6 + span rag.retrieval (sección 27)."""
        inicio = time.perf_counter()
        with tracer.start_as_current_span("rag.retrieval") as span:
            span.set_attribute("gen_ai.agent.name", AGENT_NAME)
            span.set_attribute("course.team", TEAM_ID)
            span.set_attribute("rag.vector_db", "ChromaDB")
            span.set_attribute("rag.collection", self.coleccion.name)
            span.set_attribute("rag.embedding_model", self.modelo_embedding)
            span.set_attribute("rag.query.text", ocultar_dni(pregunta))
            span.set_attribute("rag.top_k", top_k)
            if categoria is not None:
                span.set_attribute("rag.filter.category", categoria)
            try:
                fragmentos = []
                total = self.coleccion.count()
                if total > 0:
                    embedding = await self.cliente_embeddings.get_embeddings([pregunta])
                    parametros = {"query_embeddings": [embedding[0].vector],
                                  "n_results": min(top_k, total),
                                  "include": ["documents", "metadatas", "distances"]}
                    if categoria is not None:
                        parametros["where"] = {"categoria": categoria}
                    r = self.coleccion.query(**parametros)
                    fragmentos = [{"id": i, "text": t, "metadata": m, "distancia": d}
                                  for i, t, m, d in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])]

                similitudes = [1 - f["distancia"] for f in fragmentos]  # colección con distancia coseno
                span.set_attribute("rag.retrieval.results_count", len(fragmentos))
                span.set_attribute("rag.chunks.ids", [f["id"] for f in fragmentos])
                span.set_attribute("rag.chunks.sources", [str(f["metadata"].get("fuente", "sin_fuente")) for f in fragmentos])
                span.set_attribute("rag.chunks.distances", [round(f["distancia"], 4) for f in fragmentos])
                span.set_attribute("rag.chunks.similarities", [round(s, 4) for s in similitudes])
                span.set_attribute("rag.chunks.content", [f["text"][:600] for f in fragmentos])  # recorte solo en telemetría
                if similitudes:
                    span.set_attribute("rag.retrieval.similarity.average", round(sum(similitudes) / len(similitudes), 4))
                    span.set_attribute("rag.retrieval.similarity.max", round(max(similitudes), 4))
                span.set_attribute("rag.retrieval.status", "success")
                return fragmentos
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(trace.Status(trace.StatusCode.ERROR, str(exc)))
                span.set_attribute("rag.retrieval.status", "error")
                raise
            finally:
                span.set_attribute("rag.retrieval.duration_ms", round((time.perf_counter() - inicio) * 1000, 2))
