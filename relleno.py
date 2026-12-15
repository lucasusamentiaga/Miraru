"""
relleno.py — Guía de relleno (v2.18.34).

Qué episodios de un anime son relleno (filler) o resumen (recap), según
MyAnimeList (API pública de Jikan, gratis y sin cuenta). Se guarda 14 días.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Optional

import requests

import database as db

JIKAN = "https://api.jikan.moe/v4"
CADUCA = 14 * 86400
MAX_PAGINAS = 30                 # 3000 episodios (One Piece cabe)
_sesion = requests.Session()
_sesion.headers["User-Agent"] = "Miraru (seguimiento de anime)"


def _get_jikan(url: str) -> dict:
    for intento in range(3):
        r = _sesion.get(url, timeout=15)
        if r.status_code == 429:               # Jikan: 3 por segundo, 60 por minuto
            time.sleep(1.5 * (intento + 1))
            continue
        r.raise_for_status()
        return r.json()
    return {}


def mal_id(anilist_id: int, post: Optional[Callable] = None) -> int:
    if not anilist_id:
        return 0
    if post is None:
        from scrapers import anilist as al
        post = al._post
    try:
        d = post("query($id:Int){Media(id:$id){idMal}}", {"id": int(anilist_id)}) or {}
        return int((d.get("Media") or {}).get("idMal") or 0)
    except Exception:  # noqa: BLE001
        return 0


def episodios(mal: int, get: Callable = _get_jikan, pausa: float = 0.4) -> dict:
    """{"relleno": [n…], "resumen": [n…], "total": n} de MyAnimeList."""
    relleno, resumen, total = [], [], 0
    for pagina in range(1, MAX_PAGINAS + 1):
        d = get(f"{JIKAN}/anime/{int(mal)}/episodes?page={pagina}") or {}
        for e in d.get("data") or []:
            n = int(e.get("mal_id") or 0)
            total = max(total, n)
            if e.get("filler"):
                relleno.append(n)
            elif e.get("recap"):
                resumen.append(n)
        if not (d.get("pagination") or {}).get("has_next_page"):
            break
        if pausa:
            time.sleep(pausa)
    return {"relleno": relleno, "resumen": resumen, "total": total}


def rangos(nums: list[int]) -> list[list[int]]:
    """[54,55,56,60] → [[54,56],[60,60]]"""
    out: list[list[int]] = []
    for n in sorted(set(nums)):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def guia(anilist_id: int, post: Optional[Callable] = None, get: Callable = _get_jikan) -> dict:
    clave = f"relleno:{int(anilist_id)}"
    try:
        hit = json.loads(db.get_config(clave) or "{}")
    except ValueError:
        hit = {}
    if hit.get("t", 0) > time.time() - CADUCA:
        return hit["d"]
    mal = mal_id(anilist_id, post)
    if not mal:
        return {"ok": False, "motivo": "sin MyAnimeList"}
    try:
        ep = episodios(mal, get)
    except Exception:  # noqa: BLE001
        return {"ok": False, "motivo": "MyAnimeList no responde"}
    d = {"ok": True, "mal": mal, **ep, "rangos_relleno": rangos(ep["relleno"]), "rangos_resumen": rangos(ep["resumen"])}
    db.set_config(clave, json.dumps({"t": time.time(), "d": d}))
    return d
