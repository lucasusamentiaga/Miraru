"""
routers/media.py — Películas y series no-anime (TMDB).

Extraído de main.py para bajar el tamaño del monolito. No importa main.py:
la infraestructura compartida (executor) vive en core.py.
"""
from __future__ import annotations

import asyncio
import datetime
import time
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import database as db
from core import executor
from i18n import get_lang
from scrapers import tmdb as tmdb_scraper

router = APIRouter(prefix="/api/media", tags=["media"])


# ── Modelos ───────────────────────────────────────────────────────────────────

class MediaBuscarRequest(BaseModel):
    query: str


class MediaAddRequest(BaseModel):
    tmdb_id: int
    tipo: str = "pelicula"
    estado_usuario: str = "pendiente"      # v2.18.35: «Ya la he visto» → completado


class MediaUpdateRequest(BaseModel):
    estado_usuario:   Optional[str]   = None
    puntuacion:       Optional[float] = None
    episodios_vistos: Optional[int]   = None
    favorito:         Optional[int]   = None
    notas:            Optional[str]   = None
    rewatches:        Optional[int]   = None


class TmdbKeyRequest(BaseModel):
    api_key: str


# ── Helpers ───────────────────────────────────────────────────────────────────

def _tmdb_key() -> str:
    return db.get_config("tmdb_api_key") or ""


def _tmdb_lang() -> str:
    """Mapea el idioma de la app al código ISO de TMDB."""
    return {"es": "es-ES", "en": "en-US", "fr": "fr-FR", "de": "de-DE", "pt": "pt-BR"}.get(get_lang(), "es-ES")


# ── Endpoints ─────────────────────────────────────────────────────────────────
# OJO con el orden: las rutas literales (/tmdb-key, /stats, /tendencias) van
# ANTES que las paramétricas (/{media_id}) para que no las capturen.

# v2.18.38: calendario de Series y pelis (antes el enlace abría el de anime).
_CAL_CACHE: dict = {"clave": None, "ts": 0.0, "datos": None}
_CAL_TTL = 3 * 3600
_CAL_MAX = 60
_TERMINADA = {"Ended", "Canceled"}


def calendario_media(hoy: Optional[datetime.date] = None, proximo=None) -> dict:
    """Lo que sale en los próximos 7 días de lo que tienes en Series y pelis:
    el siguiente episodio de las series que ves (o tienes pendientes y siguen
    en emisión) y el estreno de las películas pendientes. TMDB solo da el día,
    no la hora."""
    import core
    hoy = hoy or datetime.date.today()
    proximo = proximo or tmdb_scraper.proximo
    key = _tmdb_key()
    if not key:
        return {"dias": {}, "total": 0, "sin_tmdb": True}
    elegidos = []
    for m in db.listar_media():
        if not int(m.get("tmdb_id") or 0):
            continue
        est = m.get("estado_usuario") or "pendiente"
        if m.get("tipo") == "serie":
            if est == "viendo" or (est == "pendiente" and (m.get("estado_media") or "") not in _TERMINADA):
                elegidos.append(m)
        elif est == "pendiente" and str(m.get("anio") or "0")[:4] >= str(hoy.year - 1):
            elegidos.append(m)
    elegidos.sort(key=lambda m: (m.get("estado_usuario") != "viendo", m.get("tipo") != "serie"))
    elegidos = elegidos[:_CAL_MAX]
    lang = _tmdb_lang()
    res = core.en_paralelo(lambda m: proximo(int(m["tmdb_id"]), m.get("tipo") or "pelicula", key, lang), elegidos, 8)
    dias: dict = {}
    fallos = 0
    fin = hoy + datetime.timedelta(days=7)
    for m, r in zip(elegidos, res, strict=True):
        if isinstance(r, Exception):
            fallos += 1
            continue
        if not r:
            continue
        try:
            f = datetime.date.fromisoformat(r["fecha"][:10])
        except ValueError:
            continue
        if not (hoy <= f <= fin):
            continue
        item = {"nombre": m.get("titulo") or "", "hora": "", "imagen": r.get("imagen") or m.get("imagen") or "",
                "tipo": m.get("tipo") or "pelicula", "id": m.get("id")}
        if m.get("tipo") == "serie":
            item.update(episodio=r.get("episodio") or "?", temporada=r.get("temporada") or 0,
                        total_eps=r.get("total") or "?")
        dias.setdefault(f.isoformat(), []).append(item)
    for v in dias.values():
        v.sort(key=lambda e: (e["tipo"] != "serie", e["nombre"].casefold()))
    out = {"dias": dict(sorted(dias.items())), "total": sum(len(v) for v in dias.values()),
           "series": sum(1 for m in elegidos if m.get("tipo") == "serie")}
    if fallos and not out["total"]:
        out["error"] = "No se pudo consultar"
    return out


