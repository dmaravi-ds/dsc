"""Marca aprobada (canvas "Front base v1"): paleta, logo, Kuri y estilos comunes."""
from __future__ import annotations

import html

AZUL, TURQUESA, ORO, MARFIL, PIZARRA, CORAL, VERDE = (
    "#1B2A4A", "#0F8B8D", "#E8A33D", "#F7F6F2", "#5B6475", "#D9534F", "#2E8B57")

LOGO = ('<svg width="{t}" height="{t}" viewBox="0 0 36 36" aria-hidden="true">'
        '<rect x="4" y="20" width="6" height="12" rx="2" fill="#0F8B8D"/>'
        '<rect x="15" y="12" width="6" height="20" rx="2" fill="#2FB3B5"/>'
        '<rect x="26" y="4" width="6" height="28" rx="2" fill="#E8A33D"/></svg>')

KURI = ('<svg width="{t}" viewBox="0 0 220 190" role="img" aria-label="Kuri, colibrí turquesa con alas doradas">'
        '<path d="M78 112 Q40 40 110 52 Q104 86 96 112 Z" fill="#E8A33D"/>'
        '<path d="M88 116 Q52 70 98 74 Q98 96 96 116 Z" fill="#F2C06D"/>'
        '<ellipse cx="104" cy="124" rx="44" ry="30" fill="#0F8B8D"/>'
        '<ellipse cx="108" cy="132" rx="26" ry="16" fill="#2FB3B5"/>'
        '<circle cx="144" cy="98" r="24" fill="#0F8B8D"/><circle cx="152" cy="92" r="6" fill="#FFFFFF"/>'
        '<circle cx="154" cy="92" r="3" fill="#1B2A4A"/>'
        '<path d="M166 100 L212 90" stroke="{trazo}" stroke-width="5" stroke-linecap="round"/>'
        '<path d="M64 132 L22 156 L56 150 L40 172 Z" fill="{trazo}"/></svg>')

KURI_ICONO = ('<svg width="{t}" height="{t}" viewBox="0 0 64 64" aria-hidden="true">'
              '<ellipse cx="30" cy="36" rx="14" ry="10" fill="#0F8B8D"/><circle cx="42" cy="28" r="8" fill="#0F8B8D"/>'
              '<path d="M49 27 L62 24" stroke="#1B2A4A" stroke-width="3" stroke-linecap="round"/>'
              '<circle cx="44" cy="26" r="2" fill="#F7F6F2"/><path d="M26 30 Q18 10 34 14 Q32 24 30 30 Z" fill="#E8A33D"/>'
              '<path d="M17 38 L6 44 L16 44 Z" fill="#1B2A4A"/></svg>')

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap');
html, body, p, li, label, input, textarea, .stMarkdown {{ font-family: 'Inter', Arial, sans-serif; }}
h1, h2, h3, .ba-titulo {{ font-family: 'Space Grotesk', Arial, sans-serif !important; color: {AZUL}; }}
.block-container {{ padding-top: 1.2rem; max-width: 1360px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.ba-cabecera {{ background: {AZUL}; color: {MARFIL}; border-radius: 14px; padding: 14px 22px;
  display: flex; align-items: center; gap: 12px; }}
.ba-cabecera .marca {{ font-family: 'Space Grotesk', Arial, sans-serif; font-size: 22px; font-weight: 700; }}
.ba-cabecera .sub {{ color: #B9C3D6; font-size: 13px; }}
.ba-cabecera .asesor {{ margin-left: auto; text-align: right; font-size: 13px; color: #DCE3EE; }}
.ba-cabecera .asesor b {{ color: {MARFIL}; font-size: 15px; }}
.ba-tarjeta {{ background: #FFFFFF; border: 1px solid #E3E1DA; border-radius: 14px; padding: 16px 20px; }}
.ba-cliente {{ font-family: 'Space Grotesk', Arial, sans-serif; font-size: 26px; font-weight: 700; color: {AZUL}; margin: 0; }}
.ba-meta {{ color: {PIZARRA}; font-size: 14px; }}
.ba-alerta {{ background: #FBECEB; border: 1px solid #F0C4C2; color: #8E2B28; border-radius: 10px;
  padding: 8px 12px; font-size: 14px; margin-top: 8px; }}
.ba-chip {{ display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: 12px; font-weight: 600; }}
.ba-chip.pre {{ background: #FDF1DD; color: #7A4F0B; border: 1px solid {ORO}; }}
.ba-chip.apr {{ background: #E3F3EA; color: #1D5E3A; border: 1px solid {VERDE}; }}
.ba-dl {{ display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; font-size: 14px; }}
.ba-dl dt {{ color: {PIZARRA}; }} .ba-dl dd {{ margin: 0; font-weight: 600; color: {AZUL}; }}
.ba-cifra {{ font-family: 'Space Grotesk', Arial, sans-serif; font-size: 28px; font-weight: 700; color: {AZUL}; }}
.ba-cifra small {{ font-size: 14px; color: {PIZARRA}; font-weight: 500; }}
.ba-obligatorio {{ background: #FDF6E9; border-left: 4px solid {ORO}; padding: 8px 12px; font-size: 13px;
  color: {AZUL}; border-radius: 6px; }}
.ba-pie {{ color: {PIZARRA}; font-size: 12px; }}
.ba-login-panel {{ background: {AZUL}; border-radius: 18px; padding: 40px 36px; color: {MARFIL}; min-height: 520px; }}
.ba-login-panel h1 {{ color: {MARFIL} !important; font-size: 34px; margin: 18px 0 8px; }}
.ba-login-panel p {{ color: #C9D2E3; font-size: 16px; line-height: 1.5; }}
div[data-testid="stChatMessage"] {{ background: #FFFFFF; border: 1px solid #E3E1DA; border-radius: 12px; }}
</style>
"""


def e(texto) -> str:
    """Escapa texto que viene de la API antes de insertarlo en HTML."""
    return html.escape("" if texto is None else str(texto))


def cabecera(asesor: dict) -> str:
    canal = "Call center" if asesor["canal"] == "call_center" else "Agencia"
    return (f'<div class="ba-cabecera">{LOGO.format(t=34)}<span class="marca">BancAnalytics</span>'
            f'<span class="sub">· Copiloto comercial</span>'
            f'<div class="asesor"><b>{e(asesor["nombre"])}</b><br>{e(asesor["cod_asesor"])} · {canal}</div></div>')
