# Demo · Copiloto BancAnalytics

Backend FastAPI que expone el agente final del `notebook_incremental.ipynb` (MAF + `gpt-5.6-luna` + RAG en ChromaDB + 8 tools + memoria con compactación + telemetría opcional). Front en Streamlit en `frontend/`.

## Cómo levantarlo
Las dependencias se gestionan con [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock` en la raíz del repo). Desde la raíz:
```bash
uv sync                                    # crea/actualiza .venv exactamente como dice uv.lock
az login                                   # DefaultAzureCredential, sin API keys
uv run uvicorn demo.backend.main:app --reload
```
Front (en otra terminal, con el backend arriba):
```bash
cd demo/frontend
uv run streamlit run app.py                # http://localhost:8501 · BACKEND_URL por defecto http://localhost:8000
```

Grupos de dependencias (`pyproject.toml`):
| Grupo | Para qué | Instalación |
|---|---|---|
| base | backend de la demo (MAF, ChromaDB, FastAPI) | siempre |
| `telemetria` | OpenTelemetry → Application Insights | por defecto |
| `notebooks` | notebooks de los labs (pandas, pypdf, ipykernel, SDKs de Azure AI) | por defecto |
| `frontend` | front de la demo (Streamlit, httpx) | por defecto |

Solo lo necesario para la demo: `uv sync --no-default-groups`. Agregar una dependencia: `uv add paquete` (o `uv add --group notebooks paquete`).
La documentación interactiva queda en http://localhost:8000/docs.

## Endpoints
| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | Modelo, colección, n.º de chunks, telemetría y carpeta de sesiones |
| GET | `/clientes/{dni}/resumen` | Pantalla de atención **sin LLM** (<300 ms): cliente, hasta 2 ofertas con beneficios y textos obligatorios, reclamos, eventos (30 días) y alertas. 404 si el DNI no existe, 422 si el formato es inválido |
| POST | `/sesiones` | Con `{cod_asesor, dni}`: la sesión de ese asesor con ese cliente (201 si es nueva, 200 si ya existía). Sin body: sesión libre |
| GET | `/sesiones?cod_asesor=` | Lista las sesiones guardadas (opcionalmente de un asesor) |
| GET | `/sesiones/{id}?cod_asesor=` | Historial (asesor/copiloto), métricas acumuladas y estado de la memoria |
| DELETE | `/sesiones/{id}?cod_asesor=` | Borra la sesión |
| DELETE | `/asesores/{cod_asesor}/sesiones` | Logout: borra todas las sesiones del asesor → `{borradas}` |
| POST | `/chat` | `{mensaje, session_id?, cod_asesor?}` → respuesta, tools usadas, tokens, costo del turno y de la sesión, latencia, Trace ID |

### Contrato con el front
1. **Login:** el asesor se identifica con su código (AS-999).
2. **Abrir un cliente:** `GET /clientes/{dni}/resumen` pinta la pantalla y `POST /sesiones {cod_asesor, dni}` da el `session_id` del chat.
3. **Preguntas y speech:** `POST /chat {session_id, cod_asesor, mensaje}`. El speech es solo de la oferta de prioridad 1; el de la 2.ª oferta está fuera de alcance.
4. **Volver a un cliente:** se repite `POST /sesiones` con el mismo par y devuelve la misma sesión, con su memoria. Otro asesor con el mismo cliente obtiene otra sesión.
5. **Logout:** `DELETE /asesores/{cod_asesor}/sesiones`.

Si una sesión tiene dueño y el `cod_asesor` falta o no coincide, la API responde **403**. Las sesiones sin dueño (creadas sin body, para curl o Swagger) funcionan como antes.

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
frontend/
  app.py              entrada: login → atención; logout borra las sesiones del asesor
  api.py              cliente HTTP del backend (resumen, sesiones, chat, logout)
  auth.py             login de demo: usuarios_demo.json solo guarda sal + hash PBKDF2
  marca.py            paleta, logo, Kuri y estilos
  vistas/login.py     pantalla de ingreso
  vistas/atencion.py  cliente, 2 ofertas, speech (solo la principal), características, chat
  .streamlit/         tema con la paleta de la marca
```

## Decisiones
- **No se reindexa.** `rag.py` abre `chroma_proyecto/` con `get_collection("bancanalytics_estructura_v1")`. Si el índice no existe, el backend falla al arrancar en vez de reprocesar los documentos.
- **Memoria local fuera del repo.** Cada sesión se guarda como JSON (`AgentSession.to_dict`) en `~/.bancanalytics_copiloto/sesiones/`, en una carpeta con permisos 700. Incluye el historial y las marcas de la compactación, así que una conversación continúa aunque se reinicie el backend.
- **Una sesión por asesor y cliente.** Evita mezclar clientes en la memoria y que dos asesores compartan historial. El dueño se guarda en `state["demo_duenio"]` con el DNI como hash, no en claro. **No hay autenticación real:** el `cod_asesor` lo manda el front; en producción debería salir del token del login.
- **Telemetría opcional.** Si `ENABLE_TELEMETRY` no es `true`, los spans son no-op y `trace_id` vale `null`.
- **Datos de las tools.** Igual que en el notebook, `tools_data/` se regenera con fechas relativas a hoy la primera vez que se usa cada día. `reclamos_demo.json` y `eventos_demo.json` son fijos; el 00000001 tiene un reclamo en revisión y un evento para que la alerta se vea en la demo.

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
