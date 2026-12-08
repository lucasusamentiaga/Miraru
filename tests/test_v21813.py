"""v2.18.13: tu semana, lo que tienes a medias, webs bloqueadas, copias viejas y caché de búsqueda."""
import datetime as dt
import os
import time

from fastapi.testclient import TestClient


def _anime(db, nombre, estado="viendo", vistos=3, caps="12", **k):
    with db.get_conn() as c:
        c.execute("INSERT INTO animes(nombre,fuente,capitulos,estado_usuario,episodios_vistos,imagen) VALUES(?,?,?,?,?,?)",
                  (nombre, "anilist", caps, estado, vistos, ""))
    db._invalidar_cache() if hasattr(db, "_invalidar_cache") else None


def _ep(db, nombre, ep, fecha):
    with db.get_conn() as c:
        c.execute("INSERT OR IGNORE INTO ep_log(nombre,episodio,fecha) VALUES(?,?,?)", (nombre, ep, fecha))


def test_semana_y_a_medias(db):
    import database
    import main  # noqa: F401  (la app inicializa la lista)
    import resumen
    for n in ("Frieren", "Dandadan", "Viejo"):
        _anime(database, n)
    hoy = dt.date(2026, 12, 7)
    _ep(database, "Frieren", 1, "2026-12-05 21:00:00")
    _ep(database, "Frieren", 2, "2026-12-06 21:00:00")
    _ep(database, "Dandadan", 1, "2026-12-01 20:00:00")
    _ep(database, "Viejo", 3, "2026-11-01 20:00:00")
    database._lista_cache = None
    database._slim_cache = None
    s = resumen.semana(hoy)
    assert s["episodios"] == 3 and s["animes"] == 2 and s["top"][0]["nombre"] == "Frieren"
    m = resumen.a_medias(hoy)
    assert [x["nombre"] for x in m] == ["Viejo"] and m[0]["dias"] == 36 and m[0]["siguiente"] == 4
    assert resumen.para_recordar(hoy)["nombre"] == "Viejo"
    assert resumen.para_recordar(hoy) is None                 # una vez al mes


def test_otra_web_no_puede_cambiar_nada(db):
    import main
    import seguridad
    seguridad.limpiar()
    c = TestClient(main.app)
    r = c.post("/api/resumen/semana/cerrar", headers={"Origin": "https://malo.example"})
    assert r.status_code == 403
    assert c.post("/api/resumen/semana/cerrar", headers={"Origin": "http://miraru.localhost:8765"}).status_code == 200
    assert c.post("/api/resumen/semana/cerrar", headers={"Origin": "chrome-extension://abcdefghijklmnop"}).status_code == 200
    assert c.post("/api/resumen/semana/cerrar").status_code == 200          # sin Origin (programas)
    assert c.get("/api/resumen/semana", headers={"Origin": "https://malo.example"}).status_code == 200   # leer no cambia nada
    b = c.get("/api/seguridad/bloqueados").json()["bloqueados"]
    assert b[0]["sitio"] == "malo.example" and b[0]["veces"] == 1
    assert not seguridad.permitido("null") and seguridad.permitido("http://192.168.1.20:8765")


def test_copias_de_mas_de_un_ano(tmp_path):
    import main
    viejo = time.time() - 400 * 86400
    for i in range(6):
        f = tmp_path / f"anime_tracker_2025010{i}_000000.zip"
        f.write_bytes(b"x")
        os.utime(f, (viejo + i, viejo + i))
    r = tmp_path / "antes_de_recuperar_20250101_000000.db"
    r.write_bytes(b"x")
    os.utime(r, (viejo, viejo))
    borradas = main._limpiar_copias_viejas(tmp_path)
    assert len(borradas) == 3                                    # se guardan siempre las 3 más nuevas
    assert r.exists()                                            # la única «antes de recuperar» se queda


def test_cache_de_busqueda_en_disco(db):
    import cache_busqueda
    assert cache_busqueda.clave("anilist", "  Sólo   Leveling!") == cache_busqueda.clave("anilist", "solo leveling")
    cache_busqueda.guardar("anilist", "Solo Leveling", {"ok": True, "data": {"nombre": "Solo Leveling"}})
    cache_busqueda.guardar("anilist", "nada", {"ok": False})
    assert cache_busqueda.leer("anilist", "solo  leveling")["data"]["nombre"] == "Solo Leveling"
    assert cache_busqueda.leer("anilist", "nada") is None


def test_avisos_del_dia_una_vez(db, monkeypatch):
    import bandeja
    import main
    enviados = []
    monkeypatch.setattr(bandeja, "avisar", lambda t, x, url="": enviados.append(t) or True)
    hoy = dt.date(2026, 12, 7)
    main._avisos_del_dia(hoy)
    assert main._avisos_del_dia(hoy) == []                       # el mismo día, nada más
