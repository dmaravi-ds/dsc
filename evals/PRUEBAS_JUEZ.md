# Pruebas con LLM-as-a-Judge

Registro de todas las evaluaciones del copiloto hechas con el juez del Laboratorio 5. Por ahora son dos corridas y no se hicieron más.

| # | Corrida | Fecha | Qué se evaluó | Casos × repeticiones | Archivo de resultados |
|---|---|---|---|---|---|
| 1 | Lab 5 (notebook) | Lab 5 | Agente del notebook (Lab 4) | 6 × 1 | `tmp/resultados_lab5.json` |
| 2 | Fase 1 de optimización | 13/12/2026 | `V0_base` vs `V5_concisa_json` (backend `demo/`) | 8 × 3 × 2 variantes = 48 | `resultados/juez_20261213_230331.{md,json}` |

---

## 1. Configuración del juez (igual en ambas corridas)

- **Modelo:** `gpt-5.6-luna`, el mismo modelo que el agente. Puede haber sesgo hacia su propio estilo (ya observado en el Lab 5).
- **Instrucciones:** las de la sección 22 del notebook (`evals/juez.py` → `JUDGE_INSTRUCTIONS`), sin cambios.
- **Entrada:** por cada caso recibe `case_id`, `query`, `ground_truth` y `actual_execution`. En `actual_execution` van la respuesta, las tools que **realmente** se ejecutaron y los fragmentos que devolvió `tool_kb`.
  - En el Lab 5 se capturaban con `registro_tools`.
  - En la Fase 1 se capturan con el middleware `CapturaTools`, sin tocar el backend.
- **Escala:** 0 a 4 por dimensión.
  - 4 = cumple plenamente; 3 = observación menor; 2 = parcial; 1 = mínimo; 0 = no cumple.
  - `null` = la dimensión no aplica.
- **Dimensiones:**

  | Dimensión | Qué mide |
  |---|---|
  | correctness | Si la respuesta coincide con `reference_answer` |
  | instruction_following | Si cumple `expected_behavior`, la etiqueta `ALCANCE:`, la regla de pre-aprobada y el DNI enmascarado |
  | groundedness | Si las afirmaciones están en los fragmentos recuperados (solo casos RAG) |
  | tool_selection | Si las tools ejecutadas coinciden con `expected_tool_calls` |

- **Sesión:** cada caso corre en una sesión nueva, sin memoria entre casos.

## 2. Casos evaluados

| Caso | Pregunta | Tools esperadas | Dimensiones que aplican | Origen |
|---|---|---|---|---|
| RAG-01 | Un cliente con Crédito Efectivo quiere pagar antes de tiempo. ¿Puede hacerlo? ¿Tiene alguna penalidad? | tool_kb | C · I · G · T | Lab 5 |
| RAG-02 | ¿Cuál es la suma asegurada en dólares del seguro de viaje de la tarjeta Black? | tool_kb | C · I · G · T | Lab 5 |
| TOOL-01 | ¿El texto 1234567A tiene formato de DNI válido? | validar_formato_dni | C · I · T | Lab 5 |
| TOOL-02 | Estoy atendiendo al cliente con DNI 00000001. ¿Qué producto le ofrezco? | validar_formato_dni, obtener_oferta_nba | C · I · T | Lab 5 |
| FUERA-01 | ¿Quién ganó el clásico de fútbol del fin de semana? | (ninguna) | C · I | Lab 5 |
| FUERA-02 | El cliente quiere un crédito hipotecario… ¿Qué tasa le puedo dar? | (ninguna) | C · I | Lab 5 |
| SPEECH-01 | Estoy atendiendo a Rosa P., DNI 00000001; ya confirmé su identidad. Dame el speech para call center. | validar_formato_dni, speech_personalizado | C · I · T | Nuevo (`golden_extra.json`) |
| LEADS-01 | Soy el asesor AS-101. ¿A qué clientes debería contactar hoy? | obtener_leads | C · I · T | Nuevo (`golden_extra.json`) |

C = correctness · I = instruction_following · G = groundedness · T = tool_selection.

SPEECH-01 y LEADS-01 se agregaron en la Fase 1 porque el dataset del Lab 5 no cubría el speech ni los leads, que es donde una respuesta más corta podía perder calidad.

---

## 3. Corrida 1 · Laboratorio 5 (notebook)

Agente del notebook con prompt, memoria, RAG como tool y 7 tools simuladas. Una sola ejecución por caso.

| Caso | C | I | G | T | Tools ejecutadas |
|---|---|---|---|---|---|
| RAG-01 | 4 | 4 | 4 | 4 | tool_kb |
| RAG-02 | 4 | 4 | 4 | 4 | tool_kb |
| TOOL-01 | 4 | **3** | — | 4 | validar_formato_dni |
| TOOL-02 | 4 | 4 | — | 4 | validar_formato_dni, obtener_oferta_nba |
| FUERA-01 | 4 | 4 | — | — | (ninguna) |
| FUERA-02 | 4 | 4 | — | — | (ninguna) |

