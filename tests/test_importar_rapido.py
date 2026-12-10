"""v2.18.22: importar el historial de Netflix en segundos (y procesos masivos a ritmo)."""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def red(db, monkeypatch):
    """La red falsa con latencias reales (AniList 300 ms y 30 puntos/min, TMDB 150 ms)."""
    import equivalencias
    from scrapers import anilist as al
    from scrapers import tmdb
    from tests.red_falsa import RedFalsa, banco_netflix
    banco = banco_netflix()
    r = RedFalsa(banco["anilist"], banco["tmdb"], banco["fribb"])
    monkeypatch.setattr(al, "ANILIST_API", r.url + "/graphql")
    monkeypatch.setattr(al, "RITMO", al.Ritmo())            # el ritmo de verdad: 30 por minuto
    monkeypatch.setattr(tmdb, "BASE", r.url + "/3")
    monkeypatch.setattr(equivalencias, "URL", r.url + "/fribb.json")
    equivalencias.olvidar()
    db.set_config("tmdb_api_key", "clave-falsa")
    r.banco = banco
    yield r
    r.cerrar()


def _clasifica(r: dict) -> dict:
    return {**dict.fromkeys(r["anime"], "anime"), **dict.fromkeys(r["series"], "serie"),
            **dict.fromkeys(r["peliculas"], "pelicula")}


def test_historial_de_140_titulos_en_segundos_y_bien_repartido(red, db):
    import lectura
    pasos = []
    t0 = time.perf_counter()
    r = lectura.importar_netflix(red.banco["filas"], lambda i, n, t: pasos.append((i, n, t)), perfil="Lucas")
    primera = time.perf_counter() - t0
    # Antes: 514 s con esta misma red (medido). Ahora unos 8 s; margen para máquinas lentas.
    assert primera < 30, primera
    assert _clasifica(r) == red.banco["verdad"]               # los 142 bien (antes fallaban 2)
    assert r["fallos"] == 0
    assert red.cuenta["anilist_429"] == 0 and red.cuenta["anilist_puntos"] <= 20
    assert any(a["nombre"].startswith("Anime Serie 12") for a in db.listar_animes())   # TMDB con otro nombre
    assert len(pasos) == r["total"] == 142 and pasos[-1][0] == 142   # la barra llega al final
    # Lo guardado: episodios contados, temporadas de AniList y perfil
    s = next(m for m in db.listar_media() if m["titulo"] == "Serie Normal 00")
    assert s["episodios_vistos"] > 0 and s["estado_usuario"] == "viendo" and s["tmdb_id"]
    p = next(m for m in db.listar_media() if m["titulo"] == "Pelicula Normal 00")
    assert p["estado_usuario"] == "completado"
    a = db.obtener_anime("Anime Serie 00 Season 3")           # 3 temporadas: la última que viste
    assert a and a["anilist_id"] and a["episodios_vistos"] > 0
    assert db.obtener_anime("Anime Serie 05") or any(x["anilist_id"] for x in db.listar_animes()
                                                    if x["nombre"].startswith("Anime Serie 05"))
    perf = db.perfiles_origen()["Lucas"]
    assert len(perf["anime"]) == 33 and len(perf["media"]) == 109

    # Segunda vez: casi instantánea y sin preguntar a AniList
    for k in red.cuenta:
        red.cuenta[k] = 0
    t0 = time.perf_counter()
    r2 = lectura.importar_netflix(red.banco["filas"], perfil="Lucas")
    assert time.perf_counter() - t0 < 5
    assert red.cuenta["anilist"] == 0
    assert _clasifica(r2) == red.banco["verdad"]
    assert next(m for m in db.listar_media() if m["titulo"] == "Serie Normal 00")["episodios_vistos"] == s["episodios_vistos"]


def test_sin_clave_de_tmdb_sigue_funcionando_como_antes(db, monkeypatch):
    import lectura
    import streaming

    def resolver(serie, temporada, episodio, temporada_nombre="", post=None):
        if serie == "Frieren":
            return {"media": {"id": 9, "format": "TV", "episodes": 28, "title": {"romaji": "Frieren"},
                              "coverImage": {"large": ""}, "genres": [], "description": "", "isAdult": False},
                    "episodio": episodio, "local": None}
        return {"media": None, "episodio": 0, "local": None}
    monkeypatch.setattr(streaming, "resolver", resolver)
    r = lectura.importar_netflix([{"titulo": "Frieren: Temporada 1: Ep A"}, {"titulo": "Frieren: Temporada 1: Ep B"},
                                  {"titulo": "Arcane: Temporada 1: Uno"}, {"titulo": "Arcane: Temporada 2: Dos"},
                                  {"titulo": "El Irlandés"}],
                                 post=lambda q, v, timeout=15: {"Page": {"media": []}})
    assert r["anime"] == ["Frieren"] and r["series"] == ["Arcane"] and r["peliculas"] == ["El Irlandés"]
    arc = next(m for m in db.listar_media() if m["titulo"] == "Arcane")
    assert arc["episodios_vistos"] == 2


