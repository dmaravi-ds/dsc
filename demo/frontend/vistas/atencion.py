"""Pantalla de atención (artboard Main del canvas).

- La pantalla sale de GET /clientes/{dni}/resumen (sin LLM): cliente, hasta 2 ofertas, alertas.
- Cada cliente abierto tiene SU sesión (POST /sesiones {cod_asesor, dni}); volver a él la reutiliza.
- El speech (solo oferta principal) y las preguntas van por POST /chat con mensaje + session_id + cod_asesor.
"""
from __future__ import annotations

import re

import streamlit as st

import api
from marca import KURI_ICONO, e

CANALES = {"call_center": "call center", "agencia": "agencia"}
GESTIONES = ("Interesado", "No interesado", "Volver a llamar")


# ----------------------------------------------------------------------------- estado
def _clientes() -> dict:
    return st.session_state.setdefault("clientes", {})


def _actual() -> dict | None:
    return _clientes().get(st.session_state.get("dni_actual"))


def abrir_cliente(dni: str) -> None:
    """Pinta al cliente y obtiene su sesión. Si ya se abrió en este login, reutiliza lo que hay."""
    dni = (dni or "").strip()
    asesor = st.session_state["asesor"]
    if dni in _clientes():
        st.session_state["dni_actual"] = dni
        return
    try:
        with st.spinner("Buscando al cliente…"):
            resumen = api.resumen_cliente(dni)
            session_id = api.abrir_sesion(asesor["cod_asesor"], dni)
    except api.ApiError as err:
        st.session_state["aviso"] = ("No encontramos ese DNI en la base ficticia." if err.status == 404
                                     else err.mensaje)
        return
    _clientes()[dni] = {"resumen": resumen, "session_id": session_id, "chat": [], "speech": None,
                        "sel": 0, "gestion": None, "feedback": None}
    st.session_state["dni_actual"] = dni


def _preguntar(cli: dict, dni: str, mensaje: str) -> dict | None:
    """Un turno por /chat. Si la sesión ya no existe en el backend (404), pide otra y reintenta una vez."""
    asesor = st.session_state["asesor"]
    for intento in range(2):
        try:
            return api.chat(mensaje, cli["session_id"], asesor["cod_asesor"])
        except api.ApiError as err:
            if err.status == 404 and intento == 0:
                cli["session_id"] = api.abrir_sesion(asesor["cod_asesor"], dni)
                continue
            st.error("Esta sesión pertenece a otro asesor." if err.status == 403 else err.mensaje)
            return None
    return None


def _contexto(dni: str) -> str:
    canal = CANALES[st.session_state["asesor"]["canal"]]
    return f"[Atención en curso: cliente con DNI {dni}, canal {canal}]"


_SECCION = re.compile(r"^\s*(\*\*)?\d+[\).]")  # inicio de la siguiente sección numerada: "4)", "**4.", ...


def extraer_speech(respuesta: str) -> str | None:
    """Del formato de 5 secciones del agente, solo el '3) Mensaje sugerido para el cliente'.
    Devuelve None si no lo encuentra (entonces se muestra la respuesta completa)."""
    lineas = respuesta.splitlines()
    for i, linea in enumerate(lineas):
        if "mensaje sugerido" not in linea.lower():
            continue
        resto = linea.split(":", 1)[1].replace("*", "").strip() if ":" in linea else ""
        bloque = [resto] if resto else []
        for siguiente in lineas[i + 1:]:
            if _SECCION.match(siguiente):
                break
            bloque.append(siguiente.strip().lstrip(">").strip())
        texto = "\n".join(bloque).strip()
        texto = re.sub(r"\n{2,}", "\n\n", texto)
        texto = re.sub(r"(?<!\n)\n(?!\n)", " ", texto)  # une las líneas cortadas del blockquote
        return texto or None
    return None


# ----------------------------------------------------------------------------- bloques de la pantalla
def _buscador() -> None:
    col_dni, col_recientes = st.columns([1, 2], vertical_alignment="bottom")
    with col_dni:
        with st.form("buscar", clear_on_submit=True, border=False):
            c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
            dni = c1.text_input("DNI del cliente", max_chars=8, placeholder="8 dígitos")
            if c2.form_submit_button("Nueva atención", type="primary", use_container_width=True):
                abrir_cliente(dni)
    with col_recientes:
        abiertos = list(_clientes().items())
        if abiertos:
            st.caption("Clientes atendidos en este ingreso")
            cols = st.columns(5)
            for i, (dni, cli) in enumerate(abiertos[-5:]):
                nombre = cli["resumen"]["cliente"]["nombre_trato"]
                actual = dni == st.session_state.get("dni_actual")
                cols[i].button(nombre, key=f"rec_{dni}", type="primary" if actual else "secondary",
                               use_container_width=True, on_click=abrir_cliente, args=(dni,))
    if aviso := st.session_state.pop("aviso", None):
        st.warning(aviso)


