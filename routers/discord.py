"""v2.18.37: Discord Rich Presence (ver discord_rpc.py)."""
from __future__ import annotations

import asyncio
import re

from fastapi import APIRouter
from pydantic import BaseModel

import database as db
import discord_rpc
from core import executor

router = APIRouter(prefix="/api", tags=["discord"])


class Presencia(BaseModel):
    servicio: str = ""
    serie: str = ""
    titulo: str = ""
    temporada: int | None = None
    episodio: int | None = None


class AjusteDiscord(BaseModel):
    activo: bool | None = None
    client_id: str | None = None


@router.post("/presencia")
async def presencia(p: Presencia):
    """La extensión avisa de lo que suena (cada ~15 s mientras se reproduce)."""
    datos = p.dict()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, discord_rpc.actualizar, datos)


@router.delete("/presencia")
async def quitar_presencia():
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(executor, discord_rpc.quitar)
    return {"ok": True}


@router.get("/discord")
async def ver_discord():
    return {"ok": True, **discord_rpc.estado()}


@router.post("/discord")
async def ajustar_discord(a: AjusteDiscord):
    if a.client_id is not None:
        cid = a.client_id.strip()
        if cid and not re.fullmatch(r"\d{17,20}", cid):
            return {"ok": False, "error": "El Application ID son 17-20 cifras"}
        db.set_config("discord_client_id", cid)
    if a.activo is not None:
        db.set_config("discord_rpc", "1" if a.activo else "0")
        if not a.activo:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(executor, discord_rpc.quitar)
    return {"ok": True, **discord_rpc.estado()}
