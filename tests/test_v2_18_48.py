"""v2.18.48: inicio (racha, lo que falta, mascota), cumpleaños, dirección corta, progreso apilado, extensión en Opera GX."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

import pytest

T = Path("templates")
S = Path("static")


@pytest.fixture
def cliente(db):
    from fastapi.testclient import TestClient

    import main
    return TestClient(main.app, client=("127.0.0.1", 1))


def test_recuerdo_del_anio(db):
    import regalos
    db.guardar_anime({"nombre": "Frieren", "imagen": "https://img/f.jpg", "estado_usuario": "viendo"})
    db.guardar_anime({"nombre": "Dandadan", "estado_usuario": "viendo"})
    for ep in range(1, 6):
        db.log_episode("Frieren", ep)
    db.log_episode("Dandadan", 1)
    r = regalos.recuerdo(datetime.date.today())
    assert r["episodios"] == 6 and r["titulos"] == 2
    assert r["top"]["nombre"] == "Frieren" and r["top"]["episodios"] == 5 and r["top"]["imagen"] == "https://img/f.jpg"
    # más de un año atrás no cuenta
    lejos = datetime.date.today() + datetime.timedelta(days=400)
    assert regalos.recuerdo(lejos)["episodios"] == 0


def test_api_regalos_prueba_trae_recuerdo(cliente):
    d = cliente.get("/api/regalos?prueba=1").json()
    assert "recuerdo" in d and d["recuerdo"]["episodios"] == 0
    assert cliente.get("/api/regalos").json().get("recuerdo") is None   # sin cumpleaños hoy


def test_felicitacion_para_todos_y_vista_previa():
    js = (S / "regalos.js").read_text(encoding="utf-8")
    assert "if (visto) return;" in js                      # antes, con Plus de pago y sin regalo no salía
    assert "#feliz-cumple" in js and "Soplar las velas" in js and "confeti(" in js
    assert "prefers-reduced-motion" in js


def test_pendientes_del_inicio(cliente, db, monkeypatch):
    import trakt
    d = cliente.get("/api/inicio/pendientes").json()
    assert "trakt" in [p["id"] for p in d["puntos"]]        # v2.18.50: Trakt en Production
    monkeypatch.setattr(trakt, "CLIENT_ID", "")
    d = cliente.get("/api/inicio/pendientes").json()
    ids = [p["id"] for p in d["puntos"]]
    assert ids[:5] == ["extension", "copia", "telegram", "tmdb", "anilist"]
    assert "trakt" not in ids                               # sin Client ID de Trakt no se ofrece
    assert d["hechos"] == 0 and d["total"] == len(ids)
    db.set_config("tmdb_api_key", "abc")
    db.set_config("extension_version", "1.22.0")
    d = cliente.get("/api/inicio/pendientes").json()
    hechos = {p["id"] for p in d["puntos"] if p["hecho"]}
    assert hechos == {"tmdb", "extension"} and d["hechos"] == 2
    assert all(p["ir"].startswith("/") for p in d["puntos"])


def test_inicio_sin_completados_con_racha_mascota_y_continuar_plegable():
    h = (T / "menu.html").read_text(encoding="utf-8")
    assert "T('c', hechos)" not in h                       # fuera «✓ 422 completados»
    assert "🔥 ${T(" not in h                              # la racha ya no es una pastilla
    assert 'id="panel-ini"' in h and "/api/inicio/pendientes" in h and "racha-llama" in h
    assert "/static/mascota.js" in h and "/static/mascota.svg" in h
    assert "aria-expanded" in h and "miraru_continuar_plegado" in h
    for l in ("es", "en", "fr", "de", "pt"):
        bloque = re.search(r"\n  " + l + r":\{(.*?)\},\n", h, re.S).group(1)
        for k in ("seguidos", "prepTit", "p_extension", "p_trakt", "ini", "plegar"):
            assert k + ":" in bloque, (l, k)


def test_al_final_y_arriba():
    h = (T / "index.html").read_text(encoding="utf-8")
    assert 'id="btn-al-final"' in h and "function irAlFinal" in h
    assert h.index('id="btn-compact"') < h.index('id="btn-al-final"') < h.index('id="btn-sel-mode"')
    assert 'id="to-top"' not in h
    c = (S / "customize.js").read_text(encoding="utf-8")
    assert "md-arriba" in c and "width:52px" in c and "alto / 2" in c


def test_progreso_apilado():
    h = (T / "index.html").read_text(encoding="utf-8")
    assert "function PanelProgreso" in h and "'pp-pila'" in h
    seguir = h[h.index("async function seguirTrabajo"):h.index("// ── Cargar datos")]
    assert "Progreso.nuevo(" in seguir and "Progreso.abrir(" not in seguir
    assert "#panel-progreso" not in h


def test_extension_se_abre_en_opera_gx(monkeypatch):
    import extension_local
    import navegadores
    navs = [{"id": "chrome", "nombre": "Google Chrome", "ruta": "C:/c.exe"},
            {"id": "operagx", "nombre": "Opera GX", "ruta": "C:/gx/launcher.exe"},
            {"id": "firefox", "nombre": "Firefox", "ruta": "C:/f.exe"}]
    monkeypatch.setattr(navegadores, "detectar", lambda: navs)
    monkeypatch.setattr(navegadores, "elegido", lambda: "")
    monkeypatch.setattr(navegadores, "predeterminado", lambda: "")
    orden = extension_local._orden_navegadores("operagx")
    assert orden[0] == ("Opera GX", "C:/gx/launcher.exe", "opera://extensions")
    assert all(n != "Firefox" for n, _, _ in orden)
    monkeypatch.setattr(navegadores, "elegido", lambda: "operagx")
    assert extension_local._orden_navegadores("")[0][0] == "Opera GX"


def test_guia_extension_por_navegador():
    h = (T / "index.html").read_text(encoding="utf-8")
    assert "function _extNavegador" in h and "opera://extensions" in h
    assert "/api/extension/preparar?navegador=" in h
    assert h.count('data-paso="') >= 4 and "ext-mock" in h


def test_direccion_corta(monkeypatch):
    import os
    antes = {k: os.environ.get(k) for k in ("ANIME_FROZEN_DIR", "ANIME_APP_DIR", "ANIME_DB_PATH", "ANIME_EMPAQUETADO")}
    import launcher
    for k, v in antes.items():       # launcher apunta a la carpeta del proyecto al importarse
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    monkeypatch.setattr(launcher, "puerto_en_uso", lambda p: True)
    launcher._run_servidor_corto()                         # ocupado: no hace nada ni rompe
    assert launcher.PUERTO_CORTO == 80
    monkeypatch.setattr(launcher, "puerto_en_uso", lambda p: False)
    monkeypatch.setitem(launcher._APP, "app", None)
    launcher._run_servidor_corto()                         # sin app cargada: tampoco
    c = (S / "customize.js").read_text(encoding="utf-8")
    assert 'location.protocol + "//" + NOMBRE;' in c and "miraru_ajustes_corta" in c


def test_cors_y_origen_admiten_miraru_localhost():
    import main
    import seguridad
    regex = [m for m in main.app.user_middleware if "allow_origin_regex" in m.kwargs][0].kwargs["allow_origin_regex"]
    assert re.match(regex, "http://miraru.localhost") and re.match(regex, "http://miraru.localhost:8765")
    assert seguridad.permitido("http://miraru.localhost") and seguridad.permitido("http://miraru.localhost:8765")


def test_continuar_viendo_plegable():
    h = (T / "index.html").read_text(encoding="utf-8")
    assert 'id="continuar-toggle"' in h and "function plegarContinuar" in h and "miraru_cv_plegado" in h
    assert "'▶ ' + _tr(MODO_MANGA" not in h


def test_corta_trae_los_ajustes_de_la_larga_tras_venir_de_127():
    """v2.18.49: tras el salto 127 → corta, la corta pasa por la larga a por sus ajustes (antes era else-if y no pasaba)."""
    c = (S / "customize.js").read_text(encoding="utf-8")
    i = c.index('if (h === NOMBRE && location.hash.indexOf("#__migrar=") === 0)')
    j = c.index('if (h === NOMBRE && !puerto && !noApp && localStorage.getItem("miraru_ajustes_corta")')
    assert i < j and "} else if (h === NOMBRE && !puerto" not in c[i:j + 20]
