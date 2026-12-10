"""v2.18.23: avisos modernos de Windows con botón «Marcar ep N como visto»."""
from __future__ import annotations

import sys
import urllib.parse

import pytest


@pytest.fixture
def cliente(db):
    from fastapi.testclient import TestClient

    import main
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c


def test_xml_del_aviso_con_botones_y_portada(db, tmp_path):
    import toast_windows as tw
    img = tmp_path / "p.jpg"
    img.write_bytes(b"x" * 600)
    x = tw.xml_aviso('📺 Frieren & "amigos" <2>', "Episodio 5 disponible", tw.enlace("abrir", u="/app#mas1=Frieren"),
                     [("Marcar ep 5 como visto", tw.enlace("visto", nombre="Frieren & co", ep=5)),
                      ("Abrir su ficha", tw.enlace("abrir", u="/app#anime=Frieren"))], imagen=str(img))
    from xml.dom import minidom
    d = minidom.parseString(x)                       # XML válido aunque el título lleve & " < >
    acciones = d.getElementsByTagName("action")
    assert [a.getAttribute("content") for a in acciones] == ["Marcar ep 5 como visto", "Abrir su ficha"]
    assert all(a.getAttribute("activationType") == "protocol" for a in acciones)
    assert acciones[0].getAttribute("arguments").startswith("miraru://visto?")
    assert "k=" + urllib.parse.quote(tw.clave()) in acciones[0].getAttribute("arguments").replace("%2D", "-")
    assert d.getElementsByTagName("image")[0].getAttribute("src").startswith("file:")
    assert d.getElementsByTagName("text")[0].firstChild.data == '📺 Frieren & "amigos" <2>'


def test_el_enlace_se_lee_igual_en_el_otro_lado(db):
    import miraru_url
    import toast_windows as tw
    d = miraru_url.leer(tw.enlace("visto", nombre="Kaiju No. 8 & Co?", ep=12))
    assert d == {"accion": "visto", "nombre": "Kaiju No. 8 & Co?", "ep": "12", "k": tw.clave()}
    assert miraru_url.leer("https://evil/visto?k=1") == {}
    assert miraru_url.leer("miraru://borrar-todo?k=1") == {}


def test_la_clave_no_cambia_y_se_comprueba(db):
    import toast_windows as tw
    k = tw.clave()
    assert len(k) >= 20 and tw.clave() == k
    assert tw.clave_valida(k) and not tw.clave_valida("") and not tw.clave_valida(k + "x")


def test_marcar_desde_el_aviso(cliente, db, monkeypatch):
    import bandeja
    import toast_windows as tw
    avisos = []
    monkeypatch.setattr(bandeja, "avisar", lambda *a, **k: avisos.append(a) or True)
    db.guardar_anime({"nombre": "Frieren", "anilist_id": 1, "capitulos": "28", "episodios_vistos": 4,
                      "estado_usuario": "viendo"})
    k = tw.clave()
    assert cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Frieren", "ep": "5", "k": "mala"}).status_code == 403
    r = cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Frieren", "ep": "5", "k": k}).json()
    assert r == {"ok": True, "episodios_vistos": 5}
    assert db.obtener_anime("Frieren")["episodios_vistos"] == 5
    # Pulsar otra vez el mismo botón no suma otro episodio
    r = cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Frieren", "ep": "5", "k": k}).json()
    assert r["ya"] is True and db.obtener_anime("Frieren")["episodios_vistos"] == 5
    # Un aviso viejo (ep 3) con el anime ya en el 5: no toca nada
    assert cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Frieren", "ep": "3", "k": k}).json()["ya"]
    # Un aviso del ep 9 yendo por el 5: no salta episodios, pide abrir la ficha
    r = cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Frieren", "ep": "9", "k": k}).json()
    assert r["ok"] is False and db.obtener_anime("Frieren")["episodios_vistos"] == 5
    assert cliente.post("/api/toast/accion", json={"accion": "visto", "nombre": "Nadie", "ep": "1", "k": k}).status_code == 404
    import time
    time.sleep(0.2)
    assert any("Episodio 5 marcado" in a[1] for a in avisos)


def test_abrir_y_ping_desde_el_aviso(cliente, db, monkeypatch):
    import bandeja
    import toast_windows as tw
    abiertos = []
    monkeypatch.setitem(bandeja._estado, "abrir", abiertos.append)
    k = tw.clave()
    cliente.post("/api/toast/accion", json={"accion": "abrir", "u": "/app#anime=Frieren", "k": k})
    cliente.post("/api/toast/accion", json={"accion": "abrir", "u": "//evil.com", "k": k})
    assert abiertos == ["/app#anime=Frieren", "/app"]                # nunca otra web
    assert cliente.post("/api/toast/accion", json={"accion": "ping", "k": k}).json()["ok"]
    assert int(db.get_config("toast_ultimo_ping")) > 0


