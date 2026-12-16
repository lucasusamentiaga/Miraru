"""
routers/noticias.py — Feed agregado de noticias de anime (RSS).

Cachea 1 hora en memoria: las noticias no cambian cada minuto y así no se
castiga a los portales ni se bloquea al usuario.
"""
from __future__ import annotations

import asyncio
import threading
import time

from fastapi import APIRouter

import noticias as parser
from core import executor, log
from i18n import get_lang
from scrapers import net

router = APIRouter(prefix="/api/noticias", tags=["noticias"])

_TTL = 3600.0                      # 1 hora
_caches: dict = {}                 # (tipo, idioma) → {"ts", "data"}
_lock = threading.Lock()

_session = net.make_session({"User-Agent": "Miraru/2.7 (+https://github.com/lucasusamentiaga/Miraru)"})


def _descargar_todo(fuentes: list[dict] | None = None, limite_por_fuente: int = 8) -> list[dict]:
    """Bloqueante: se ejecuta en el executor. Una fuente caída no tumba al resto."""
    todas: list[dict] = []
    for f in (fuentes if fuentes is not None else parser.FUENTES):
        try:
            r = _session.get(f["url"], timeout=12)
            if r.status_code != 200:
                continue
            todas.extend(parser.parsear_feed(r.text, f["nombre"], limite_por_fuente))
        except Exception as e:
            log.warning("noticias %s: %s", f["id"], e)
    return parser.ordenar_por_fecha(todas)


@router.get("")
async def listar_noticias(refrescar: bool = False, tipo: str = "anime"):
    """Últimas noticias. tipo=anime (Kudasai, Crunchyroll, ANN) o tipo=media
    (v2.18.36: cine y series en el idioma de Miraru, para «Series y pelis»)."""
    tipo = "media" if tipo == "media" else "anime"
    lang = get_lang() if tipo == "media" else "-"
    fuentes = parser.fuentes(tipo, lang)
    nombres = [f["nombre"] for f in fuentes]
    clave = (tipo, lang)
    ahora = time.time()
    with _lock:
        c = _caches.setdefault(clave, {"ts": 0.0, "data": None})
        vigente = c["data"] is not None and (ahora - c["ts"]) < _TTL
        if vigente and not refrescar:
            return {"noticias": c["data"], "cacheado": True, "fuentes": nombres, "tipo": tipo}

    loop = asyncio.get_running_loop()
    datos = await loop.run_in_executor(executor, _descargar_todo, fuentes)

    with _lock:
        # Si todas las fuentes fallaron, conservamos lo último bueno que hubiera
        if datos or c["data"] is None:
            c["data"] = datos
            c["ts"] = ahora
        salida = c["data"]

    return {"noticias": salida, "cacheado": False, "fuentes": nombres, "tipo": tipo}
