# Demo · Copiloto BancAnalytics

Backend FastAPI que expone el agente final del `notebook_incremental.ipynb` (MAF + `gpt-5.6-luna` + RAG en ChromaDB + 8 tools + memoria con compactación + telemetría opcional). El front se agregará más adelante en `frontend/`.

## Cómo levantarlo
Las dependencias se gestionan con [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock` en la raíz del repo). Desde la raíz:
```bash
uv sync                                    # crea/actualiza .venv exactamente como dice uv.lock
az login                                   # DefaultAzureCredential, sin API keys
uv run uvicorn demo.backend.main:app --reload
```

Grupos de dependencias (`pyproject.toml`):
| Grupo | Para qué | Instalación |
|---|---|---|
| base | backend de la demo (MAF, ChromaDB, FastAPI) | siempre |
| `telemetria` | OpenTelemetry → Application Insights | por defecto |
| `notebooks` | notebooks de los labs (pandas, pypdf, ipykernel, SDKs de Azure AI) | por defecto |

Solo lo necesario para la demo: `uv sync --no-default-groups`. Agregar una dependencia: `uv add paquete` (o `uv add --group notebooks paquete`).
La documentación interactiva queda en http://localhost:8000/docs.

## Endpoints
| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | Modelo, colección, n.º de chunks, telemetría y carpeta de sesiones |
| POST | `/sesiones` | Crea una sesión → `{session_id}` |
| GET | `/sesiones` | Lista las sesiones guardadas |
| GET | `/sesiones/{id}` | Historial (asesor/copiloto), métricas acumuladas y estado de la memoria |
| DELETE | `/sesiones/{id}` | Borra la sesión |
| POST | `/chat` | `{mensaje, session_id?}` → respuesta, tools usadas, tokens, costo del turno y de la sesión, latencia, Trace ID |

## Estructura
```
backend/
  config.py      variables de entorno y rutas (celda 5)
  llm.py         clientes de chat y embeddings con Entra ID (celdas 5, 21)
  prompt.py      system prompt final y prompt de resumen (celdas 6, 7, 29, 58)
  rag.py         ChromaDB en solo lectura + recuperar_fragmentos (celdas 25, 79)
  tools/         datos ficticios y las 8 tools (celdas 48 a 53)
  agente.py      Agent + memoria + compactación (celda 58)
  telemetria.py  OpenTelemetry → Application Insights, opcional (celdas 78, 80, 81)
  sesiones.py    memoria persistente en disco, fuera del repo
  costos.py      costo por tokens
  servicio.py    un turno del copiloto (ejecutar_agente, celda 81)
  main.py        API FastAPI
frontend/        (pendiente)
```

## Decisiones
- **No se reindexa.** `rag.py` abre `chroma_proyecto/` con `get_collection("bancanalytics_estructura_v1")`. Si el índice no existe, el backend falla al arrancar en vez de reprocesar los documentos.
- **Memoria local fuera del repo.** Cada sesión se guarda como JSON (`AgentSession.to_dict`) en `~/.bancanalytics_copiloto/sesiones/`, en una carpeta con permisos 700. Incluye el historial y las marcas de la compactación, así que una conversación continúa aunque se reinicie el backend.
- **Telemetría opcional.** Si `ENABLE_TELEMETRY` no es `true`, los spans son no-op y `trace_id` vale `null`.
- **Datos de las tools.** Igual que en el notebook, `tools_data/` se regenera con fechas relativas a hoy la primera vez que se usa cada día.

## Variables opcionales (`.env`)
| Variable | Por defecto |
|---|---|
| `SESSIONS_DIR` | `~/.bancanalytics_copiloto/sesiones` |
| `CHROMA_DIR` / `CHROMA_COLLECTION` | `chroma_proyecto` / `bancanalytics_estructura_v1` |
| `TOOLS_DATA_DIR` | `tools_data` |
| `PRECIO_ENTRADA_USD_1M` / `PRECIO_SALIDA_USD_1M` | `0.20` / `1.20` (Azure Global Standard, gpt-5.6-luna) |
| `ENABLE_TELEMETRY` | `false` |
| `APPLICATIONINSIGHTS_CONNECTION_STRING`, o bien `INSIGHTS_SUBSCRIPTION_ID` + `INSIGHTS_RESOURCE_GROUP` + `INSIGHTS_APP_NAME` | solo si la telemetría está activa |
| `TEAM_ID` | `BancAnalytics_dmaravi` |