def test_solo_desde_este_pc(db):
    from fastapi.testclient import TestClient

    import main
    import toast_windows as tw
    with TestClient(main.app, client=("192.168.1.50", 1)) as c:
        r = c.post("/api/toast/accion", json={"accion": "ping", "k": tw.clave()})
    assert r.status_code == 403


def test_el_daemon_manda_el_episodio_con_su_numero(db, monkeypatch):
    import bandeja
    import main
    hechos = []
    monkeypatch.setattr(bandeja, "avisar_episodio", lambda *a: hechos.append(a) or True)
    monkeypatch.setattr(main._time, "sleep", lambda s: None)
    main._avisar_windows([("📺 Frieren", "Episodio 5 disponible", "Frieren", 5, "https://img/f.jpg")])
    assert hechos == [("Frieren", 5, "📺 Frieren", "Episodio 5 disponible", "https://img/f.jpg")]


def test_sin_avisos_modernos_cae_al_globo(db, monkeypatch):
    """Fuera de Windows (o en la Store) no hay avisos modernos: se usa el de antes."""
    import bandeja
    import toast_windows as tw
    assert tw.disponible() is (sys.platform == "win32" and not bandeja.en_paquete())
    globos = []
    monkeypatch.setattr(bandeja, "avisar", lambda *a, **k: globos.append((a, k)) or False)
    bandeja.avisar_episodio("Frieren", 5, "t", "Episodio 5 disponible")
    if sys.platform != "win32":
        assert globos and globos[0][1]["url"] == "/app#mas1=Frieren"


def test_protocolo_lanza_el_script_con_el_puerto():
    import toast_windows as tw
    orden = tw.orden_protocolo(8765)
    assert "miraru_url.py" in orden and '"%1"' in orden and orden.endswith("--puerto 8765")


def test_el_script_si_miraru_esta_cerrado_lo_abre_y_reintenta(monkeypatch):
    import urllib.error

    import miraru_url
    llamadas, abierto = [], []

    def post(puerto, datos, timeout=8):
        llamadas.append(datos)
        if len(llamadas) == 1:
            raise urllib.error.URLError("cerrado")
        return {"ok": True}
    monkeypatch.setattr(miraru_url, "_post", post)
    monkeypatch.setattr(miraru_url, "_abrir_miraru", lambda: abierto.append(1))
    monkeypatch.setattr(miraru_url.urllib.request, "urlopen", lambda *a, **k: __import__("contextlib").nullcontext())
    monkeypatch.setattr(miraru_url.time, "sleep", lambda s: None)
    assert miraru_url.main(["miraru://ping?k=abc", "--puerto", "9999"]) == 0
    assert abierto == [1] and len(llamadas) == 2 and llamadas[0] == {"accion": "ping", "k": "abc"}
    assert miraru_url.main(["nada"]) == 2


def test_panel_dice_si_windows_tiene_los_avisos_apagados(cliente, monkeypatch):
    import toast_windows as tw
    monkeypatch.setattr(tw, "notificaciones_apagadas", lambda: "todas")
    e = cliente.get("/api/sistema/segundo-plano").json()
    assert e["notif_windows_apagadas"] == "todas" and "avisos_modernos" in e


def test_store_declara_el_protocolo_y_usa_su_identidad(db, monkeypatch):
    """v2.18.25: la versión de la Store también tiene avisos modernos."""
    import build_msix
    import toast_windows as tw
    xml = build_msix.generar_manifiesto("123Lucas.Miraru", "CN=ABC-123", "Lucas", "2.18.25.0")
    assert 'Category="windows.protocol"' in xml and '<uap:Protocol Name="miraru">' in xml
    from xml.dom import minidom
    minidom.parseString(xml)
    monkeypatch.setattr(tw, "_en_paquete", lambda: True)
    assert tw.registrar() is (sys.platform == "win32")          # sin registro: lo da el paquete
    assert tw.aumid() == tw.AUMID or tw.aumid().endswith("!Miraru")


def test_el_exe_atiende_la_direccion_miraru(monkeypatch):
    """En la Store, Windows abre el .exe con «miraru://…» como argumento."""
    import os
    for k in ("ANIME_APP_DIR", "ANIME_DB_PATH", "ANIME_FROZEN_DIR", "ANIME_EMPAQUETADO"):   # launcher las cambia al importarse
        if k in os.environ:
            monkeypatch.setenv(k, os.environ[k])
        else:
            monkeypatch.delenv(k, raising=False)
    import launcher
    import miraru_url
    pedidos = []
    monkeypatch.setattr(miraru_url, "main", lambda argv: pedidos.append(argv) or 0)
    monkeypatch.setattr(sys, "argv", ["AnimeTracker.exe", "miraru://ping?k=abc"])
    with pytest.raises(SystemExit):
        launcher.main()
    assert pedidos == [["miraru://ping?k=abc"]]
