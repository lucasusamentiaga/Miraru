"""v2.18.18: avisos que llegan siempre (programados en ntfy, reintentos y registro)."""
from __future__ import annotations

import importlib
import time

import pytest


class _Ses:
    def __init__(self, codigo=200):
        self.enviados, self.codigo = [], codigo

    def post(self, url, json=None, timeout=None):
        self.enviados.append(json)
        if self.codigo is None:
            raise OSError("sin red")
        return type("R", (), {"status_code": self.codigo})()


@pytest.fixture
def main(db):
    import main as m
    importlib.reload(m)
    return m


def _frieren(db, vistos=3):
    db.guardar_anime({"nombre": "Frieren", "episodios_vistos": vistos, "estado_usuario": "viendo"})
    with db.get_conn() as conn:
        conn.execute("UPDATE animes SET notif_activa=1 WHERE nombre='Frieren'")
    db._invalidar_cache()


def test_programado_lleva_delay_y_se_registra(db):
    import avisos_movil
    avisos_movil.activar()
    s = _Ses()
    t = time.time() + 3600
    assert avisos_movil.enviar("Frieren", "Episodio 5", sesion=s, cuando=t)
    assert s.enviados[0]["delay"] == str(int(t))
    # Más allá de 3 días ntfy no lo guarda: se recorta
    avisos_movil.enviar("Frieren", "x", sesion=s, cuando=time.time() + 10 * 86400)
    assert int(s.enviados[1]["delay"]) <= time.time() + avisos_movil.MAX_RETRASO + 1
    reg = avisos_movil.registro()
    assert reg[-1]["canal"] == "movil (programado)" and reg[-1]["ok"]


def test_si_falla_se_reintenta(db):
    import avisos_movil
    avisos_movil.activar()
    assert not avisos_movil.enviar("Frieren", "Episodio 5", sesion=_Ses(None), cola=True)
    assert avisos_movil.pendientes_en_cola() == 1
    assert avisos_movil.reintentar_cola(sesion=_Ses(500)) == 0 and avisos_movil.pendientes_en_cola() == 1
    s = _Ses()
    assert avisos_movil.reintentar_cola(sesion=s) == 1 and avisos_movil.pendientes_en_cola() == 0
    assert "_t" not in s.enviados[0] and s.enviados[0]["title"] == "Frieren"


def test_programa_el_proximo_y_no_lo_repite(main, db, monkeypatch):
    import avisos_movil
    _frieren(db, vistos=4)
    avisos_movil.activar()
    llamadas = []
    monkeypatch.setattr(avisos_movil, "enviar", lambda t, x, **k: llamadas.append((t, x, k.get("cuando", 0))) or True)
    sale = time.time() + 2 * 86400
    monkeypatch.setattr(main, "_fetch_ultimos_episodios",
                        lambda activos: {"Frieren": {"next_ep": 5, "next_at": sale, "total": 12}})
    assert main._comprobar_nuevos_episodios() == []
    assert llamadas == [("Frieren", "Episodio 5 recién salido", sale + main._MARGEN_MOVIL)]
    assert main._movil_programados() == {"Frieren": 5}
    main._comprobar_nuevos_episodios()
    assert len(llamadas) == 1                       # ya estaba programado
    # Sale el 5 con el PC encendido: no se manda otra vez al móvil
    monkeypatch.setattr(main, "_fetch_ultimos_episodios",
                        lambda activos: {"Frieren": {"next_ep": 6, "next_at": time.time() + 30 * 86400, "total": 12}})
    monkeypatch.setattr(main, "_ultimo_emitido", lambda meta, now: 5)
    assert main._comprobar_nuevos_episodios() == [("Frieren", 5)]
    assert len(llamadas) == 1


def test_lejos_no_se_programa(main, db, monkeypatch):
    import avisos_movil
    _frieren(db, vistos=4)
    avisos_movil.activar()
    llamadas = []
    monkeypatch.setattr(avisos_movil, "enviar", lambda *a, **k: llamadas.append(a) or True)
    monkeypatch.setattr(main, "_fetch_ultimos_episodios",
                        lambda activos: {"Frieren": {"next_ep": 5, "next_at": time.time() + 6 * 86400, "total": 12}})
    main._comprobar_nuevos_episodios()
    assert llamadas == []


def test_arranque_de_serie_una_sola_vez(main, db, monkeypatch):
    import bandeja
    puesto = []
    monkeypatch.setattr(bandeja, "ES_WINDOWS", True)
    monkeypatch.setattr(bandeja, "en_paquete", lambda: False)
    monkeypatch.setattr(bandeja, "arranque_activo", lambda: False)
    monkeypatch.setattr(bandeja, "poner_arranque", lambda v: puesto.append(v) or v)
    main._arranque_por_defecto()
    main._arranque_por_defecto()
    assert puesto == [True]


def test_el_panel_ve_el_movil(main, db):
    from fastapi.testclient import TestClient

    import avisos_movil
    avisos_movil.activar()
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        m = c.get("/api/sistema/segundo-plano").json()["movil"]
        assert m["activo"] is True and m["programados"] == 0
        assert c.get("/api/notif/registro").json()["registro"] == []


