"""v2.18.38: Trakt (red simulada: nada sale a Internet)."""
import importlib
import json
import time

import pytest
from fastapi.testclient import TestClient

import trakt


class Resp:
    def __init__(self, status=200, datos=None):
        self.status_code = status
        self._d = datos if datos is not None else {}
        self.content = json.dumps(self._d).encode()

    def json(self):
        return self._d


class SesionFalsa:
    """Contesta según (método, ruta) y apunta lo que se pidió."""

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.pedidas = []

    def _r(self, metodo, url, json=None, headers=None, timeout=None):
        assert ("/oauth/" in url) == url.startswith(trakt.AUTH), url   # OAuth en auth.trakt.tv
        if "/oauth/" in url:
            assert "client_secret" not in (json or {})                   # nunca desde el escritorio
        ruta = url.replace(trakt.API, "").replace(trakt.AUTH, "")
        self.pedidas.append((metodo, ruta, json, headers or {}))
        r = self.respuestas.get((metodo, ruta))
        if callable(r):
            return r(json)
        return r or Resp(404)

    def request(self, metodo, url, **kw):
        return self._r(metodo, url, **kw)

    def post(self, url, **kw):
        return self._r("POST", url, **kw)


@pytest.fixture
def red(db, monkeypatch):
    s = SesionFalsa({})
    monkeypatch.setattr(trakt, "_sesion", lambda: s)
    monkeypatch.setattr(trakt, "CLIENT_ID", "cid")
    monkeypatch.setattr(trakt, "arrancar", lambda: None)       # sin hilos en los tests
    trakt._estado.update({"codigo": None, "silencio": 0, "error": "", "enviados": 0})
    trakt._rev_cache.update({"de": None, "rev": {}})
    return s


def _conectar(db):
    db.set_config("trakt_tokens", json.dumps({"access_token": "tok", "refresh_token": "ref",
                                              "caduca": time.time() + 86400, "usuario": "lucas"}))


def test_absoluto_a_temporada():
    t = [[1, 24], [2, 12]]
    assert trakt.absoluto_a_temporada(5, t) == (1, 5)
    assert trakt.absoluto_a_temporada(30, t) == (2, 6)
    assert trakt.absoluto_a_temporada(37, t) is None


def test_reverso_marca_partes_de_una_misma_temporada():
    rev = trakt._reverso({"tv": {"100": [[11, 1], [12, 2], [13, 2]]}, "movie": {"7": [20]}})
    assert rev[11] == ("tv", 100, 1, [11])
    assert rev[13] == ("tv", 100, 2, [12, 13])
    assert rev[20] == ("movie", 7)


def test_device_flow_guarda_tokens_y_usuario(red, db):
    red.respuestas[("POST", "/oauth/device/code")] = Resp(200, {
        "device_code": "dev", "user_code": "ABCD1234", "verification_url": "https://trakt.tv/activate",
        "expires_in": 600, "interval": 1})
    llamadas = {"n": 0}

    def token(_):
        llamadas["n"] += 1
        return Resp(400) if llamadas["n"] == 1 else Resp(200, {
            "access_token": "tok", "refresh_token": "ref", "expires_in": 86400, "created_at": time.time()})
    red.respuestas[("POST", "/oauth/device/token")] = token
    red.respuestas[("GET", "/users/settings")] = Resp(200, {"user": {"username": "lucas"}})
    import threading
    monkey_hilos = []
    orig = threading.Thread

    class HiloQuieto(orig):
        def start(self):
            monkey_hilos.append(self)
    trakt.threading.Thread = HiloQuieto
    try:
        r = trakt.empezar_conexion()
    finally:
        trakt.threading.Thread = orig
    assert r["ok"] and r["codigo"] == "ABCD1234"
    assert trakt.estado()["codigo"]["codigo"] == "ABCD1234"
    assert trakt._esperar_aprobacion(trakt._estado["codigo"], dormir=lambda s: None) is True
    e = trakt.estado()
    assert e["conectado"] and e["usuario"] == "lucas" and e["codigo"] is None


def test_codigo_rechazado_da_error(red, db):
    cod = {"device_code": "d", "user_code": "X", "url": "u", "intervalo": 1, "caduca": time.time() + 60}
    trakt._estado["codigo"] = cod
    red.respuestas[("POST", "/oauth/device/token")] = Resp(418)
    assert trakt._esperar_aprobacion(cod, dormir=lambda s: None) is False
    assert "Rechazaste" in trakt.estado()["error"] and not trakt.conectado()


def test_episodio_de_anime_va_a_trakt_una_sola_vez(red, db, monkeypatch):
    _conectar(db)
    import equivalencias
    monkeypatch.setattr(equivalencias, "cargar", lambda *a, **k: {"tv": {"209867": [[154587, 1]]}, "movie": {}})
    db.guardar_anime({"nombre": "Frieren", "anilist_id": 154587, "capitulos": "28", "tipo": "anime"})
    db.log_episode("Frieren", 5)
    db.log_episode("Frieren", 5)                   # repetido: no se manda otra vez
    assert len(trakt._cola()) == 1
    red.respuestas[("POST", "/sync/history")] = Resp(201, {"added": {"episodes": 1, "movies": 0}})
    trakt.enviar_cola()
    _, ruta, cuerpo, cab = red.pedidas[-1]
    assert ruta == "/sync/history" and cab["Authorization"] == "Bearer tok" and cab["trakt-api-key"] == "cid"
    assert cuerpo["shows"][0]["ids"] == {"tmdb": 209867}
    assert cuerpo["shows"][0]["seasons"] == [{"number": 1, "episodes": [{"number": 5, "watched_at": cuerpo["shows"][0]["seasons"][0]["episodes"][0]["watched_at"]}]}]
    assert trakt._cola() == []


