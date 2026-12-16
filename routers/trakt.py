"""v2.18.38: Trakt (ver trakt.py)."""
from __future__ import annotations

import asyncio
import datetime
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import database as db
import trabajos
import trakt
from core import executor

router = APIRouter(prefix="/api/trakt", tags=["trakt"])


class AjusteTrakt(BaseModel):
    enviar: bool | None = None


async def _en_hilo(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(executor, fn, *a)


@router.get("")
async def ver_trakt():
    return {"ok": True, **trakt.estado()}


@router.post("/conectar")
async def conectar():
    if not trakt.disponible():
        raise HTTPException(409, "Trakt aún no está disponible")
    try:
        r = await _en_hilo(trakt.empezar_conexion)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"No se pudo hablar con Trakt: {e}") from e
    if not r.get("ok"):
        raise HTTPException(502, r.get("error") or "Trakt no contestó")
    return r


@router.post("/cancelar")
async def cancelar():
    trakt.cancelar_conexion()
    return {"ok": True}


@router.post("/desconectar")
async def desconectar():
    await _en_hilo(trakt.desconectar)
    return {"ok": True, **trakt.estado()}


@router.post("/ajustes")
async def ajustes(a: AjusteTrakt):
    if a.enviar is not None:
        db.set_config("trakt_enviar", "1" if a.enviar else "0")
    return {"ok": True, **trakt.estado()}


def _copia() -> str:
    """Copia de la lista antes de traer el historial (sqlite backup, por el WAL)."""
    vivo = db._get_db_path()
    dest = vivo.parent / "backups"
    dest.mkdir(parents=True, exist_ok=True)
    ruta = dest / f"antes-trakt-{datetime.datetime.now():%Y%m%d-%H%M%S}.db"
    src, dst = sqlite3.connect(str(vivo)), sqlite3.connect(str(ruta))
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
        dst.close()
    return ruta.name


@router.post("/importar")
async def importar():
    """Trae lo que has visto según Trakt: anime a tu lista, lo demás a Series y pelis."""
    if not trakt.conectado():
        raise HTTPException(409, "Conecta Trakt primero")

    def trabajo(progreso):
        import lectura
        copia = _copia()
        entradas = trakt.traer_historial()
        progreso.total(len(lectura.agrupar(entradas)) or 1)
        with trakt.silencio():
            r = lectura.importar_netflix(entradas, lambda i, n, t: progreso.avanzar(1, t))
        return {**r, "copia": copia}
    return {"trabajo": trabajos.lanzar("trakt-import", trabajo)}