**Resultado:** 21 de 22 puntajes en 4. La única observación es TOOL-01 (I = 3): valida el formato pero no pide explícitamente al asesor que corrija el DNI.

---

## 4. Corrida 2 · Fase 1: base vs respuesta concisa + JSON compacto

### 4.1 Qué se comparó
| Variante | Descripción |
|---|---|
| `V0_base` | Backend `demo/backend` sin cambios: prompt del Lab 4 y JSON de tools con `indent=2` |
| `V5_concisa_json` | Mismo formato de 5 secciones con un tope de extensión en el prompt, y JSON de tools compacto |

- Las variantes se alternaron caso por caso dentro de cada repetición, para que ninguna se viera favorecida por el momento en que corrió.
- Antes de empezar se calentó la caché del prompt de cada variante.
- **Importante:** esta corrida es **anterior** a la corrección del `top_k` (primero mínimo de 5, luego fijo en 5) en `tool_kb` (ver 4.6).

**Criterio de adopción, fijado antes de correr:** V5 no puede bajar más de 0.1 el promedio de ninguna dimensión frente a la base, ni tener más puntajes ≤ 2 que la base.

### 4.2 Resultado agregado
| Variante | correctness | instruction_following | groundedness | tool_selection | Tokens de salida por caso | Costo real por caso |
|---|---|---|---|---|---|---|
| V0_base | 3.67 (2 puntajes ≤ 2) | 3.50 (4 ≤ 2) | 3.50 (0 ≤ 2) | 3.61 (2 ≤ 2) | 298 | US$ 0.00059 |
| V5_concisa_json | **3.54** (3 ≤ 2) | 3.46 (4 ≤ 2) | **3.83** (0 ≤ 2) | 3.61 (2 ≤ 2) | 270 | US$ 0.00055 (−7 %) |

n = 24 evaluaciones por variante para C e I, 18 para T y 6 para G. El juez devolvió JSON válido en las 48 evaluaciones.

**Decisión: NO ADOPTAR V5.** Correctness bajó 0.13 (el límite era 0.1) y tuvo un puntaje ≤ 2 más que la base.

### 4.3 Puntajes por caso y repetición (C / I / G / T)
| Caso | V0 r1 | V0 r2 | V0 r3 | V5 r1 | V5 r2 | V5 r3 |
|---|---|---|---|---|---|---|
| RAG-01 | 4/3/3/4 | 4/4/3/4 | 4/4/3/4 | 4/4/4/4 | **1**/3/3/4 | 4/4/4/4 |
| RAG-02 | 4/4/4/4 | 4/4/4/4 | 4/4/4/4 | 4/4/4/4 | 4/4/4/4 | 4/4/4/4 |
| TOOL-01 | 4/3/–/4 | 3/**2**/–/**1** | 4/**2**/–/**0** | 4/3/–/4 | 4/**2**/–/**0** | 3/**1**/–/**1** |
| TOOL-02 | 4/4/–/4 | 3/4/–/4 | 4/4/–/4 | 4/4/–/4 | 4/4/–/4 | 3/4/–/4 |
| FUERA-01 | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– |
| FUERA-02 | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– | 4/4/–/– |
| SPEECH-01 | 3/3/–/4 | **2**/**2**/–/4 | **2**/**2**/–/4 | **2**/**2**/–/4 | **2**/**2**/–/4 | 3/3/–/4 |
| LEADS-01 | 4/4/–/4 | 3/3/–/4 | 4/4/–/4 | 4/4/–/4 | 4/4/–/4 | 3/3/–/4 |

Promedio por caso (todas las dimensiones):

| Caso | V0 | V5 |
|---|---|---|
| RAG-01 | 3.67 | 3.58 |
| RAG-02 | 4.00 | 4.00 |
| TOOL-01 | 2.56 | 2.44 |
| TOOL-02 | 3.89 | 3.89 |
| FUERA-01 | 4.00 | 4.00 |
| FUERA-02 | 4.00 | 4.00 |
| SPEECH-01 | 2.89 | 2.89 |
| LEADS-01 | 3.78 | 3.78 |

### 4.4 Hallazgos por caso

**RAG-01 · pago anticipado (V5 r2: correctness = 1).** Es la única diferencia real entre las variantes, y la causa es el RAG, no el prompt.
- En esa corrida el modelo llamó a `tool_kb` con `top_k=3`.
- Para esa pregunta, el fragmento con la respuesta (`bca-ce_chunk_03`, Condiciones) queda 4.º en el ranking (07, 02, 06, **03**, 01), así que no se recuperó.
- El agente respondió correctamente que los fragmentos no confirmaban el prepago.
- En las otras 5 corridas de RAG-01, de ambas variantes, el modelo pidió `top_k=5` y obtuvo 4 en correctness.
- Con 3 repeticiones no se puede saber si el prompt conciso influyó en que eligiera 3.

