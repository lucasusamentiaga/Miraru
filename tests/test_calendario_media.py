"""v2.18.38: calendario de Series y pelis (antes el enlace abría el de anime)."""
import datetime
import importlib

from fastapi.testclient import TestClient


def _media(db, titulo, tipo, tmdb, estado, estado_media="Returning Series", anio="2026"):
    db.guardar_media({"titulo": titulo, "tipo": tipo, "tmdb_id": tmdb, "estado_media": estado_media, "anio": anio})
    mid = next(m["id"] for m in db.listar_media() if m["titulo"] == titulo)
    db.actualizar_media(mid, {"estado_usuario": estado})


def test_proximos_7_dias_de_series_y_pelis(db):
    from routers import media
    db.set_config("tmdb_api_key", "k")
    hoy = datetime.date(2026, 12, 16)
    _media(db, "Severance", "serie", 1, "viendo")
    _media(db, "The Bear", "serie", 2, "pendiente")
    _media(db, "Terminada", "serie", 3, "pendiente", estado_media="Ended")      # no se consulta
    _media(db, "Vista", "serie", 4, "completado")                                # no se consulta
    _media(db, "Dune 3", "pelicula", 5, "pendiente")
    _media(db, "Lejos", "serie", 6, "viendo")
    pedidos = []

    def proximo(tmdb, tipo, key, lang):
        pedidos.append(tmdb)
        return {1: {"fecha": "2026-12-18", "temporada": 2, "episodio": 7, "total": 10, "imagen": "https://i/1"},
                2: {"fecha": "2026-12-16", "temporada": 4, "episodio": 1, "total": 10, "imagen": ""},
                5: {"fecha": "2026-12-18", "imagen": "https://i/5"},
                6: {"fecha": "2027-02-01", "temporada": 3, "episodio": 1, "total": 8}}.get(tmdb)
    d = media.calendario_media(hoy, proximo)
    assert sorted(pedidos) == [1, 2, 5, 6]
    assert d["total"] == 3 and list(d["dias"]) == ["2026-12-16", "2026-12-18"]
    sev, peli = d["dias"]["2026-12-18"]
    assert sev["nombre"] == "Severance" and sev["temporada"] == 2 and sev["episodio"] == 7 and sev["total_eps"] == 10
    assert peli["nombre"] == "Dune 3" and peli["tipo"] == "pelicula" and "episodio" not in peli


def test_sin_tmdb_lo_dice(db):
    from routers import media
    d = media.calendario_media(datetime.date(2026, 12, 16), lambda *a: None)
    assert d == {"dias": {}, "total": 0, "sin_tmdb": True}


def test_el_enlace_de_series_y_pelis_va_a_su_calendario(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        html = c.get("/peliculas").text
        assert 'href="/calendario?tipo=media"' in html and 'href="/calendario" class="pl-link"' not in html
        cal = c.get("/calendario").text
        assert "/api/media/calendario" in cal and 'id="cal-media"' in cal
        assert c.get("/api/media/calendario").json()["sin_tmdb"] is True


def test_recuadro_de_tmdb_en_los_5_idiomas(db):
    """v2.18.39: en portugués (y francés y alemán) el recuadro de conexión salía en inglés."""
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        html = c.get("/peliculas").text
    for frase in ("Conecte o The Movie Database (TMDB)", "Connecte The Movie Database (TMDB)",
                  "The Movie Database (TMDB) verbinden", "Cole sua Chave da API primeiro."):
        assert frase in html
