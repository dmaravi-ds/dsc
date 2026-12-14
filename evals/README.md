# Evals · Optimización de tokens del Copiloto

Comparamos variantes del agente con las mismas conversaciones para ver cuánto baja el costo sin perder calidad.

El registro completo de las evaluaciones con LLM-as-a-Judge (Lab 5 y Fase 1, caso por caso) está en [`PRUEBAS_JUEZ.md`](PRUEBAS_JUEZ.md).

## Cómo correrlo
```bash
uv run python -m evals.correr                                   # 5 variantes × 2 repeticiones (~10 min, < US$ 0.10)
uv run python -m evals.correr --reps 1 --variantes V0_base V4_combinada
uv run python -m evals.reevaluar evals/resultados/resultados_XXXX.json   # recalcula los chequeos sin llamar al modelo
uv run python -m evals.correr_juez                              # V0 vs V5 con el LLM-as-a-Judge del Lab 5 (3 repeticiones)
```

| Archivo | Qué hace |
|---|---|
| `escenarios.py` | 2 conversaciones de 5 turnos (las pruebas del Lab 6 + asesor y casos borde) con chequeos por reglas: tools esperadas o prohibidas, textos obligatorios y DNI completo prohibido |
| `variantes.py` | Las variantes de optimización |
| `correr.py` | Ejecuta las variantes con el mismo backend (`demo/backend`) y guarda los tokens por turno |
| `reporte.py` / `reevaluar.py` | Arman el reporte Markdown en `resultados/` |
| `juez.py` / `correr_juez.py` | LLM-as-a-Judge del Lab 5 (mismas instrucciones y escala 0-4) sobre `golden_dataset.json` (6 casos del Lab 5) + `golden_extra.json` (SPEECH-01 y LEADS-01) |

## Hallazgo principal: Azure ya cachea el prompt
`usage_details` trae `cache_read_input_token_count`: **~90 % de los tokens de entrada se leen de la caché**. Esos tokens cuestan US$ 0.02 por 1M, en vez de US$ 0.20. Por eso:

- El costo real es **~2.7 veces menor** que el calculado sin caché (US$ 0.0070 vs US$ 0.0189 por 10 preguntas).
- El costo se reparte así: **salida 55 %**, escritura en caché 26 %, lectura de caché 19 % y entrada sin caché ~0 %. Reducir tokens de entrada ahorra poco; **lo que más pesa es la salida** (US$ 1.20 por 1M).
- El backend ahora calcula `costo_usd` con este desglose (`demo/backend/costos.py`).

## Resultados (`resultados/reporte_20261213_224900.md`)
Promedio por repetición de 10 preguntas, 2 repeticiones por variante.

| Variante | Qué cambia | Calidad | Tokens entrada | Tokens salida | Costo real | Δ vs base | Latencia |
|---|---|---|---|---|---|---|---|
| V0_base | backend actual | 20/20 | 75,160 | 3,230 | US$ 0.0070 | — | 4.0 s |
| V1_json_compacto | tools devuelven JSON sin `indent=2` | 20/20 | 70,122 | 2,949 | US$ 0.0063 | −10 % | 4.0 s |
| V2_respuesta_concisa | mismo formato de 5 secciones, con tope de extensión | 20/20 | 70,146 | **2,304** | US$ 0.0055 | **−22 %** | 3.6 s |
| V3_historial_sin_tools | se podan del historial las llamadas y los resultados de tools | 20/20 | **58,046** | 2,883 | US$ 0.0062 | −12 % | 3.7 s |
| V4_combinada | V1 + V2 + V3 | 20/20 | 56,766 | 2,448 | US$ 0.0054 | **−24 %** | 3.5 s |

Equivale a **~US$ 0.0005 por pregunta** en la base y **~US$ 0.0004** en la combinada.

## Conclusiones
1. **Respuesta concisa (V2): la de mayor impacto.** Recorta ~30 % de la salida, que es lo más caro, sin perder secciones, fuentes, textos obligatorios ni la regla de pre-aprobada. Además baja la latencia.
2. **JSON compacto (V1): sin riesgo.** Es un cambio de una línea en `tools/comunes.py` (`separators=(",", ":")`) y el modelo lee igual el JSON.
3. **Podar tools del historial (V3): ahorra entrada, pero con cuidado.** La memoria funcionó (A5 recordó "pre-aprobada") porque la respuesta final ya resume los datos clave. Sin embargo, se pierde el JSON crudo (por ejemplo, el id de campaña o la cuota exacta) para preguntas de seguimiento muy específicas. Además, como la entrada ya está 90 % cacheada, el ahorro en dinero es menor que el ahorro en tokens.
4. **Lo que no conviene tocar:** acortar el system prompt o reordenar las tools rompería la caché (el prefijo debe ser idéntico), y la entrada ya es casi gratis.

