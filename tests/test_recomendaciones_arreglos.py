"""v2.18.26: «Recomendaciones para ti».

Bug real: se recomendaba «A Silent Voice» a quien ya la tenía (como «Koe no
Katachi») porque la lista de principiantes apuntaba a otro ID, y al pulsar
«+ Añadir a mi lista» la tarjeta se iba y volvía a salir.
"""
from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def _anime(db, nombre, **k):
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": 1, "imagen": "", "genero": [], "sinopsis": "",
         "estado_anime": "Finalizado", "estado_usuario": "completado", "episodios_vistos": 1}
    d.update(k)
    assert db.guardar_anime(d)[0]


def test_ids_de_principiante_correctos():
    import gateway_anime
    ids = {a["titulo"]: a["id"] for a in gateway_anime.GATEWAY}
    assert ids["A Silent Voice"] == 20954      # Koe no Katachi (antes 21753 = KINMOZA!)
    assert ids["Haikyu!!"] == 20464            # antes 20583 = Rail Wars!
    assert len(set(ids.values())) == len(ids)


def test_principiante_no_recomienda_lo_que_ya_tienes(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Koe no Katachi", anilist_id=20954)

    async def _sin_fichas(pares):
        return {}, ""
    monkeypatch.setattr(main, "_fichas_gateway", _sin_fichas)
    d = c.get("/api/recomendaciones/principiante").json()
    titulos = [a["titulo"] for a in d["recomendaciones"]]
    assert "A Silent Voice" not in titulos


def test_anadir_por_id_y_repetido(cliente, db, monkeypatch):
    c, main = cliente
    ficha = SimpleNamespace(nombre="Koe no Katachi", fuente="anilist", anilist_id=20954, capitulos=1,
                            imagen="", genero=[], sinopsis="", estado_anime="Finalizado")
    monkeypatch.setitem(main.SCRAPERS, "anilist",
                        SimpleNamespace(buscar_por_ids=lambda ids, media_type="ANIME": {20954: ficha} if 20954 in ids else {}))
    r = c.post("/api/animes/por-id", json={"anilist_id": 20954})
    assert r.status_code == 200 and r.json()["nombre"] == "Koe no Katachi"
    # La segunda vez no se duplica ni se quita: dice que ya está
    assert c.post("/api/animes/por-id", json={"anilist_id": 20954}).status_code == 409
    assert len([a for a in db.listar_animes() if a.get("anilist_id") == 20954]) == 1
    assert c.post("/api/animes/por-id", json={"anilist_id": 1}).status_code == 404


def test_segun_tus_gustos_quita_nombres_parecidos(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Haikyuu!!", genero="Sports")
    media = [{"id": 1, "title": {"english": "HAIKYU!!", "romaji": "Haikyuu!!"}, "trending": 9, "genres": ["Sports"]},
             {"id": 2, "title": {"english": "Blue Lock", "romaji": "Blue Lock"}, "trending": 5, "genres": ["Sports"]}]
    consultas = []

    def _falso(q, v, timeout=15):
        consultas.append((q, v))
        return {"g0": {"media": media, "pageInfo": {}}}, ""
    monkeypatch.setattr(main, "_anilist_con_error", _falso)
    d = c.get("/api/recomendaciones").json()
    assert [r["nombre"] for r in d["recomendaciones"]] == ["Blue Lock"]
    assert d["recomendaciones"][0]["id"] == 2      # para añadir por ID
    # Un género por búsqueda (genre_in exige todos a la vez y solo daba rarezas)
    assert consultas[0][1]["g0"] == "Sports" and "genre_in:[$g0]" in consultas[0][0]


def test_mezcla_por_genero_y_orden(monkeypatch):
    import main
    datos = {"g0": {"media": [{"id": 1, "title": {"romaji": "Solo uno"}, "genres": ["Drama"], "trending": 900}]},
             "g1": {"media": [{"id": 2, "title": {"romaji": "Los dos"}, "genres": ["Drama", "Romance"], "trending": 10},
                              {"id": 1, "title": {"romaji": "Solo uno"}, "genres": ["Drama"], "trending": 900}]}}
    monkeypatch.setattr(main, "_anilist_con_error", lambda q, v, timeout=15: (datos, ""))
    r = main._fetch_recomendaciones(["Drama", "Romance"], set(), set(), 1)
    assert [x["nombre"] for x in r["recomendaciones"]] == ["Los dos", "Solo uno"]


def test_ranking_usa_el_ultimo_bueno_si_falla(cliente, db, monkeypatch):
    c, main = cliente
    bueno = {"Page": {"media": [{"id": 5114, "title": {"english": "FMA"}, "averageScore": 90}]}}
    monkeypatch.setattr(main, "_anilist_con_error", lambda q, v, timeout=15: (bueno, ""))
    assert c.get("/api/recomendaciones/top").json()["top"][0]["id"] == 5114

    main._TOP_CACHE.clear()
    monkeypatch.setattr(main, "_anilist_con_error", lambda q, v, timeout=15: ({}, "AniList HTTP 429"))
    d = c.get("/api/recomendaciones/top").json()
    assert d["top"][0]["id"] == 5114 and d.get("aviso")
    assert not main._TOP_CACHE.get("d")      # el guardado no se da por fresco: se reintenta


def test_anilist_sin_cupo_da_motivo_claro(monkeypatch):
    import main
    from scrapers import anilist as al

    def _lleno(*a, **k):
        raise al.SinCupo()
    monkeypatch.setattr(al, "_enviar", _lleno)
    data, error = main._anilist_con_error("query{x}", {})
    assert data == {} and "ocupado" in error
