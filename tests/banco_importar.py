"""Banco de pruebas: cuánto tarda importar un historial de Netflix (v2.18.22).

    python tests/banco_importar.py            # importación completa y repetida
    python tests/banco_importar.py --rapido   # latencias reales, menos espera

Usa una carpeta temporal (nunca la BD real) y la red falsa de red_falsa.py.
Cronometra cada fase y comprueba qué ha acabado en anime y qué en «Series y pelis».
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

_dir = Path(tempfile.mkdtemp(prefix="miraru_banco_"))
os.environ["ANIME_APP_DIR"] = str(_dir)
os.environ["ANIME_DB_PATH"] = str(_dir / "anime_tracker.db")
os.environ["MIRARU_SIN_HILOS_FONDO"] = "1"

from red_falsa import RedFalsa, banco_netflix  # noqa: E402


def preparar(red: RedFalsa):
    import database as db
    from scrapers import anilist as al
    from scrapers import tmdb
    db.init_db()
    al.ANILIST_API = red.url + "/graphql"
    tmdb.BASE = red.url + "/3"
    try:
        import equivalencias
        equivalencias.URL = red.url + "/fribb.json"
    except ImportError:
        pass
    db.set_config("tmdb_api_key", "clave-falsa")
    # Una lista ya grande, como la de Lucas: ~300 anime y 50 series/pelis.
    for i in range(300):
        db.guardar_anime({"nombre": f"Mi Anime {i}", "tipo": "anime", "anilist_id": 900000 + i,
                          "estado_usuario": "completado", "capitulos": "12"})
    for i in range(50):
        db.guardar_media({"titulo": f"Mi Serie {i}", "tipo": "serie"})
    return db


def medir(filas, verdad) -> dict:
    import database as db
    import lectura
    import streaming
    tiempos: dict = defaultdict(float)
    veces: dict = defaultdict(int)

    def reloj(mod, nombre, etiqueta):
        f = getattr(mod, nombre)

        def envuelta(*a, **k):
            t0 = time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                tiempos[etiqueta] += time.perf_counter() - t0
                veces[etiqueta] += 1
        setattr(mod, nombre, envuelta)
        return f

    originales = [
        (streaming, "resolver", reloj(streaming, "resolver", "AniList (streaming.resolver)")),
        (lectura, "_guardar_media", reloj(lectura, "_guardar_media", "TMDB (_guardar_media)")),
        (lectura, "registrar_no_anime", reloj(lectura, "registrar_no_anime", "registrar_no_anime (incluye TMDB)")),
        (db, "marcar_perfil", reloj(db, "marcar_perfil", "db.marcar_perfil")),
        *([(lectura, f, reloj(lectura, f, e)) for f, e in (
            ("_clasificar", "TMDB clasificar (suma de hilos)"),
            ("_guardar_no_anime_lote", "series y pelis en lote (TMDB detalle + BD)"),
            ("_anime_o_no", "anime: resolver + guardar"))
          if hasattr(lectura, f)]),
        *([(streaming, "por_ids", reloj(streaming, "por_ids", "AniList por IDs (id_in)"))] if hasattr(streaming, "por_ids") else []),
        *([(lectura.time, "sleep", reloj(lectura.time, "sleep", "pausa fija (time.sleep)"))] if hasattr(lectura, "time") else []),
    ]
    t0 = time.perf_counter()
    r = lectura.importar_netflix(filas, perfil="Lucas")
    total = time.perf_counter() - t0
    for mod, nombre, f in originales:
        setattr(mod, nombre, f)
    acierto = fallo = 0
    errores = []
    tipo_de = {**dict.fromkeys(r["anime"], "anime"), **dict.fromkeys(r["series"], "serie"),
               **dict.fromkeys(r["peliculas"], "pelicula")}
    for titulo, esperado in verdad.items():
        if tipo_de.get(titulo) == esperado:
            acierto += 1
        else:
            fallo += 1
            errores.append(f"{titulo}: {tipo_de.get(titulo)} (era {esperado})")
    return {"total_s": round(total, 2), "fases": {k: [round(v, 2), veces[k]] for k, v in tiempos.items()},
            "resultado": {k: (len(v) if isinstance(v, list) else v) for k, v in r.items()},
            "aciertos": acierto, "fallos_clasificacion": fallo, "errores": errores[:10]}


def main():
    banco = banco_netflix()
    red = RedFalsa(banco["anilist"], banco["tmdb"], banco["fribb"])
    preparar(red)
    filas, verdad = banco["filas"], banco["verdad"]
    print(f"Historial: {len(filas)} filas, {len(verdad)} títulos", flush=True)
    primera = medir(filas, verdad)
    primera["red"] = dict(red.cuenta)
    print("PRIMERA IMPORTACIÓN", json.dumps(primera, ensure_ascii=False, indent=1), flush=True)
    for k in red.cuenta:
        red.cuenta[k] = 0
    if "--una" not in sys.argv:
        segunda = medir(filas, verdad)
        segunda["red"] = dict(red.cuenta)
        print("SEGUNDA IMPORTACIÓN (mismo historial)", json.dumps(segunda, ensure_ascii=False, indent=1), flush=True)
    red.cerrar()


if __name__ == "__main__":
    main()