def test_resumen_del_lunes_se_programa(main, db, monkeypatch):
    import datetime

    import avisos_movil
    avisos_movil.activar()
    # Sábado 12-12-2026 a las 12:00 → el lunes 14 a las 9:00 cabe en ntfy
    ahora = datetime.datetime(2026, 12, 12, 12, 0).timestamp()
    lunes = datetime.datetime(2026, 12, 14, 9, 0).timestamp()
    activos = [{"nombre": "Frieren"}, {"nombre": "Dandadan"}]
    info = {"Frieren": {"next_ep": 5, "next_at": lunes + 3600 * 30, "total": 6},     # martes
            "Dandadan": {"next_ep": 3, "next_at": ahora + 3600, "total": 12}}         # hoy y el sábado siguiente
    llamadas = []
    monkeypatch.setattr(avisos_movil, "enviar", lambda t, x, **k: llamadas.append((t, x, k["cuando"])) or True)
    assert main._semana_movil(activos, info, ahora) == "2026-51"
    titulo, texto, cuando = llamadas[0]
    assert cuando == lunes and titulo == "📅 Esta semana salen 2 episodios"
    assert "Martes: Frieren (5)" in texto and "Frieren (6)" not in texto and "Sábado: Dandadan (4)" in texto
    assert main._semana_movil(activos, info, ahora) is None          # no se repite
    # Sin nada que salga, no manda nada
    assert main._semana_en_emision([{"nombre": "X"}], {"X": {"next_ep": 0}}, 0, 1e12) == []


def test_silencio_de_noche(main, db, monkeypatch):
    monkeypatch.delenv("MIRARU_SIN_SILENCIO", raising=False)
    import datetime
    t = lambda h, m=0: datetime.datetime(2026, 12, 10, h, m).timestamp()   # noqa: E731
    s = main._silencio()
    assert s == {"activo": True, "desde": 0, "hasta": 8}
    assert main._en_silencio(t(3)) and not main._en_silencio(t(9))
    assert main._fin_silencio(t(3)) == t(8) and main._fin_silencio(t(12)) == t(12)
    # Cruzando la medianoche (23 → 7)
    s2 = {"activo": True, "desde": 23, "hasta": 7}
    assert main._en_silencio(t(23, 30), s2) and main._en_silencio(t(2), s2) and not main._en_silencio(t(7), s2)
    assert main._fin_silencio(t(23, 30), s2) == datetime.datetime(2026, 12, 11, 7).timestamp()
    db.set_config("avisos_silencio", '{"activo": false}')
    assert not main._en_silencio(t(3))


def test_de_noche_no_avisa_y_no_lo_pierde(main, db, monkeypatch):
    import avisos_movil
    _frieren(db, vistos=3)
    avisos_movil.activar()
    enviados = []
    monkeypatch.setattr(avisos_movil, "enviar", lambda t, x, **k: enviados.append((t, x, k)) or True)
    monkeypatch.setattr(main, "_fetch_ultimos_episodios",
                        lambda activos: {"Frieren": {"next_ep": 0, "next_at": 0, "total": 4}})
    monkeypatch.setattr(main, "_en_silencio", lambda ts, s=None: True)
    assert main._comprobar_nuevos_episodios() == [] and enviados == []
    monkeypatch.setattr(main, "_en_silencio", lambda ts, s=None: False)
    assert main._comprobar_nuevos_episodios() == [("Frieren", 4)]
    assert enviados[0][2]["secuencia"] == avisos_movil.secuencia_ep("Frieren", 4)


def test_programado_de_madrugada_llega_a_las_8(main, db, monkeypatch):
    monkeypatch.delenv("MIRARU_SIN_SILENCIO", raising=False)
    import datetime

    import avisos_movil
    _frieren(db, vistos=4)
    avisos_movil.activar()
    llamadas = []
    monkeypatch.setattr(avisos_movil, "enviar", lambda t, x, **k: llamadas.append((x, k)) or True)
    ahora = datetime.datetime(2026, 12, 10, 12, 0).timestamp()
    sale = datetime.datetime(2026, 12, 11, 2, 0).timestamp()
    main._programar_movil([{"nombre": "Frieren", "episodios_vistos": 4}], {"Frieren": {"next_ep": 5, "next_at": sale}}, {}, ahora)
    texto, k = llamadas[0]
    assert k["cuando"] == datetime.datetime(2026, 12, 11, 8, 0).timestamp() and "esta noche" in texto
    assert k["secuencia"] == avisos_movil.secuencia_ep("Frieren", 5)


def test_secuencia_va_en_el_cuerpo(db):
    import avisos_movil
    avisos_movil.activar()
    s = _Ses()
    avisos_movil.enviar("Frieren", "x", sesion=s, secuencia="ep-abc-5")
    assert s.enviados[0]["sequence_id"] == "ep-abc-5"