def test_parte_2_suma_los_episodios_de_la_parte_1(red, db, monkeypatch):
    _conectar(db)
    import equivalencias
    monkeypatch.setattr(equivalencias, "cargar", lambda *a, **k: {"tv": {"500": [[1, 3], [2, 3]]}, "movie": {}})
    db.guardar_anime({"nombre": "Parte 1", "anilist_id": 1, "capitulos": "12", "tipo": "anime"})
    db.guardar_anime({"nombre": "Parte 2", "anilist_id": 2, "capitulos": "11", "tipo": "anime"})
    assert trakt.item_anime("Parte 2", 4) == {"tipo": "ep", "tmdb": 500, "t": 3, "e": 16}
    db.eliminar_anime("Parte 1")                   # sin la parte 1 no se sabe: no se manda
    assert trakt.item_anime("Parte 2", 4) is None


def test_sin_temporada_cuenta_con_las_de_trakt(red, db, monkeypatch):
    _conectar(db)
    red.respuestas[("GET", "/search/tmdb/42?type=show")] = Resp(200, [{"show": {"ids": {"trakt": 9}}}])
    red.respuestas[("GET", "/shows/9/seasons?extended=full")] = Resp(200, [
        {"number": 0, "episode_count": 3}, {"number": 1, "episode_count": 12}, {"number": 2, "episode_count": 12}])
    cuerpo = trakt._historia([{"tipo": "abs", "tmdb": 42, "n": 14, "cuando": "x"}])
    assert cuerpo["shows"][0]["seasons"] == [{"number": 2, "episodes": [{"number": 2, "watched_at": "x"}]}]


def test_nada_se_manda_sin_conectar_apagado_o_importando(red, db):
    trakt.visto_peli(603)
    assert trakt._cola() == []                     # sin conectar
    _conectar(db)
    with trakt.silencio():
        trakt.visto_peli(603)
    assert trakt._cola() == []                     # importando
    db.set_config("trakt_enviar", "0")
    trakt.visto_peli(603)
    assert trakt._cola() == []                     # apagado
    db.set_config("trakt_enviar", "1")
    trakt.visto_peli(603)
    assert trakt._cola()[0]["tmdb"] == 603


def test_fallo_de_red_deja_la_cola(red, db):
    _conectar(db)
    trakt.visto_peli(603)
    red.respuestas[("POST", "/sync/history")] = Resp(503)
    with pytest.raises(OSError):
        trakt.enviar_cola()
    assert len(trakt._cola()) == 1


def test_token_caducado_se_renueva(red, db):
    db.set_config("trakt_tokens", json.dumps({"access_token": "viejo", "refresh_token": "ref",
                                              "caduca": time.time() - 10, "usuario": "lucas"}))
    red.respuestas[("POST", "/oauth/token")] = Resp(200, {"access_token": "nuevo", "refresh_token": "r2",
                                                         "expires_in": 86400, "created_at": time.time()})
    assert trakt._token_vigente() == "nuevo"
    assert json.loads(db.get_config("trakt_tokens"))["usuario"] == "lucas"


def test_historial_con_forma_de_netflix():
    import lectura
    e = trakt.entradas_historial(
        [{"show": {"title": "Frieren: Beyond Journey's End"}, "seasons": [
            {"number": 1, "episodes": [{"number": 1, "last_watched_at": "2026-12-01T10:00:00.000Z"},
                                       {"number": 2, "last_watched_at": "2026-12-02T10:00:00.000Z"}]},
            {"number": 0, "episodes": [{"number": 1}]}]}],
        [{"movie": {"title": "Your Name."}, "last_watched_at": "2026-11-30T10:00:00.000Z"}])
    g = lectura.agrupar(e)
    f = g["Frieren: Beyond Journey's End"]
    assert not f["pelicula"] and len(f["temporadas"][1]) == 2 and f["fecha"] == "2026-12-02"
    assert g["Your Name."]["pelicula"]


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c


def test_api_sin_app_no_se_ofrece(cliente, monkeypatch):
    monkeypatch.setattr(trakt, "CLIENT_ID", "")
    e = cliente.get("/api/trakt").json()
    assert e["disponible"] is False and e["conectado"] is False
    assert cliente.post("/api/trakt/conectar").status_code == 409


def test_api_peli_marcada_a_mano_va_a_trakt(cliente, red, db):
    _conectar(db)
    db.guardar_media({"titulo": "Matrix", "tipo": "pelicula", "tmdb_id": 603})
    mid = db.listar_media()[0]["id"]
    assert cliente.patch(f"/api/media/{mid}", json={"estado_usuario": "completado"}).status_code == 200
    assert trakt._cola()[0] == {**trakt._cola()[0], "tipo": "peli", "tmdb": 603}
    assert cliente.post("/api/trakt/ajustes", json={"enviar": False}).json()["enviar"] is False
