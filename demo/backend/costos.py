"""Costo de un turno a partir de los tokens que reporta el modelo (usage_details).

Azure aplica prompt caching automático: de los tokens de entrada, una parte se lee de la
caché (más barata) y otra se escribe en ella. input_token_count ya incluye ambas.
"""
from __future__ import annotations

from .config import Config


def desglose_tokens(uso: dict) -> dict:
    entrada = uso.get("input_token_count") or 0
    salida = uso.get("output_token_count") or 0
    return {
        "entrada": entrada,
        "cacheados": uso.get("cache_read_input_token_count") or 0,
        "cache_escritura": uso.get("cache_creation_input_token_count") or 0,
        "salida": salida,
        "razonamiento": uso.get("reasoning_output_token_count") or 0,
        "total": uso.get("total_token_count") or entrada + salida,
    }


def costo_usd(tokens: dict, cfg: Config) -> float:
    sin_cache = max(0, tokens["entrada"] - tokens["cacheados"] - tokens["cache_escritura"])
    return round((sin_cache * cfg.precio_entrada_1m
                  + tokens["cacheados"] * cfg.precio_cache_lectura_1m
                  + tokens["cache_escritura"] * cfg.precio_cache_escritura_1m
                  + tokens["salida"] * cfg.precio_salida_1m) / 1_000_000, 6)
