"""v2.17: revisionados, temporadas nuevas de lo completado y fechas de episodios."""
import importlib

from fastapi.testclient import TestClient

from scrapers import AnimeData


def _cliente():
    import main
    importlib.reload(main)
    return main, TestClient(main.app, client=("127.0.0.1", 1))


def test_revisionados_se_guardan_con_limites(db):
    main, c = _cliente()
    db.guardar_anime({"nombre": "Frieren", "capitulos": "28", "estado_usuario": "completado"})
    assert c.patch("/api/animes/Frieren", json={"revisionados": 2}).status_code == 200
    assert db.obtener_anime("Frieren")["revisionados"] == 2
    assert c.patch("/api/animes/Frieren", json={"revisionados": -1}).status_code == 422
    assert c.patch("/api/animes/Frieren", json={"revisionados": 500}).status_code == 422
    slim = c.get("/api/animes/slim").json()["animes"]
    assert slim[0]["revisionados"] == 2


def test_corregir_la_fecha_de_un_episodio(db):
    main, c = _cliente()
    db.guardar_anime({"nombre": "Dandadan", "capitulos": "12"})
    c.post("/api/animes/Dandadan/plus1")
    c.post("/api/animes/Dandadan/plus1")
    eps = c.get("/api/animes/Dandadan/episodios-vistos").json()["episodios"]
    assert [e["episodio"] for e in eps] == [2, 1]
    assert c.post("/api/animes/Dandadan/episodios-vistos", json={"episodio": 1, "fecha": "2024-03-09"}).json()["ok"]
    eps = {e["episodio"]: e["fecha"] for e in c.get("/api/animes/Dandadan/episodios-vistos").json()["episodios"]}
    assert eps[1].startswith("2024-03-09 ") and len(eps[1]) == 19
    # Uno que no estaba apuntado, se apunta con esa fecha.
    c.post("/api/animes/Dandadan/episodios-vistos", json={"episodio": 7, "fecha": "2024-03-10"})
    assert db.episodios_vistos_log("Dandadan")[0] == {"episodio": 7, "fecha": "2024-03-10 12:00:00"}
    assert c.post("/api/animes/Dandadan/episodios-vistos", json={"episodio": 1, "fecha": "2999-01-01"}).status_code == 400
    assert c.post("/api/animes/Nadie/episodios-vistos", json={"episodio": 1, "fecha": "2024-01-01"}).status_code == 404


def test_cabecera_con_menu_mas_y_series_y_pelis(db):
    main, c = _cliente()
    html = c.get("/app").text
    for falta in ('id="btn-menu-movil"', 'class="header-utils"', 'class="header-settings"', 'id="export-menu"', ">No Anime<",
                  'id="btn-watchfolder"', 'id="modal-watchfolder"', 'id="btn-theme"', 'id="btn-random"',
                  "animeAleatorio("):
        assert falta not in html, falta
    menu = html.split('id="menu-mas"')[1].split("</header>")[0]
    for id_ in ("btn-sync", "btn-anilist", "btn-copia", "btn-extension", "btn-navegador", "btn-reporte"):
        assert f'id="{id_}"' in menu, id_
    # v2.18.16: el idioma, en la cabecera (fuera de «Más»)
    assert 'id="lang-sel"' not in menu and 'class="h-idioma"' in html
    assert "Series y pelis" in html and "¿Ya llevas tu lista en AniList o MyAnimeList?" in html


def test_conectar_anilist_con_la_app_de_miraru(db, monkeypatch):
    import anilist_sync
    main, c = _cliente()
    monkeypatch.setattr(anilist_sync, "MIRARU_CLIENT_ID", 0)
    assert c.get("/api/anilist/app").json() == {"url": ""}          # sin app: método antiguo
    monkeypatch.setattr(anilist_sync, "MIRARU_CLIENT_ID", 12345)
    assert c.get("/api/anilist/app").json()["url"] == (
        "https://anilist.co/api/v2/oauth/authorize?client_id=12345&response_type=token")
    pagina = c.get("/anilist/conectado").text
    assert "access_token" in pagina and "/api/anilist/token" in pagina
    monkeypatch.setattr(anilist_sync, "fetch_viewer", lambda t: {"id": 7, "name": "lucas"} if t == "x" * 30 else {})
    assert c.post("/api/anilist/token", json={"token": "y" * 30}).status_code == 400
    r = c.post("/api/anilist/token", json={"token": "x" * 30}).json()
    assert r["username"] == "lucas" and anilist_sync.get_connection_info()["connected"]
