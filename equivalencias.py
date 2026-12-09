"""Equivalencias TMDB → AniList (v2.18.22).

Para saber qué anime de AniList es una serie de Netflix había que buscarla en
AniList, y AniList solo deja 30 consultas por minuto: un historial con 30 o 40
anime tardaba minutos solo en eso. Hay una lista pública y abierta que une los
IDs de las bases de datos de anime (la de Fribb, en GitHub, ~40 000 entradas,
~6 MB): con el ID de TMDB de la serie da los IDs de AniList de cada temporada.
Así, los anime de un historial entero se piden a AniList de 50 en 50 por ID
(`id_in`), que cuesta un punto por petición en vez de uno por título.

Se descarga una vez y se guarda reducida en la carpeta de datos (~300 KB); se
renueva cada 30 días. Si no se puede descargar, todo sigue funcionando como
antes (buscando en AniList).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger("miraru.equivalencias")

URL = "https://raw.githubusercontent.com/Fribb/anime-lists/master/anime-list-mini.json"
_CADUCA = 30 * 86400
_lock = threading.Lock()
_mapa: Optional[dict] = None
_cargado_de: str = ""


def _ruta() -> Path:
    base = Path(os.environ.get("ANIME_APP_DIR", Path(__file__).parent))
    return base / "equivalencias_anime.json"


def _reducir(lista: list) -> dict:
    """{"tv": {tmdb_id: [[anilist_id, temporada_tmdb], ...]}, "movie": {tmdb_id: [anilist_id, ...]}}"""
    tv: dict = {}
    peli: dict = {}
    for e in lista or []:
        if not isinstance(e, dict):
            continue
        aid = e.get("anilist_id")
        ids = e.get("themoviedb_id")
        if not aid or not isinstance(ids, dict):
            continue
        temp = (e.get("season") or {}).get("tmdb") if isinstance(e.get("season"), dict) else None
        # La lista de Fribb trae a veces un número y a veces una lista ({"movie": [129]}).
        for t in (ids.get("tv") if isinstance(ids.get("tv"), list) else [ids.get("tv")]):
            if isinstance(t, int) and t:
                tv.setdefault(str(t), []).append([int(aid), int(temp) if isinstance(temp, int) else None])
        for t in (ids.get("movie") if isinstance(ids.get("movie"), list) else [ids.get("movie")]):
            if isinstance(t, int) and t:
                peli.setdefault(str(t), []).append(int(aid))
    return {"tv": tv, "movie": peli}


def cargar(descargar: bool = True, timeout: float = 20) -> dict:
    """El mapa (descargándolo si hace falta). {} si no hay manera."""
    global _mapa, _cargado_de
    with _lock:
        if _mapa is not None and _cargado_de == URL:
            return _mapa
        ruta = _ruta()
        datos = None
        try:
            if ruta.exists() and time.time() - ruta.stat().st_mtime < _CADUCA:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            datos = None
        if datos is None and descargar:
            try:
                from scrapers import net
                r = net.make_session(total=1).get(URL, timeout=timeout)
                r.raise_for_status()
                datos = _reducir(r.json())
                try:
                    ruta.write_text(json.dumps(datos, separators=(",", ":")), encoding="utf-8")
                except OSError:
                    pass
            except Exception as e:  # noqa: BLE001 — sin lista se busca en AniList, como antes
                log.warning("Equivalencias: no se pudieron descargar: %s", e)
                try:                   # una copia vieja sigue valiendo
                    datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None
                except (OSError, ValueError):
                    datos = None
        _mapa = datos if isinstance(datos, dict) else {}
        _cargado_de = URL
        return _mapa


def olvidar() -> None:
    """Para los tests: la próxima llamada vuelve a leer/descargar."""
    global _mapa
    with _lock:
        _mapa = None


def anilist_de(tmdb_id: int, tipo: str, mapa: Optional[dict] = None) -> list[tuple[int, Optional[int]]]:
    """[(anilist_id, temporada_tmdb)] de una serie o película de TMDB."""
    m = cargar() if mapa is None else mapa
    if tipo == "pelicula":
        return [(int(a), None) for a in (m.get("movie") or {}).get(str(int(tmdb_id)), [])]
    return [(int(a), t) for a, t in (m.get("tv") or {}).get(str(int(tmdb_id)), [])]