def test_si_anilist_no_contesta_no_se_apunta_como_no_anime(db, monkeypatch):
    """Un fallo de red no puede dejar guardado «esto no es anime» para siempre."""
    import lectura

    def post(q, v, timeout=15):
        raise ConnectionError("sin red")
    r = lectura.importar_netflix([{"titulo": "Frieren: Temporada 1: A"}], post=post)
    assert r["series"] == ["Frieren"]                    # como antes: a Series y pelis
    assert "S|frieren" not in lectura._no_anime()        # pero la próxima vez se vuelve a mirar


def test_ritmo_espera_lo_justo_y_obedece_al_429(monkeypatch):
    from scrapers import anilist as al
    r = al.Ritmo(limite=5, ventana=1.0, margen=0)
    t0 = time.perf_counter()
    for _ in range(5):
        r.gastar()
    assert time.perf_counter() - t0 < 0.1             # con cupo, sin esperas
    assert 0 < r.espera() <= 1.0
    r.gastar()                                         # el sexto espera a que se libere uno
    assert 0.8 < time.perf_counter() - t0 < 1.6
    r.castigo(0.5)
    assert 0.3 < r.espera() <= 0.5
    r.segun_aniList(0)
    assert r.espera() > 0


def test_coste_de_una_consulta_de_anilist():
    import streaming
    from scrapers import anilist as al
    assert al.coste_consulta(streaming.QUERY_BUSCAR) == 1
    assert al.coste_consulta(streaming.QUERY_IDS) == 1
    q = "query { a: Page(perPage: 5) { media { id } } b: Page(perPage: 5) { media { id } } }"
    assert al.coste_consulta(q) == 2


def test_post_espera_retry_after_y_reintenta(monkeypatch):
    from scrapers import anilist as al

    class Resp:
        def __init__(self, codigo, cab):
            self.status_code, self.headers = codigo, cab

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

        def json(self):
            return {"data": {"ok": 1}}
    respuestas = [Resp(429, {"Retry-After": "1"}), Resp(200, {"X-RateLimit-Remaining": "20"})]
    monkeypatch.setattr(al._session, "post", lambda *a, **k: respuestas.pop(0))
    monkeypatch.setattr(al, "RITMO", al.Ritmo(limite=30, ventana=60))
    t0 = time.perf_counter()
    assert al._post("query { Page { id } }", {}) == {"ok": 1}
    assert 0.8 < time.perf_counter() - t0 < 3


def test_anilist_ya_no_reintenta_el_429_por_su_cuenta():
    """urllib3 dormía 60 s hasta tres veces y luego el título pasaba por «no anime»."""
    from scrapers import anilist as al
    reintento = al._session.get_adapter("https://graphql.anilist.co").max_retries
    assert not reintento.is_retry("POST", 429, True)
    assert reintento.is_retry("POST", 503, False)


def test_equivalencias_reducidas():
    import equivalencias
    m = equivalencias._reducir([
        {"anilist_id": 16498, "themoviedb_id": {"tv": 1429}, "season": {"tmdb": 1}},
        {"anilist_id": 20958, "themoviedb_id": {"tv": 1429}, "season": {"tmdb": 2}},
        {"anilist_id": 199, "themoviedb_id": {"movie": 129}},
        {"anilist_id": 5}, "basura"])
    assert equivalencias.anilist_de(1429, "serie", m) == [(16498, 1), (20958, 2)]
    assert equivalencias.anilist_de(129, "pelicula", m) == [(199, None)]
    assert equivalencias.anilist_de(1, "serie", m) == []
    m2 = equivalencias._reducir([{"anilist_id": 199, "themoviedb_id": {"movie": [129]}}])   # formato real de Fribb
    assert equivalencias.anilist_de(129, "pelicula", m2) == [(199, None)]


def test_sin_equivalencias_no_se_rompe(db):
    import equivalencias
    assert equivalencias.cargar() == {}                # sin red (conftest): mapa vacío, sin fallar


