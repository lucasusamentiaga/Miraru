"""Búsquedas ya hechas, guardadas en disco 7 días (v2.18.13).

La caché de memoria de main.py dura 5 minutos y se pierde al cerrar Miraru.
Buscar lo mismo otro día (lo más normal: «solo leveling» varias veces hasta
que lo añades) volvía a preguntar a internet y tardaba segundos. Aquí se
guarda el resultado encontrado; lo NO encontrado no se guarda nunca.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from typing import Optional

import database as db

DIAS = 7
MAXIMO = 400


def clave(fuente: str, nombre: str) -> str:
    """«  Sólo   Leveling!» y «solo leveling» son la misma búsqueda."""
    t = unicodedata.normalize("NFKD", nombre or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold()
    t = re.sub(r"[^\w]+", " ", t).strip()
    return f"{(fuente or 'auto').lower()}:{t}"


def _tabla(c) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS busqueda_cache (clave TEXT PRIMARY KEY, datos TEXT NOT NULL, ts REAL NOT NULL)")


def leer(fuente: str, nombre: str) -> Optional[dict]:
    try:
        with db.get_conn() as c:
            _tabla(c)
            f = c.execute("SELECT datos, ts FROM busqueda_cache WHERE clave=?", (clave(fuente, nombre),)).fetchone()
        if not f or time.time() - float(f[1]) > DIAS * 86400:
            return None
        d = json.loads(f[0])
        d["cache"] = True
        return d
    except Exception:  # noqa: BLE001
        return None


def guardar(fuente: str, nombre: str, resp: dict) -> None:
    if not resp or not resp.get("ok"):
        return
    try:
        with db.get_conn() as c:
            _tabla(c)
            c.execute("INSERT OR REPLACE INTO busqueda_cache(clave, datos, ts) VALUES(?,?,?)",
                      (clave(fuente, nombre), json.dumps(resp, ensure_ascii=False, default=str), time.time()))
            # Que no crezca sin fin: fuera lo caducado y, si sigue siendo mucho, lo más viejo.
            c.execute("DELETE FROM busqueda_cache WHERE ts < ?", (time.time() - DIAS * 86400,))
            c.execute("DELETE FROM busqueda_cache WHERE clave NOT IN "
                      "(SELECT clave FROM busqueda_cache ORDER BY ts DESC LIMIT ?)", (MAXIMO,))
    except Exception:  # noqa: BLE001
        pass