def _tarjeta_cliente(r: dict, cli: dict) -> None:
    c = r["cliente"]
    # Coral para reclamos y eventos; dorado para el recordatorio de pre-aprobada
    alertas = "".join(f'<div class="ba-obligatorio" style="margin-top:8px">{e(a)}</div>' if "pre-aprobada" in a
                      else f'<div class="ba-alerta">⚠ {e(a)}</div>' for a in r["alertas"])
    st.markdown(f'<div class="ba-tarjeta"><div class="ba-cliente">{e(c["nombre_trato"])}</div>'
                f'<span class="ba-meta">DNI {e(c["dni"])} · Sesión {e(cli["session_id"][:8])}…</span>{alertas}</div>',
                unsafe_allow_html=True)


def _etiqueta(o: dict) -> str:
    tipo = "PRE-APROBADA" if o["tipo_oferta"] == "pre-aprobada" else "APROBADA"
    return f"{o['producto']} {o['plan']}  ·  {tipo}  ·  {o['monto_o_linea']}"


def _selector_ofertas(ofertas: list[dict], cli: dict) -> None:
    cols = st.columns(len(ofertas))
    for i, o in enumerate(ofertas):
        if cols[i].button(_etiqueta(o), key=f"of_{i}", use_container_width=True,
                          type="primary" if cli["sel"] == i else "secondary"):
            cli["sel"] = i
            st.rerun()


def _panel_speech(dni: str, cli: dict, oferta: dict, es_principal: bool) -> None:
    st.markdown(f'<div style="display:flex;align-items:center;gap:8px">{KURI_ICONO.format(t=34)}'
                '<h3 style="margin:0">Speech</h3></div>', unsafe_allow_html=True)
    if not es_principal:
        st.info("El speech es solo para la oferta principal. Para esta oferta usa las características "
                "de la derecha o pregúntale a Kuri.")
        return
    if cli["speech"] is None:
        if st.button("Generar speech con Kuri", type="primary"):
            with st.spinner("Kuri está preparando tu speech…"):
                canal = CANALES[st.session_state["asesor"]["canal"]]
                res = _preguntar(cli, dni, f"Genera el speech personalizado para el cliente con DNI {dni} "
                                           f"por el canal {canal}.")
            if res:
                cli["speech"] = res
                st.rerun()
        st.caption(f"{oferta['producto']} {oferta['plan']}: speech de 80 a 120 palabras con los textos obligatorios.")
        return
    completa = cli["speech"]["respuesta"]
    texto = extraer_speech(completa) or completa
    with st.container(border=True):
        st.markdown(texto)
    with st.expander("Copiar texto"):
        st.code(texto, language=None, wrap_lines=True)  # el bloque trae su botón de copiar
    if texto != completa:
        with st.expander("Respuesta completa de Kuri"):
            st.markdown(completa)
    b1, b2, b3 = st.columns(3)
    if b1.button("Útil", use_container_width=True, type="primary" if cli["feedback"] == "util" else "secondary"):
        cli["feedback"] = "util"
        st.rerun()
    if b2.button("No útil", use_container_width=True,
                 type="primary" if cli["feedback"] == "no_util" else "secondary"):
        cli["feedback"] = "no_util"
        st.rerun()
    if b3.button("Regenerar", use_container_width=True):
        cli["speech"] = None
        st.rerun()
    _metricas(cli["speech"])


def _panel_caracteristicas(oferta: dict) -> None:
    st.markdown("### Características")
    chip = ('<span class="ba-chip pre">PRE-APROBADA · sujeta a validación</span>'
            if oferta["tipo_oferta"] == "pre-aprobada" else '<span class="ba-chip apr">APROBADA</span>')
    filas = [("TEA referencial", oferta.get("tea_referencial")), ("Plazo", f"{oferta['plazo_meses']} meses"
             if oferta.get("plazo_meses") else None), ("Cuota mensual ref.", oferta.get("cuota_mensual_referencial")),
             ("Vigente hasta", oferta.get("vigente_hasta")), ("Canal asignado", CANALES.get(oferta.get("canal_asignado"),
             oferta.get("canal_asignado"))), ("Campaña", oferta.get("campana")),
             ("Prob. de cierre (solo asesor)", oferta.get("prob_cierre_solo_asesor"))]
    dl = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in filas if v)
    beneficios = "".join(f"<li>{e(b)}</li>" for b in oferta.get("beneficios_clave", []))
    st.markdown(f'<div class="ba-tarjeta">{chip}<div class="ba-cifra" style="margin:10px 0 2px">'
                f'{e(oferta["monto_o_linea"])} <small>{e(oferta["producto"])} {e(oferta["plan"])}</small></div>'
                f'<dl class="ba-dl" style="margin-top:12px">{dl}</dl>'
                + (f'<p style="margin:14px 0 4px;font-weight:600">Beneficios</p><ul style="margin:0">{beneficios}</ul>'
                   if beneficios else "") + "</div>", unsafe_allow_html=True)
    for t in oferta.get("textos_obligatorios", []):
        st.markdown(f'<div class="ba-obligatorio" style="margin-top:8px">{e(t)}</div>', unsafe_allow_html=True)


