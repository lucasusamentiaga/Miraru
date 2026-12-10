"""v2.18.30: «¿En qué orden lo veo?»."""
from __future__ import annotations

import importlib

from fastapi.testclient import TestClient

import orden_visionado as ov


def _e(i, nombre, formato, anio, rel=(), pop=100, caps=12):
    return {"anilist_id": i, "nombre": nombre, "formato": formato, "anio": anio, "mes": 1, "dia": 1,
            "capitulos": "película" if formato == "MOVIE" else str(caps), "popularidad": pop, "rel": [list(r) for r in rel],
            "titulos": [], "imagen": "", "url": ""}


SAGA = [
    _e(1, "Serie", "TV", 2013, [("SEQUEL", 2), ("SIDE_STORY", 5), ("SUMMARY", 6), ("ALTERNATIVE", 7)], pop=1000),
    _e(2, "Serie T2", "TV", 2017, [("PREQUEL", 1), ("SEQUEL", 3)], pop=800),
    _e(3, "La película", "MOVIE", 2019, [("PREQUEL", 2)], pop=700),
    _e(5, "OVA de la T1", "OVA", 2014, [("PARENT", 1)], pop=50, caps=2),
    _e(6, "Resumen", "MOVIE", 2015, [("PARENT", 1)], pop=40),
    _e(7, "Remake", "TV", 2020, [("ALTERNATIVE", 1)], pop=90),
]


def test_orden_y_tipos():
    pasos = ov.ordenar(SAGA)
    # Lo opcional cuelga justo de aquello de lo que sale (la otra versión, junto al original: «elige una»)
    assert [p["nombre"] for p in pasos] == ["Serie", "OVA de la T1", "Resumen", "Remake", "Serie T2", "La película"]
    tipos = {p["nombre"]: p["tipo"] for p in pasos}
    assert tipos == {"Serie": "principal", "OVA de la T1": "extra", "Resumen": "resumen", "Serie T2": "principal",
                     "La película": "principal", "Remake": "alternativa"}
    assert next(p for p in pasos if p["nombre"] == "OVA de la T1")["tras"] == 1
    r = ov.resumen(pasos)
    assert (r["principales"], r["extras"], r["saltables"]) == (3, 1, 2)


def test_version_alternativa_mas_vista_es_la_principal():
    fma = [_e(10, "FMA 2003", "TV", 2003, [("ALTERNATIVE", 11)], pop=300, caps=51),
           _e(11, "FMA Brotherhood", "TV", 2009, [("ALTERNATIVE", 10)], pop=900, caps=64)]
    pasos = ov.ordenar(fma)
    assert pasos[0]["nombre"] == "FMA Brotherhood" and pasos[0]["tipo"] == "principal"
    assert pasos[1]["tipo"] == "alternativa"


def test_sin_relaciones_va_por_fecha():
    pasos = ov.ordenar([_e(2, "B", "TV", 2015), _e(1, "A", "TV", 2010, pop=500)])
    assert [p["nombre"] for p in pasos] == ["A", "B"]
    assert ov.ordenar([]) == []


def test_api_marca_lo_visto_y_por_donde_vas(db, monkeypatch):
    import main
    importlib.reload(main)

    async def _saga(req):
        return {"ok": True, "nombre": "Serie", "entradas": SAGA}
    monkeypatch.setattr(main, "buscar_franquicia", _saga)
    assert db.guardar_anime({"nombre": "Serie", "anilist_id": 1, "fuente": "anilist", "capitulos": 12, "imagen": "",
                             "genero": [], "sinopsis": "", "estado_anime": "Finalizado", "estado_usuario": "completado",
                             "episodios_vistos": 12})[0]
    c = TestClient(main.app, client=("127.0.0.1", 1))
    d = c.post("/api/orden", json={"nombre": "Serie"}).json()
    assert d["ok"] and d["pasos"][0]["mio"]["estado"] == "completado"
    assert d["pasos"][d["siguiente"]]["nombre"] == "Serie T2"
