"""Pantalla de login (artboard Login del canvas)."""
from __future__ import annotations

import time

import streamlit as st

from auth import autenticar
from marca import KURI, LOGO

MAX_INTENTOS = 5
BLOQUEO_SEG = 60


def mostrar(al_ingresar) -> None:
    izquierda, derecha = st.columns([1.05, 1], gap="large")
    with izquierda:
        st.markdown(
            f'<div class="ba-login-panel"><div style="display:flex;align-items:center;gap:10px">{LOGO.format(t=36)}'
            '<span style="font-family:Space Grotesk,Arial,sans-serif;font-size:24px;font-weight:700">BancAnalytics</span></div>'
            f'<div style="margin-top:36px">{KURI.format(t=240, trazo="#F7F6F2")}</div>'
            '<h1>Hola, soy Kuri.</h1><p>Te ayudo a preparar cada atención: la mejor oferta del cliente, '
            'un speech listo y respuestas al toque.</p></div>', unsafe_allow_html=True)

    with derecha:
        st.markdown("<div style='height:70px'></div>", unsafe_allow_html=True)
        st.markdown("## Ingresa al copiloto")
        st.caption("Usa tu usuario de asesor. Datos 100 % ficticios.")

        bloqueado_hasta = st.session_state.get("bloqueado_hasta", 0)
        if time.time() < bloqueado_hasta:
            st.error(f"Demasiados intentos. Espera {int(bloqueado_hasta - time.time())} s.")
            return

        with st.form("login", clear_on_submit=False):
            usuario = st.text_input("Usuario", placeholder="usuario")
            contrasena = st.text_input("Contraseña", type="password")
            enviar = st.form_submit_button("Ingresar", type="primary", use_container_width=True)
        st.button("Ingresar con Microsoft Entra ID · piloto", disabled=True, use_container_width=True,
                  help="En el piloto el login será con la identidad corporativa (Entra ID).")

        if enviar:
            asesor = autenticar(usuario, contrasena)
            if asesor is None:
                intentos = st.session_state.get("intentos", 0) + 1
                st.session_state["intentos"] = intentos
                if intentos >= MAX_INTENTOS:
                    st.session_state["bloqueado_hasta"] = time.time() + BLOQUEO_SEG
                    st.session_state["intentos"] = 0
                st.error("Usuario o contraseña incorrectos.")
            else:
                st.session_state["intentos"] = 0
                al_ingresar(asesor)
