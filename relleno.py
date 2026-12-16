"""
relleno.py — Guía de relleno (v2.18.34).

Qué episodios de un anime son relleno (filler) o resumen (recap), según
MyAnimeList (API pública de Jikan, gratis y sin cuenta). Se guarda 14 días.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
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


def _ficha(anilist_id: int, post: Optional[Callable] = None) -> dict:
    """{"mal": id de MyAnimeList, "titulos": [inglés, romaji]} desde AniList."""
    if not anilist_id:
        return {"mal": 0, "titulos": []}
    if post is None:
        from scrapers import anilist as al
        post = al._post
    try:
        d = post("query($id:Int){Media(id:$id){idMal title{english romaji}}}", {"id": int(anilist_id)}) or {}
    except Exception:  # noqa: BLE001
        return {"mal": 0, "titulos": []}
    m = d.get("Media") or {}
    t = m.get("title") or {}
    return {"mal": int(m.get("idMal") or 0), "titulos": [x for x in (t.get("english"), t.get("romaji")) if x]}


def mal_id(anilist_id: int, post: Optional[Callable] = None) -> int:
    return _ficha(anilist_id, post)["mal"]


# ── Respaldo: animefillerlist.com (cuando Jikan no responde) ─────────────────
AFL = "https://www.animefillerlist.com/shows/"
_FILA_AFL = re.compile(r'<tr class="([a-z_/]+) (?:odd|even)" id="eps-(\d+)"')


def slug_afl(titulo: str) -> str:
    """«InuYasha: The Final Act» → «inuyasha-final-act» (como los enlaces de la web)."""
    t = unicodedata.normalize("NFKD", titulo or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\b(the|a|an|of)\b", " ", t)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _get_html(url: str) -> str:
    r = _sesion.get(url, timeout=15)
    if r.status_code == 404:
        return ""
    r.raise_for_status()
    return r.text


def episodios_afl(titulos: list[str], get_html: Callable = _get_html) -> Optional[dict]:
    for t in titulos:
        for slug in dict.fromkeys([slug_afl(t), slug_afl(t.split(":")[0])]):
            if not slug:
                continue
            filas = _FILA_AFL.findall(get_html(AFL + slug) or "")
            if filas:
                return {"relleno": [int(n) for c, n in filas if c == "filler"], "resumen": [],
                        "total": max(int(n) for _, n in filas)}
    return None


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


def guia(anilist_id: int, post: Optional[Callable] = None, get: Callable = _get_jikan,
         get_html: Callable = _get_html) -> dict:
    clave = f"relleno:{int(anilist_id)}"
    try:
        hit = json.loads(db.get_config(clave) or "{}")
    except ValueError:
        hit = {}
    if hit.get("t", 0) > time.time() - CADUCA:
        return hit["d"]
    f = _ficha(anilist_id, post)
    mal, ep, fuente = f["mal"], None, "MyAnimeList"
    if mal:
        try:
            ep = episodios(mal, get)
        except Exception:  # noqa: BLE001
            ep = None
    if ep is None:
        # Jikan caído o bloqueado: la lista de relleno de animefillerlist.com
        try:
            ep = episodios_afl(f["titulos"], get_html)
            fuente = "Anime Filler List"
        except Exception:  # noqa: BLE001
            ep = None
    if ep is None:
        return {"ok": False, "motivo": "sin datos de relleno"}
    d = {"ok": True, "mal": mal, "fuente": fuente, **ep,
         "rangos_relleno": rangos(ep["relleno"]), "rangos_resumen": rangos(ep["resumen"])}
    db.set_config(clave, json.dumps({"t": time.time(), "d": d}))
    return d
