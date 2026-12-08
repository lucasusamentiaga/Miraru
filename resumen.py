"""Tu semana en Miraru y lo que tienes a medias (v2.18.13).

- `semana()`: lo que viste en los últimos 7 días (episodios, horas aproximadas,
  los animes que más, lo que terminaste). Sale como tarjeta en /app el lunes
  (o el primer día que abras Miraru esa semana) y como aviso de Windows.
- `a_medias()`: lo que tienes «viendo» y llevas 14 días o más sin tocar.
  Sale en el panel de Avisos con «Seguir» y «Pausar», y un aviso de Windows
  al día como mucho (cada anime, una vez al mes).

Todo sale de ep_log (cada episodio marcado, con su fecha), sin internet.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Optional

import database as db

MIN_POR_EP = 24
DIAS_A_MEDIAS = 14
CFG_RECORDADOS = "a_medias_recordados"


def _num(x) -> int:
    m = re.match(r"\s*(\d+)", str(x if x is not None else ""))
    return int(m.group(1)) if m else 0


def semana(hoy: Optional[dt.date] = None) -> dict:
    hoy = hoy or dt.date.today()
    desde = hoy - dt.timedelta(days=7)
    with db.get_conn() as c:
        filas = c.execute("SELECT nombre, COUNT(*) FROM ep_log WHERE date(fecha) > ? AND date(fecha) <= ? "
                          "GROUP BY nombre ORDER BY COUNT(*) DESC", (desde.isoformat(), hoy.isoformat())).fetchall()
    animes = {a["nombre"]: a for a in db.listar_animes_slim()}
    eps = sum(int(f[1]) for f in filas)
    top = [{"nombre": f[0], "eps": int(f[1]), "imagen": (animes.get(f[0]) or {}).get("imagen") or "",
            "tipo": (animes.get(f[0]) or {}).get("tipo") or "anime"} for f in filas[:3]]
    terminados = []
    for f in filas:
        a = animes.get(f[0])
        if a and a.get("estado_usuario") == "completado":
            terminados.append(f[0])
    return {"desde": desde.isoformat(), "hasta": hoy.isoformat(), "episodios": eps,
            "horas": round(eps * MIN_POR_EP / 60, 1), "animes": len(filas), "top": top,
            "terminados": terminados[:5], "semana": hoy.isocalendar()[1]}


def a_medias(hoy: Optional[dt.date] = None, dias: int = DIAS_A_MEDIAS) -> list[dict]:
    """Lo que estás viendo y no tocas desde hace `dias` días, lo más olvidado primero."""
    hoy = hoy or dt.date.today()
    with db.get_conn() as c:
        ult = {r[0]: r[1] for r in c.execute("SELECT nombre, MAX(fecha) FROM ep_log GROUP BY nombre")}
    out = []
    for a in db.listar_animes_slim():
        if (a.get("estado_usuario") or "") != "viendo":
            continue
        f = ult.get(a["nombre"])
        if not f:
            continue
        try:
            dia = dt.date.fromisoformat(str(f)[:10])
        except ValueError:
            continue
        hace = (hoy - dia).days
        vistos, total = _num(a.get("episodios_vistos")), _num(a.get("capitulos"))
        emitidos = _num(a.get("eps_emitidos"))
        tope = emitidos or total
        if hace < dias or (tope and vistos >= tope):
            continue                       # reciente, o al día (esperando episodio nuevo)
        out.append({"nombre": a["nombre"], "imagen": a.get("imagen") or "", "dias": hace,
                    "vistos": vistos, "siguiente": vistos + 1, "tipo": a.get("tipo") or "anime"})
    return sorted(out, key=lambda x: -x["dias"])


def para_recordar(hoy: Optional[dt.date] = None) -> Optional[dict]:
    """El anime a medias que toca recordar hoy (uno al mes por anime) y lo apunta."""
    hoy = hoy or dt.date.today()
    try:
        hechos = json.loads(db.get_config(CFG_RECORDADOS) or "{}")
    except ValueError:
        hechos = {}
    for x in a_medias(hoy):
        cuando = hechos.get(x["nombre"])
        if cuando and (hoy - dt.date.fromisoformat(cuando)).days < 30:
            continue
        hechos[x["nombre"]] = hoy.isoformat()
        db.set_config(CFG_RECORDADOS, json.dumps(hechos))
        return x
    return None