@router.get("/calendario")
async def calendario_media_endpoint():
    lista = db.listar_media()
    clave = (get_lang(), tuple((m.get("id"), m.get("estado_usuario")) for m in lista))
    ahora = time.time()
    if _CAL_CACHE["clave"] == clave and ahora - _CAL_CACHE["ts"] < _CAL_TTL and _CAL_CACHE["datos"] is not None:
        return _CAL_CACHE["datos"]
    # En un hilo aparte (no en `executor`): dentro se reparte en `executor` y esperar
    # desde el mismo pool podría bloquearlo si está lleno.
    datos = await asyncio.to_thread(calendario_media)
    if not datos.get("error"):
        _CAL_CACHE.update(clave=clave, ts=ahora, datos=datos)
    return datos


@router.get("/tmdb-key")
async def get_tmdb_key():
    """Devuelve solo si hay clave configurada (no la clave en sí)."""
    return {"configured": bool(_tmdb_key())}


@router.post("/tmdb-key")
async def set_tmdb_key(req: TmdbKeyRequest):
    """Valida la clave contra TMDB antes de guardarla. Si es inválida, no la
    guarda y avisa — así el usuario detecta al momento si copió el campo erróneo
    (p.ej. el token de lectura largo en vez de la 'Clave de la API' corta)."""
    key = (req.api_key or "").strip()
    if not key:
        db.set_config("tmdb_api_key", "")
        return {"ok": True, "configured": False, "valid": False}
    loop = asyncio.get_running_loop()
    valid = await loop.run_in_executor(executor, tmdb_scraper.validar_key, key)
    if valid:
        db.set_config("tmdb_api_key", key)
    return {"ok": True, "configured": valid, "valid": valid}


@router.get("/stats")
async def media_stats():
    items = db.listar_media()
    pelis  = [m for m in items if m.get("tipo") == "pelicula"]
    series = [m for m in items if m.get("tipo") == "serie"]
    return {
        "total": len(items),
        "peliculas": len(pelis),
        "series": len(series),
        "completadas": len([m for m in items if m.get("estado_usuario") == "completado"]),
        "viendo": len([m for m in items if m.get("estado_usuario") == "viendo"]),
        "pendientes": len([m for m in items if m.get("estado_usuario") == "pendiente"]),
    }


@router.get("/tendencias")
async def tendencias_media():
    """v2.6: películas y series en tendencia esta semana (descubrimiento)."""
    key = _tmdb_key()
    if not key:
        return {"ok": False, "mensaje": "no_key"}
    loop = asyncio.get_running_loop()
    resultados = await loop.run_in_executor(executor, tmdb_scraper.tendencias, key, _tmdb_lang())
    if not resultados:
        return {"ok": False, "mensaje": "Sin tendencias"}
    return {"ok": True, "resultados": [r.__dict__ for r in resultados]}


def _region(lang: str) -> str:
    return {"es": "ES", "en": "US", "fr": "FR", "de": "DE", "pt": "BR"}.get((lang or "es")[:2], "ES")


