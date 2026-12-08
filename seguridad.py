"""Quién intenta hablar con Miraru desde otras webs (v2.18.13).

Miraru es un servidor en tu PC. Cualquier web que visites podría intentar
mandarle órdenes («borra este anime», «cambia esto») a 127.0.0.1: el
navegador las envía aunque luego no deje leer la respuesta. Antes solo se
apoyaba en que las rutas peligrosas usan JSON (que exige permiso CORS); ahora
se corta en la puerta: lo que cambia cosas (POST, PUT, PATCH, DELETE) solo
se acepta desde la propia Miraru, la extensión o la app del móvil. Lo que se
bloquea se apunta y se enseña en el panel de Avisos.
"""
from __future__ import annotations

import re
import threading
import time
from urllib.parse import urlsplit

PERMITIDOS = re.compile(
    r"^(https?://(127\.0\.0\.1|localhost|miraru\.localhost|\[::1\]"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?"
    r"|capacitor://localhost|ionic://localhost"
    r"|(chrome|moz|safari-web)-extension://[a-z0-9\-]+)$", re.I)
METODOS_QUE_CAMBIAN = {"POST", "PUT", "PATCH", "DELETE"}
_MAX = 30

_bloqueados: list[dict] = []
_cerrojo = threading.Lock()


def permitido(origen: str | None, host: str = "") -> bool:
    """¿Puede este Origin cambiar cosas? Sin Origin (programas, la propia app
    en algunos navegadores) sí: lo que manda las peticiones peligrosas desde
    otra web es siempre un navegador, y el navegador siempre pone Origin."""
    if not origen:
        return True
    origen = origen.strip()
    if origen == "null":
        return False
    if PERMITIDOS.match(origen):
        return True
    try:
        return bool(host) and urlsplit(origen).netloc.lower() == host.lower()
    except ValueError:
        return False


def registrar(origen: str, ruta: str, metodo: str) -> dict:
    """Apunta un intento bloqueado. Devuelve {nuevo: True} si esa web no se había visto."""
    sitio = (urlsplit(origen).netloc or origen)[:120]
    with _cerrojo:
        nuevo = not any(b["sitio"] == sitio for b in _bloqueados)
        _bloqueados.append({"sitio": sitio, "ruta": ruta[:120], "metodo": metodo, "ts": int(time.time())})
        del _bloqueados[:-_MAX]
    return {"nuevo": nuevo, "sitio": sitio}


def resumen() -> dict:
    """Lo que enseña el panel: por web, cuántas veces y la última."""
    with _cerrojo:
        lista = list(_bloqueados)
    por: dict[str, dict] = {}
    for b in lista:
        p = por.setdefault(b["sitio"], {"sitio": b["sitio"], "veces": 0, "ultimo": 0, "ruta": b["ruta"]})
        p["veces"] += 1
        if b["ts"] >= p["ultimo"]:
            p["ultimo"], p["ruta"] = b["ts"], b["ruta"]
    return {"bloqueados": sorted(por.values(), key=lambda x: -x["ultimo"])}


def limpiar() -> None:
    with _cerrojo:
        _bloqueados.clear()
