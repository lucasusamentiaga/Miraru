"""Lo que le falta a Miraru por dejar listo (v2.18.48).

El inicio enseña una tarjeta «Termina de preparar Miraru» con lo que el usuario
aún no ha configurado: la extensión del navegador, la copia de seguridad, los
avisos en Telegram, la clave para Series y pelis, AniList y Trakt. Cada punto
dice si está hecho y a dónde ir para hacerlo. Nada de esto llama a internet:
solo mira la configuración guardada (es instantáneo).
"""
from __future__ import annotations

import logging

import database as db

log = logging.getLogger(__name__)


def _seguro(fn, defecto=False):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 (un punto roto no tumba la tarjeta)
        log.debug("puesta_a_punto: %s", e)
        return defecto


def _extension() -> bool:
    import animeav1_sync
    return bool(db.get_config("extension_version") or (animeav1_sync.ultimo_evento() or {}).get("nombre"))


def _copia() -> bool:
    import copia_nube
    c = copia_nube.carpeta_activa()
    return c is not None and copia_nube.disponible(c)     # v2.18.52: sin la unidad no cuenta


def _telegram() -> bool:
    import avisos_telegram
    return bool(avisos_telegram.estado().get("conectado"))


def _tmdb() -> bool:
    return bool((db.get_config("tmdb_api_key") or "").strip())


def _anilist() -> bool:
    return bool(db.get_config("anilist_token"))


def _trakt_disponible() -> bool:
    import trakt
    return bool(trakt.client_id())


def _trakt() -> bool:
    import trakt
    return trakt.conectado()


# (id, comprobación, a dónde ir). El orden es el de la tarjeta: lo que más
# cambia el día a día primero.
PUNTOS = (
    ("extension", _extension, "/app#extension"),
    ("copia", _copia, "/app#copia"),
    ("telegram", _telegram, "/app#plus-movil"),
    ("tmdb", _tmdb, "/peliculas#tmdb"),
    ("anilist", _anilist, "/app#anilist"),
    ("trakt", _trakt, "/app#anilist"),
)


def pendientes() -> dict:
    """{"puntos": [{id, hecho, ir}], "hechos": n, "total": m}."""
    puntos = []
    for id_, comprobar, ir in PUNTOS:
        if id_ == "trakt" and not _seguro(_trakt_disponible):
            continue            # sin app de Trakt publicada no se ofrece
        puntos.append({"id": id_, "hecho": bool(_seguro(comprobar)), "ir": ir})
    hechos = sum(1 for p in puntos if p["hecho"])
    return {"puntos": puntos, "hechos": hechos, "total": len(puntos)}