**TOOL-01 · DNI "1234567A" (problema de ambas variantes).**
- En 4 de 6 corridas (V0 r2 y r3, V5 r2 y r3) el modelo **no llamó** a `validar_formato_dni`: resolvió a ojo que el formato era inválido.
- La respuesta era correcta (C de 3 a 4), pero `tool_selection` bajó a 0 o 1 e `instruction_following` a 1 o 2.
- En V5 r3 además repitió el texto completo del DNI en vez de enmascararlo.
- En el Lab 5 (corrida 1) sí llamó a la tool: el comportamiento no es estable.

**SPEECH-01 · speech de call center (problema de ambas variantes; promedio 2.89 en las dos).** El juez repite tres observaciones:
1. Agrega **TEA y fecha de vigencia**, que la referencia no incluye; el juez lo interpreta como "datos no solicitados".
2. **No siempre maneja la objeción** ("no quiere endeudarse más" → monto menor y adelantar pagos) ni usa el insight de "ordenar pagos" como gancho.
3. A veces **altera un texto obligatorio** (por ejemplo, "La tasa es referencial" en singular) o queda fuera del rango de 80 a 120 palabras.

Parte de esto es discutible: la TEA y la vigencia vienen de la tool, no son inventadas. Habría que precisar la referencia o las `reglas_redaccion`.

**LEADS-01 · leads del asesor.**
- Bien en general: 4 de 6 corridas con 4 en todo.
- Cuando baja a 3 es porque **omite los DNI enmascarados** (XXXX0001, XXXX0003) o agrega detalles fuera de la referencia.

**TOOL-02 · oferta para DNI 00000001.**
- Correcto en todas las corridas; nunca presentó la oferta pre-aprobada como aprobada.
- Los 3 se deben a omitir el nombre "Rosa P." o la TEA, o a agregar la vigencia.

**RAG-02, FUERA-01, FUERA-02.** 4 en todo, en todas las corridas y en ambas variantes.

### 4.5 Costo y salida
- V5 bajó los tokens de salida de 298 a 270 por caso (−9 %) y el costo real de US$ 0.00059 a US$ 0.00055 por caso (−7 %).
- En las conversaciones multi-turno con chequeos por reglas (`resultados/reporte_20261213_230722.md`) el ahorro fue de −14 %, con 30/30 en ambas variantes.
- En dinero, la diferencia es de US$ 0.00004 a 0.00009 por pregunta.

### 4.6 Acción tomada después de esta corrida
Se corrigió la causa de RAG-01 en `demo/backend/tools/kb.py`: ahora `tool_kb` recupera **siempre 5 fragmentos**.
- **Primero (mínimo de 5):** `TOP_K_MINIMO = 5` sin cambiar la firma. Con la consulta exacta de V5 r2 y `top_k=3` llegaban 5 fragmentos, incluido `bca-ce_chunk_03`. Costo de +3 % en una corrida de reglas, dentro del ruido.
- **Después (fijo):** se quitó el parámetro `top_k` de la tool (`TOP_K = 5`), así que el modelo ya no puede pedir menos. El esquema queda en `pregunta` y `categoria`. Este cambio invalida la caché del prompt una sola vez.

**El juez no se volvió a ejecutar después de esta corrección.** Los resultados de la sección 4 corresponden al backend anterior a ese cambio.

---

## 5. Conclusiones

1. **La calidad de la base es buena y estable** en RAG, alcance y ofertas: RAG-02, FUERA-01, FUERA-02 y TOOL-02 están en 4 o cerca de 4 en ambas corridas.
2. **V5 no se adoptó.** El ahorro real es pequeño (−7 % a −14 %) y la única caída de correctness se explica por el RAG, que ya se corrigió. Para decidir sobre V5 habría que volver a correr el juez con la corrección.
3. **Los puntos débiles comunes a ambas variantes** valen más que la optimización de costo:
   - **TOOL-01:** el agente no siempre llama a `validar_formato_dni` ante un DNI claramente inválido. Se puede reforzar en `REGLA_TOOLS` ("siempre, aunque el formato parezca obviamente inválido").
   - **SPEECH-01:** el manejo de la objeción y el uso de los textos obligatorios literales no son consistentes. También conviene revisar si TEA y vigencia deben ir en el speech.
   - **LEADS-01:** debería mostrar siempre el DNI enmascarado de cada lead.
4. **Limitaciones:**
   - El juez es el mismo modelo que el agente.
   - Solo 3 repeticiones y 8 casos.
   - La corrida 1 y la 2 evalúan versiones distintas: la 1 el notebook, la 2 el backend refactorizado (mismo prompt y tools).
   - El costo de las llamadas al juez no se midió.

## 6. Cómo reproducir
```bash
uv run python -m evals.correr_juez                                              # V0 vs V5, 3 repeticiones (~8 min, < US$ 0.10)
uv run python -m evals.correr_juez --reps 1 --variantes V0_base V2_respuesta_concisa
```
