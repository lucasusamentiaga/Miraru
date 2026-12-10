"""«¿Qué veo hoy?» (v2.18.25).

De lo que estás viendo y tiene episodios por ver, elige uno con un motivo que
se entienda: «te quedan 2 para acabarla», «salió el episodio 8», «la estás
viendo estos días», «hace 3 semanas que no la ves». Sin red: solo tu lista y
cuándo marcaste cada episodio. Cada día cambia un poco el orden de los empates,
para no proponer siempre lo mismo.
"""
from __future__ import annotations

import datetime
import hashlib
import time
from typing import Optional

import database as db
import emision


def _dias_desde(fecha: str, ahora: float) -> Optional[float]:
    try:
        t = datetime.datetime.strptime(str(fecha)[:19], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=datetime.timezone.utc).timestamp()
        return max(0.0, (ahora - t) / 86400)
    except (TypeError, ValueError):
        return None


def candidatos(animes: list[dict], ultimas: dict, ahora: float | None = None) -> list[dict]:
    """Ordenados del mejor al peor: [{nombre, ep, quedan, motivos, puntos, imagen, id}]."""
    ahora = ahora or time.time()
    dia = datetime.date.fromtimestamp(ahora).isoformat()
    out = []
    for a in animes:
        if (a.get("estado_usuario") or "") != "viendo" or (a.get("tipo") or "anime") == "manga":
            continue
        vistos = int(a.get("episodios_vistos") or 0)
        tope = emision.tope(a)
        if not tope or tope <= vistos:
            continue
        quedan = tope - vistos
        total = emision.total(a)
        puntos, motivos = 1.0, []
        if total and total - vistos <= 3:
            puntos += 3
            motivos.append(f"Te quedan {total - vistos} para acabarla" if total - vistos > 1 else "Te queda el último episodio")
        if emision.en_emision(a) and quedan <= 2:
            puntos += 2.5
            motivos.append(f"Ya salió el episodio {vistos + 1}")
        d = _dias_desde(ultimas.get(a["nombre"]) or "", ahora)
        if d is not None and d <= 3:
            puntos += 2.5
            motivos.append("La estás viendo estos días")
        elif d is not None and 14 <= d <= 120:
            puntos += 1.5
            motivos.append(f"Hace {int(d // 7)} semanas que no la ves")
        if int(a.get("favorito") or 0):
            puntos += 1
            motivos.append("Es de tus favoritas")
        try:
            if float(a.get("puntuacion") or 0) >= 8:
                puntos += 0.5
        except (TypeError, ValueError):
            pass
        if not motivos:
            motivos.append(f"Tienes {quedan} episodios por ver" if quedan > 1 else "Tienes 1 episodio por ver")
        # Empates: cambia cada día, siempre igual durante el mismo día
        azar = int(hashlib.md5(f"{dia}|{a['nombre']}".encode()).hexdigest()[:4], 16) / 65535
        out.append({"nombre": a["nombre"], "id": a.get("id"), "ep": vistos + 1, "quedan": quedan,
                    "total": total, "vistos": vistos, "motivos": motivos[:2], "puntos": round(puntos + azar * 0.9, 3),
                    "imagen": a.get("imagen") or ""})
    out.sort(key=lambda x: -x["puntos"])
    return out


def recomendar(n: int = 3) -> list[dict]:
    """Los `n` mejores para hoy, con su enlace para verlo."""
    import animeav1_sync
    lista = candidatos(db.listar_animes(), db.ultimas_vistas())[:n]
    for x in lista:
        x["url_ver"] = animeav1_sync.url_ver(x["nombre"], x["ep"])
    return lista