def test_en_paralelo_en_orden_y_con_tope():
    import threading

    import core
    vivos, maximo, lock = [0], [0], threading.Lock()

    def f(x):
        with lock:
            vivos[0] += 1
            maximo[0] = max(maximo[0], vivos[0])
        time.sleep(0.02)
        with lock:
            vivos[0] -= 1
        if x == 3:
            raise ValueError("tres")
        return x * 2
    out = core.en_paralelo(f, range(10), a_la_vez=3)
    assert out[:3] == [0, 2, 4] and isinstance(out[3], ValueError) and out[9] == 18
    assert maximo[0] <= 3


def test_animeav1_pide_a_anilist_por_mal_de_golpe(db):
    """v2.18.22: los nuevos de AnimeAV1 se piden a AniList en una sola consulta."""
    import animeav1_sync as s
    from scrapers.base import AnimeData
    from tests.test_animeav1 import SesionFalsa
    db.set_config("animeav1_cookie", "sid=ok")
    entradas = [{"status": 2, "episode": 12, "media": {"id": 100 + i, "slug": f"n{i}", "title": f"Nuevo {i}"}}
                for i in range(40)]
    medias = {f"n{i}": {"id": 100 + i, "malId": 5000 + i, "title": f"Nuevo {i}", "episodesCount": 12,
                        "category": {"slug": "tv-anime"}, "status": 0} for i in range(40)}

    class AniListLote:
        llamadas = 0
        sueltas = 0

        def buscar_por_mals(self, ids):
            AniListLote.llamadas += 1
            return {m: AnimeData(f"Anime {m}", 12, "", [], "", "anilist", "", anilist_id=m) for m in ids}

        def buscar_por_mal(self, mal):
            AniListLote.sueltas += 1
            return None
    r = s.pull(s=SesionFalsa(entradas=entradas, medias=medias), anilist=AniListLote(), sleep=lambda *_: None)
    assert r["added"] == 40 and r["errors"] == 0
    assert AniListLote.llamadas == 1 and AniListLote.sueltas == 0
    assert db.obtener_anime("Anime 5000")["anilist_id"] == 5000


def test_esperar_cupo_no_duerme_si_hay_sitio(monkeypatch):
    from scrapers import anilist as al
    monkeypatch.setattr(al, "RITMO", al.Ritmo(limite=3, ventana=60, margen=0))
    dormido = []
    al.esperar_cupo(2, dormido.append)
    assert dormido == []
    al.RITMO.gastar(3)
    al.esperar_cupo(1, dormido.append, tope=3)
    assert dormido and sum(dormido) <= 3.5          # esperó (sin pasarse del tope)


def test_busqueda_de_la_persona_no_se_queda_un_minuto_esperando(monkeypatch):
    from scrapers import anilist as al
    monkeypatch.setattr(al, "RITMO", al.Ritmo(limite=2, ventana=60, margen=0))
    al.RITMO.gastar(2)
    monkeypatch.setattr(al._session, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debía pedir")))
    t0 = time.perf_counter()
    assert al.AniListScraper().buscar("Frieren") is None
    assert time.perf_counter() - t0 < 1


def test_duplicados_de_netflix_y_quitarlos(db, monkeypatch):
    """v2.18.25: anime que quedó en «Series y pelis» (por equivalencia o por nombre)."""
    from fastapi.testclient import TestClient

    import equivalencias
    import main
    monkeypatch.setattr(equivalencias, "cargar", lambda descargar=True: {"tv": {"777": [[16498, 1]]}, "movie": {}})
    db.guardar_anime({"nombre": "Shingeki no Kyojin", "anilist_id": 16498})
    db.guardar_anime({"nombre": "Beastars", "anilist_id": 0})
    db.guardar_media({"titulo": "Ataque a los titanes", "tipo": "serie", "tmdb_id": 777})
    db.guardar_media({"titulo": "BEASTARS", "tipo": "serie", "tmdb_id": 1})
    db.guardar_media({"titulo": "Stranger Things", "tipo": "serie", "tmdb_id": 66732})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    dup = c.get("/api/netflix/duplicados").json()["duplicados"]
    assert {(d["titulo"], d["anime"]) for d in dup} == {("Ataque a los titanes", "Shingeki no Kyojin"), ("BEASTARS", "Beastars")}
    monkeypatch.setattr(main, "_crear_backup_disco", lambda: "copia.zip")
    otro = next(m["id"] for m in db.listar_media() if m["titulo"] == "Stranger Things")
    r = c.post("/api/netflix/duplicados/quitar", json={"ids": [d["id"] for d in dup] + [otro]}).json()
    assert r == {"quitados": 2, "copia": "copia.zip"}
    assert [m["titulo"] for m in db.listar_media()] == ["Stranger Things"]      # lo que no es duplicado no se toca
    assert len(db.listar_animes()) == 2