def _historial(r: dict) -> None:
    rec, eve = r["reclamos"]["items"], r["eventos"]["items"]
    with st.expander(f"Reclamos ({len(rec)}) y eventos de los últimos 30 días ({len(eve)})"):
        if rec:
            st.dataframe([{k: x[k] for k in ("codigo_reclamo", "tipo", "fecha", "estado")} for x in rec],
                         hide_index=True, use_container_width=True)
        if eve:
            st.dataframe([{k: x[k] for k in ("tipo_evento", "descripcion", "fecha", "prioridad", "accion_sugerida")}
                          for x in eve], hide_index=True, use_container_width=True)
        if not rec and not eve:
            st.caption("Sin reclamos ni eventos recientes.")


def _gestion(cli: dict) -> None:
    st.markdown("**Resultado de la atención**")
    cols = st.columns(len(GESTIONES))
    for i, g in enumerate(GESTIONES):
        if cols[i].button(g, key=f"gest_{i}", use_container_width=True,
                          type="primary" if cli["gestion"] == g else "secondary"):
            cli["gestion"] = g
            st.rerun()
    st.caption("Demo: el resultado queda en pantalla; aún no se registra en el backend.")


def _metricas(res: dict) -> None:
    tools = ", ".join(res.get("tools") or []) or "ninguna"
    st.caption(f"Tools: {tools} · {res['duracion_ms'] / 1000:.1f} s · US$ {res['costo_usd']:.4f} "
               f"· Trace {(res.get('trace_id') or '—')[:12]}")


def _chat(dni: str, cli: dict) -> None:
    st.markdown(f'<div style="display:flex;align-items:center;gap:8px;margin-top:8px">{KURI_ICONO.format(t=30)}'
                '<h3 style="margin:0">Pregúntale a Kuri</h3></div>', unsafe_allow_html=True)
    for m in cli["chat"]:
        with st.chat_message(m["rol"]):
            st.markdown(m["texto"])
            if m.get("res"):
                _metricas(m["res"])
    pregunta = st.chat_input("Ej.: ¿Qué respondo si dice que la tasa es alta?")
    if pregunta:
        cli["chat"].append({"rol": "user", "texto": pregunta})
        with st.spinner("Kuri está pensando…"):
            res = _preguntar(cli, dni, f"{_contexto(dni)} {pregunta}")
        if res:
            cli["chat"].append({"rol": "assistant", "texto": res["respuesta"], "res": res})
        st.rerun()


# ----------------------------------------------------------------------------- pantalla
def mostrar() -> None:
    _buscador()
    cli = _actual()
    if cli is None:
        st.markdown('<div class="ba-tarjeta" style="text-align:center;padding:40px">'
                    f'{KURI_ICONO.format(t=64)}<h3>Empieza una atención</h3>'
                    '<p class="ba-meta">Ingresa el DNI del cliente y presiona “Nueva atención”.</p></div>',
                    unsafe_allow_html=True)
        return
    dni, r = st.session_state["dni_actual"], cli["resumen"]
    _tarjeta_cliente(r, cli)
    st.write("")

    ofertas = r["ofertas"]
    if not ofertas:
        st.info(r.get("mensaje_ofertas") or "El cliente no tiene ofertas vigentes.")
    else:
        cli["sel"] = min(cli["sel"], len(ofertas) - 1)
        _selector_ofertas(ofertas, cli)
        oferta = ofertas[cli["sel"]]
        izq, der = st.columns([1.15, 1], gap="large")
        with izq:
            _panel_speech(dni, cli, oferta, es_principal=cli["sel"] == 0)
        with der:
            _panel_caracteristicas(oferta)
        _gestion(cli)
    _historial(r)
    _chat(dni, cli)
    st.markdown(f'<p class="ba-pie">{e(r.get("aviso"))}</p>', unsafe_allow_html=True)
