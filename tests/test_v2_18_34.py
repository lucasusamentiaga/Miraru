"""v2.18.34: Series y pelis limpia (anime fuera, portadas), relleno, apariencia, novedades."""
import importlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import relleno
import reparar_media


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def test_titulos_y_episodios_de_netflix():
    assert reparar_media.titulos_candidatos("Monster: Capítulo 1") == ["Monster: Capítulo 1", "Monster"]
    assert reparar_media.parece_episodio("Monster: Capítulo 1")
    assert reparar_media.parece_episodio("Capitán Tsubasa Campeones: Temporada 1 - Parte 1")
    assert not reparar_media.parece_episodio("One-Punch Man: El hombre más fuerte del mundo")
    assert not reparar_media.parece_episodio("Shrek")


class _Tmdb:
    def __init__(self, fichas):
        self.f = fichas

    def detalle(self, tmdb_id, tipo, key, lang="es-ES"):
        d = self.f.get((tmdb_id, lang))
        return SimpleNamespace(**d) if d else None

    def buscar(self, q, key, n):
        return [SimpleNamespace(**d) for (k, lang), d in self.f.items() if lang == "busca:" + q]


def test_reparar_pasa_anime_y_completa_portadas(db):
    # Animación japonesa con TMDB → a Anime (por el título inglés)
    db.guardar_media({"titulo": "¡Mi historia de amor!", "tipo": "serie", "tmdb_id": 62565, "imagen": "x"})
    # Sin TMDB y con el episodio pegado → a Anime
    db.guardar_media({"titulo": "Monster: Capítulo 1", "tipo": "pelicula"})
    # Serie occidental de animación: NO es anime
    db.guardar_media({"titulo": "Arcane", "tipo": "serie", "tmdb_id": 94605, "imagen": "x"})
    # Sin TMDB y no es anime → se completa la ficha
    db.guardar_media({"titulo": "Start-up: EMPRESA EMERGENTE", "tipo": "pelicula"})
    ids = {m["titulo"]: m["id"] for m in db.listar_media()}
    db.actualizar_media(ids["¡Mi historia de amor!"], {"episodios_vistos": 30, "estado_usuario": "completado"})
    tmdb = _Tmdb({
        (62565, "es-ES"): {"titulo": "¡Mi historia de amor!", "original": "俺物語!!", "idioma": "ja", "genero": ["Animación"],
                           "tmdb_id": 62565, "tipo": "serie"},
        (62565, "en-US"): {"titulo": "My Love Story!!", "tmdb_id": 62565, "tipo": "serie"},
        (94605, "es-ES"): {"titulo": "Arcane", "original": "Arcane", "idioma": "en", "genero": ["Animación"], "tmdb_id": 94605, "tipo": "serie"},
        (9, "busca:Start-up"): {"titulo": "Start-Up", "original": "스타트업", "idioma": "ko", "tmdb_id": 9, "tipo": "serie"},
        (9, "es-ES"): {"titulo": "Start-Up", "tipo": "serie", "tmdb_id": 9, "imagen": "https://img/su.jpg", "genero": ["Drama"],
                       "sinopsis": "", "anio": "2020", "duracion": 16, "temporadas": 1, "estado_media": "", "puntuacion_tmdb": 8},
    })
    vistos = []

    def resolver(t, temp, ep):
        vistos.append(t)
        fichas = {"My Love Story!!": {"id": 1, "title": {"romaji": "Ore Monogatari!!"}},
                  "Monster": {"id": 2, "title": {"romaji": "Monster"}}}
        return {"media": fichas.get(t), "local": None, "episodio": 1}

    def a_ficha(m):
        caps = {1: "24", 2: "74"}[m["id"]]
        return SimpleNamespace(nombre=m["title"]["romaji"], fuente="anilist", anilist_id=m["id"], capitulos=caps,
                               imagen="", genero=[], sinopsis="", estado_anime="Finalizado")

    r = reparar_media.reparar(resolver=resolver, a_ficha=a_ficha, tmdb=tmdb, key="k", copia=False)
    assert {x["a"] for x in r["a_anime"]} == {"Ore Monogatari!!", "Monster"}
    assert "Arcane" not in vistos                                  # nunca se busca como anime
    ore = db.obtener_anime("Ore Monogatari!!")
    assert ore["episodios_vistos"] == 24 and ore["estado_usuario"] == "completado"   # tope en su total
    quedan = {m["titulo"]: m for m in db.listar_media()}
    assert set(quedan) == {"Arcane", "Start-Up"} and quedan["Start-Up"]["imagen"] == "https://img/su.jpg"
    # Lo revisado no se vuelve a mirar
    assert reparar_media.reparar(resolver=resolver, a_ficha=a_ficha, tmdb=tmdb, key="k", copia=False) == \
        {"a_anime": [], "completadas": [], "copia": ""}