@router.get("/novedades")
async def novedades_media():
    """v2.18.35: lo nuevo de series y pelis: en cines, próximos estrenos y series
    en emisión (sin anime: eso va en Anime)."""
    key = _tmdb_key()
    if not key:
        return {"ok": False, "mensaje": "no_key"}
    lang = _tmdb_lang()
    reg = _region(lang)
    loop = asyncio.get_running_loop()
    tareas = [loop.run_in_executor(executor, lambda r=r, t=t, x=x: tmdb_scraper.lista(r, key, t, lang, 20, **x))
              for r, t, x in (("/movie/now_playing", "movie", {"region": reg, "min_votos": 20, "paginas": 2}),
                              ("/movie/upcoming", "movie", {"region": reg, "paginas": 2}),
                              ("/tv/on_the_air", "tv", {"min_votos": 150, "paginas": 4}))]
    cine, proximo, series = await asyncio.gather(*tareas)
    ya = _ya_lo_tengo()

    def limpiar(xs):
        return [dict(x.__dict__, tengo=ya(x)) for x in xs if not tmdb_scraper.es_animacion_japonesa(x)]
    return {"ok": True, "secciones": [
        {"id": "cine", "titulo": "En cines ahora", "items": limpiar(cine)},
        {"id": "series", "titulo": "Series con episodios nuevos", "items": limpiar(series)},
        {"id": "proximo", "titulo": "Próximos estrenos", "items": limpiar(proximo)},
    ]}


def _ya_lo_tengo():
    """v2.18.41: ¿esta serie o película ya está en tu colección o en tu lista de
    anime? Por ID de TMDB, por título (el traducido o el original) y por la
    lista de equivalencias TMDB → AniList (Cyberpunk: Edgerunners estaba en tu
    anime y se recomendaba en Series y pelis)."""
    media = db.listar_media()
    animes = db.listar_animes()
    ids = {(m.get("tipo"), int(m.get("tmdb_id") or 0)) for m in media if int(m.get("tmdb_id") or 0)}
    claves = {db.clave_nombre(x) for x in [m.get("titulo") for m in media] + [a.get("nombre") for a in animes] if x}
    claves.discard("")
    al_ids = {int(a.get("anilist_id") or 0) for a in animes} - {0}
    try:
        import equivalencias
        mapa = equivalencias.cargar(descargar=False)
    except Exception:  # noqa: BLE001
        mapa = {}

    def tengo(x) -> bool:
        if (x.tipo, int(x.tmdb_id or 0)) in ids:
            return True
        if db.clave_nombre(x.titulo or "") in claves or (x.original and db.clave_nombre(x.original) in claves):
            return True
        if al_ids and mapa:
            try:
                return any(a in al_ids for a, _t in equivalencias.anilist_de(int(x.tmdb_id or 0), x.tipo, mapa))
            except Exception:  # noqa: BLE001
                return False
        return False
    return tengo


@router.get("/recomendaciones")
async def recomendaciones_media():
    """v2.18.35: recomendaciones a partir de lo que mejor has valorado o has
    terminado hace poco (las de TMDB para cada uno, sumadas)."""
    key = _tmdb_key()
    if not key:
        return {"ok": False, "mensaje": "no_key"}
    lang = _tmdb_lang()
    mios = [m for m in db.listar_media() if int(m.get("tmdb_id") or 0)]
    ya = _ya_lo_tengo()
    base = sorted(mios, key=lambda m: (-(float(m.get("puntuacion") or 0)), m.get("estado_usuario") != "completado",
                                       -(int(m.get("id") or 0))))[:8]
    if not base:
        tend = await asyncio.get_running_loop().run_in_executor(executor, tmdb_scraper.tendencias, key, lang)
        return {"ok": True, "base": [], "items": [dict(x.__dict__, por=[]) for x in tend
                                                  if not tmdb_scraper.es_animacion_japonesa(x) and not ya(x)]}
    loop = asyncio.get_running_loop()

    def de(m):
        t = "tv" if m.get("tipo") == "serie" else "movie"
        return m, tmdb_scraper.lista(f"/{t}/{int(m['tmdb_id'])}/recommendations", key, t, lang, 12)
    res = await asyncio.gather(*[loop.run_in_executor(executor, de, m) for m in base])
    puntos: dict = {}
    for m, recs in res:
        for i, x in enumerate(recs):
            k = (x.tipo, x.tmdb_id)
            if k in puntos and puntos[k].get("fuera"):
                continue
            if tmdb_scraper.es_animacion_japonesa(x) or ya(x):
                puntos[k] = {"fuera": True}
                continue
            e = puntos.setdefault(k, {"x": x, "p": 0.0, "por": []})
            e["p"] += 1.0 + (12 - i) / 12
            if m["titulo"] not in e["por"]:
                e["por"].append(m["titulo"])
    orden = sorted((e for e in puntos.values() if not e.get("fuera")),
                   key=lambda e: (-e["p"], -(e["x"].puntuacion_tmdb or 0)))[:30]
    return {"ok": True, "base": [m["titulo"] for m in base],
            "items": [dict(e["x"].__dict__, por=e["por"][:2]) for e in orden]}