## Limitaciones
- Son 2 repeticiones; diferencias menores al ~10 % están dentro del ruido. Por ejemplo, V1 bajó la salida aunque no la toca.
- Los chequeos son reglas (regex y tools), no un LLM juez. No miden el estilo ni la utilidad de un speech más corto. Antes de adoptar V2 conviene revisar a mano algunos speeches o volver a correr el LLM-as-a-Judge del Lab 5.
- La compactación (resumen) no se activa en conversaciones de 5 turnos, así que su efecto no está medido aquí.

## Fase 1 · Validación de V5 (respuesta concisa + JSON compacto) con LLM-as-a-Judge

Se hicieron dos pruebas, ambas con 3 repeticiones:
- `resultados/juez_20261213_230331.md`: juez del Lab 5 sobre 8 casos de un turno.
- `resultados/reporte_20261213_230722.md`: chequeos por reglas sobre las conversaciones de 5 turnos.

| Prueba | V0_base | V5_concisa_json |
|---|---|---|
| Juez · correctness | 3.67 (2 puntajes ≤ 2) | 3.54 (3 puntajes ≤ 2) |
| Juez · instruction_following | 3.50 | 3.46 |
| Juez · groundedness | 3.50 | 3.83 |
| Juez · tool_selection | 3.61 | 3.61 |
| Juez · costo real por caso | US$ 0.00059 | US$ 0.00055 (−7 %) |
| Reglas multi-turno · calidad | 30/30 | 30/30 |
| Reglas multi-turno · costo real (10 preguntas) | US$ 0.0063 | US$ 0.0054 (−14 %) |
| Latencia media | 4.1 s | 3.4 s |

**Decisión: no se adopta V5 por ahora.** Según el criterio fijado de antemano (no bajar más de 0.1 en ninguna dimensión), correctness bajó 0.13.

**Por qué bajó.** La caída viene de un solo caso: RAG-01 en la repetición 2 (correctness = 1).
- En esa corrida el modelo pidió `tool_kb` con `top_k=3`.
- El fragmento con la respuesta (`bca-ce_chunk_03`, Condiciones) queda **4.º** en el ranking para esa pregunta, así que no se recuperó.
- El modelo respondió correctamente que no tenía información suficiente.
- En las otras 5 corridas de RAG-01, en ambas variantes, pidió `top_k=5` y acertó.

Es una debilidad del RAG que también existe en la base: no se puede atribuir al prompt conciso, pero tampoco descartar con 3 repeticiones.

**Aprendizajes:**
1. Con más repeticiones, el ahorro de V5 resultó menor que la primera estimación: **−7 % a −14 %**, no −22 %. Por pregunta son unos US$ 0.00004 a 0.00009, poco frente al riesgo de calidad.
2. El juez encontró problemas de calidad **comunes a ambas variantes**, que valen más que el ahorro:
   - **SPEECH-01 (2.89/4):** agrega TEA y vigencia no pedidas y no siempre maneja la objeción del cliente.
   - **TOOL-01:** a veces no llama a `validar_formato_dni` ante un DNI inválido evidente.
   - **RAG-01:** depende de que el modelo elija `top_k=5`.
3. Siguiente paso sugerido: corregir el RAG (`top_k` mínimo de 5, o mejorar el chunk de Condiciones) y volver a evaluar V5 con más repeticiones.

## Corrección aplicada: `top_k` fijo de 5 en `tool_kb`
`demo/backend/tools/kb.py` recupera **siempre 5 fragmentos** (`TOP_K = 5`). El modelo ya no elige la cantidad.

- **Paso 1 (mínimo de 5):** primero se dejó el parámetro `top_k` y solo se subía a 5 cuando el modelo pedía menos. Con la consulta que falló y `top_k=3` llegaban 5 fragmentos, incluido `bca-ce_chunk_03`.
- **Paso 2 (fijo):** después se quitó `top_k` de la firma de la tool. El esquema que ve el modelo queda en `pregunta` y `categoria`, y desaparece el estado `TOP_K_INVALIDO`.
- **Caché:** al cambiar el esquema de la tool, la caché del prompt de Azure se invalida **una vez**. En la primera llamada se vio cacheados 2617, escritura 4038 y US$ 0.001386; en las siguientes vuelve a ser normal.
- **Verificado:** el esquema es `['categoria', 'pregunta']`, llegan 5 fragmentos con y sin categoría, y una llamada a la API respondió bien usando `tool_kb`.
- **Impacto** (`resultados/reporte_20261213_230947.md`, 1 repetición de la base): calidad 10/10 y costo real de US$ 0.0065 por 10 preguntas, frente a US$ 0.0063 antes (+3 %, dentro del ruido). Esa medición es del paso 1; con el valor fijo la recuperación es igual a la de esos casos, porque el modelo ya pedía 5 casi siempre.
- **Pendiente:** volver a correr `correr_juez` (V0 vs V5) para ver si, sin este ruido del RAG, V5 cumple el criterio de calidad.

