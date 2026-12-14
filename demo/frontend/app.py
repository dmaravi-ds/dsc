"""Front del Copiloto BancAnalytics (Streamlit).

Levantar (con el backend ya corriendo en http://localhost:8000):
    cd demo/frontend
    uv run streamlit run app.py

Sesiones: cada login empieza sin sesiones; cada cliente abierto pide la suya al backend
(uuid4 generado allí, una por asesor y cliente). El logout las borra todas, así que el
siguiente login genera session_id nuevos.
"""
from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

import api
from marca import CSS, cabecera
from vistas import atencion, login

st.set_page_config(page_title="Copiloto BancAnalytics", page_icon="📊", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)
# La página está en español: evita que el navegador ofrezca traducirla (cambiaba montos y términos)
components.html("<script>const d = window.parent.document.documentElement;"
                "d.lang = 'es'; d.setAttribute('translate', 'no');</script>", height=0)


def ingresar(asesor: dict) -> None:
    # Login nuevo = estado limpio: ninguna sesión ni cliente de un ingreso anterior
    for clave in ("clientes", "dni_actual"):
        st.session_state.pop(clave, None)
    st.session_state["asesor"] = asesor
    st.rerun()


def salir() -> None:
    asesor = st.session_state["asesor"]
    try:
        api.cerrar_sesiones(asesor["cod_asesor"])  # borra la memoria de todos sus clientes en el backend
    except api.ApiError as err:
        st.session_state["aviso_login"] = f"Se cerró tu ingreso, pero no se pudieron borrar las sesiones: {err.mensaje}"
    for clave in ("asesor", "clientes", "dni_actual"):
        st.session_state.pop(clave, None)


asesor = st.session_state.get("asesor")
if asesor is None:
    if aviso := st.session_state.pop("aviso_login", None):
        st.warning(aviso)
    login.mostrar(ingresar)
else:
    cab, boton = st.columns([8, 1], vertical_alignment="center")
    cab.markdown(cabecera(asesor), unsafe_allow_html=True)
    boton.button("Cerrar sesión", on_click=salir, use_container_width=True)
    st.write("")
    atencion.mostrar()