@router.post("/buscar")
async def buscar_media(req: MediaBuscarRequest):
    """Busca películas y series en TMDB. Devuelve todos los resultados."""
    key = _tmdb_key()
    if not key:
        return {"ok": False, "mensaje": "no_key"}
    loop = asyncio.get_running_loop()
    resultados = await loop.run_in_executor(
        executor, tmdb_scraper.buscar, req.query, key, 20, _tmdb_lang())
    if not resultados:
        return {"ok": False, "mensaje": "Sin resultados"}
    return {"ok": True, "resultados": [r.__dict__ for r in resultados]}


@router.get("")
async def listar_media_endpoint():
    return {"media": db.listar_media()}


@router.post("")
async def guardar_media_endpoint(req: MediaAddRequest):
    """Añade una película/serie: pide el detalle completo a TMDB y la guarda."""
    key = _tmdb_key()
    if not key:
        raise HTTPException(400, "No hay API key de TMDB configurada")
    tipo = req.tipo if req.tipo in ("pelicula", "serie") else "pelicula"
    loop = asyncio.get_running_loop()
    detalle = await loop.run_in_executor(
        executor, tmdb_scraper.detalle, req.tmdb_id, tipo, key, _tmdb_lang())
    if not detalle:
        raise HTTPException(404, "No se pudo obtener el detalle desde TMDB")
    ok, msg = db.guardar_media(detalle.__dict__)
    if not ok:
        raise HTTPException(409 if msg == "duplicado" else 500, msg)
    if req.estado_usuario in ("viendo", "completado"):
        fila = next((m for m in db.listar_media() if int(m.get("tmdb_id") or 0) == req.tmdb_id and m.get("tipo") == tipo), None)
        if fila:
            cambios = {"estado_usuario": req.estado_usuario}
            if req.estado_usuario == "completado" and tipo == "serie" and int(detalle.duracion or 0):
                cambios["episodios_vistos"] = int(detalle.duracion)
            db.actualizar_media(fila["id"], cambios)
    return {"ok": True, "media": detalle.__dict__}


@router.patch("/{media_id}")
async def actualizar_media_endpoint(media_id: int, req: MediaUpdateRequest):
    campos = {k: v for k, v in
              (req.model_dump() if hasattr(req, "model_dump") else req.dict()).items()
              if v is not None}
    if not campos:
        raise HTTPException(400, "No hay campos para actualizar")
    antes = db.obtener_media(media_id) or {}
    ok, msg = db.actualizar_media(media_id, campos)
    if not ok:
        raise HTTPException(404, msg)
    _a_trakt(antes, campos)
    return {"ok": True}


def _a_trakt(antes: dict, campos: dict) -> None:
    """v2.18.38: marcar a mano una peli vista o episodios de una serie → Trakt.
    Igual que en anime, hasta 12 de golpe (más suele ser corregir un dato)."""
    try:
        import trakt
        tmdb = int(antes.get("tmdb_id") or 0)
        if not tmdb or not trakt.enviar_activo():
            return
        if antes.get("tipo") == "pelicula":
            if campos.get("estado_usuario") == "completado" and antes.get("estado_usuario") != "completado":
                trakt.visto_peli(tmdb)
            return
        if "episodios_vistos" in campos:
            viejos, nuevos = int(antes.get("episodios_vistos") or 0), int(campos["episodios_vistos"] or 0)
            if 0 < nuevos - viejos <= 12:
                for n in range(viejos + 1, nuevos + 1):
                    trakt.visto_serie_absoluto(tmdb, n)
    except Exception:  # noqa: BLE001
        pass


@router.delete("/{media_id}")
async def eliminar_media_endpoint(media_id: int):
    ok, msg = db.eliminar_media(media_id)
    if not ok:
        raise HTTPException(404, msg)
    return {"ok": True}