def test_relleno_por_paginas_y_rangos(db):
    paginas = {1: {"data": [{"mal_id": i, "filler": i in (3, 4, 5), "recap": i == 8} for i in range(1, 101)],
                   "pagination": {"has_next_page": True}},
               2: {"data": [{"mal_id": 101, "filler": True}], "pagination": {"has_next_page": False}}}
    get = lambda url: paginas[int(url.rsplit("=", 1)[1])]
    post = lambda q, v: {"Media": {"idMal": 20}}
    d = relleno.guia(7, post=post, get=get)
    assert d["ok"] and d["rangos_relleno"] == [[3, 5], [101, 101]] and d["resumen"] == [8] and d["total"] == 101
    assert relleno.guia(7, post=lambda q, v: {}, get=lambda u: {})["rangos_relleno"] == [[3, 5], [101, 101]]   # en caché


def test_apariencia_solo_plus_y_novedades(cliente, db, monkeypatch):
    c, main = cliente
    assert c.post("/api/apariencia", json={"theme": "light", "accent": "sakura", "a": "#e8508f", "b": "#f07ab0",
                                           "c": "#b794f6", "light": "#fbcfe8", "ink": "#be185d"}).status_code == 200
    assert c.post("/api/apariencia", json={"a": "red"}).status_code == 422
    h = {"X-Miraru-Extension": "1"}
    import plus
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": True})
    d = c.get("/api/extension/apariencia", headers=h).json()
    assert d["plus"] and d["theme"] == "light" and d["a"] == "#e8508f"
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": False})
    assert c.get("/api/extension/apariencia", headers=h).json() == {"plus": False, "theme": "light"}  # v2.18.47: claro para todos
    assert c.get("/api/extension/apariencia").status_code == 403
    v = c.get("/api/novedades/ultimas").json()["versiones"]
    assert len(v) == 2 and v[0]["version"] == main.VERSION


def test_relleno_respaldo_animefillerlist(db):
    html = ('<tr class="manga_canon odd" id="eps-1"><td></td></tr><tr class="filler even" id="eps-2"></tr>'
            '<tr class="filler odd" id="eps-3"></tr><tr class="mixed_canon/filler even" id="eps-4"></tr>')

    def caido(url):
        raise OSError("Jikan no responde")
    d = relleno.guia(9, post=lambda q, v: {"Media": {"idMal": 249, "title": {"english": "InuYasha", "romaji": "Inuyasha"}}},
                     get=caido, get_html=lambda u: html if u.endswith("/inuyasha") else "")
    assert d["ok"] and d["fuente"] == "Anime Filler List" and d["rangos_relleno"] == [[2, 3]] and d["total"] == 4
    assert relleno.slug_afl("InuYasha: The Final Act") == "inuyasha-final-act"


def test_media_novedades_sin_anime_y_recomendados(cliente, monkeypatch):
    c, _main = cliente
    import database as dbm
    from routers import media as rmedia
    from scrapers.tmdb import MediaData
    dbm.set_config("tmdb_api_key", "k")
    pelis = [MediaData(titulo="Peli buena", tipo="pelicula", tmdb_id=10),
             MediaData(titulo="Anime falso", tipo="serie", tmdb_id=11, idioma="ja", genero=["Animación"])]
    monkeypatch.setattr(rmedia.tmdb_scraper, "lista", lambda *a, **k: list(pelis))
    monkeypatch.setattr(rmedia.tmdb_scraper, "tendencias", lambda *a, **k: list(pelis))
    d = c.get("/api/media/novedades").json()
    assert d["ok"] and d["secciones"]
    titulos = [x["titulo"] for s in d["secciones"] for x in s["items"]]
    assert "Anime falso" not in titulos and "Peli buena" in titulos
    r = c.get("/api/media/recomendaciones").json()
    assert r["ok"]


def test_tmdb_lista_quita_tertulias_y_poco_votadas(monkeypatch):
    from scrapers import tmdb

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [
                {"id": 1, "name": "Tertulia", "genre_ids": [10767], "vote_count": 999, "poster_path": "/a.jpg"},
                {"id": 2, "name": "Rara", "genre_ids": [18], "vote_count": 3, "poster_path": "/b.jpg"},
                {"id": 3, "name": "Buena", "genre_ids": [18], "vote_count": 500, "poster_path": "/c.jpg"},
            ]}
    monkeypatch.setattr(tmdb._session, "get", lambda *a, **k: R())
    out = tmdb.lista("/tv/on_the_air", "k", "tv", min_votos=150)
    assert [m.titulo for m in out] == ["Buena"]
