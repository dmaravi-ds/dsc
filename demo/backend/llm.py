"""Clientes de Azure OpenAI con Microsoft Entra ID (celdas 5 y 21): sin API keys."""
from __future__ import annotations

from azure.identity import DefaultAzureCredential
from agent_framework.openai import OpenAIChatClient, OpenAIEmbeddingClient

from .config import Config


def crear_credencial() -> DefaultAzureCredential:
    return DefaultAzureCredential()


def crear_chat_client(cfg: Config, credential) -> OpenAIChatClient:
    return OpenAIChatClient(model=cfg.modelo_llm, base_url=cfg.endpoint_llm, credential=credential)


def crear_embedding_client(cfg: Config, credential) -> OpenAIEmbeddingClient:
    # mismo endpoint que el LLM (Laboratorio 3)
    return OpenAIEmbeddingClient(model=cfg.modelo_embedding, base_url=cfg.endpoint_llm, credential=credential)
