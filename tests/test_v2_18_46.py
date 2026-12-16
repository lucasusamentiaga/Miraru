"""v2.18.46: extensión 1.21.1 (depuración y ventana): textos, series y pelis, reinyección."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

EXT = Path("static/extension-animeav1")


def _i18n():
    js = r"""
    const fs=require('fs'),vm=require('vm');
    let s=fs.readFileSync('static/extension-animeav1/i18n.js','utf8').replace('textos: T};','textos: T, _PT: PT};');
    const c={navigator:{language:'es'}}; c.self=c; vm.createContext(c); vm.runInContext(s,c);
    console.log(JSON.stringify({T:c.MiraruI18n.textos, PT:c.MiraruI18n._PT}));
    """
    return json.loads(subprocess.run(["node", "-e", js], check=True, capture_output=True, text=True).stdout)


def test_sin_claves_repetidas_en_i18n():
    s = (EXT / "i18n.js").read_text(encoding="utf-8")
    fin = s.index("const PT = {")
    claves = re.findall(r"^\s*(['\"])(.+?)\1\s*:", s[:fin], re.M)
    vistas = [k for _, k in claves]
    assert len(vistas) == len(set(vistas))


def test_todos_los_textos_en_5_idiomas():
    d = _i18n()
    assert set(d["T"]) == set(d["PT"])
    assert all(isinstance(v, list) and len(v) == 3 and all(v) for v in d["T"].values())
    usados = set()
    for f in EXT.glob("*.js"):
        if f.name == "i18n.js":
            continue
        usados |= {m.replace("\\'", "'") for m in re.findall(r"\btr\(\s*'((?:[^'\\]|\\.)*)'", f.read_text(encoding="utf-8"))}
    assert not [u for u in usados if u not in d["T"]]


def test_locales_en_5_idiomas():
    for loc in ("es", "en", "fr", "de", "pt_BR"):
        m = json.loads((EXT / "_locales" / loc / "messages.json").read_text(encoding="utf-8"))
        assert m["extName"]["message"] and 0 < len(m["extDesc"]["message"]) <= 132


def test_ventana_series_y_pelis_y_reinyeccion():
    p = (EXT / "popup.js").read_text(encoding="utf-8")
    assert "Temporada {t} · episodio {e}" in p and "sin-barra" in p and "!media &&" in p
    b = (EXT / "background.js").read_text(encoding="utf-8")
    assert "reinyectarStreaming" in b and "seccion: d.seccion" in b


def test_evento_de_series_devuelve_portada_y_episodio(db, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    import lectura
    import main
    import streaming
    importlib.reload(main)
    monkeypatch.setattr(streaming, "resolver", lambda serie, t, e, tn="", post=None: {"media": None, "episodio": e, "local": None})
    monkeypatch.setattr(lectura, "registrar_no_anime",
                        lambda serie, t, e: {"ok": True, "accion": "serie", "nombre": serie, "id": 7, "seccion": "media",
                                             "imagen": "https://img/x.jpg"})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    r = c.post("/api/streaming/evento", headers={"X-Miraru-Extension": "1"},
               json={"servicio": "primevideo", "serie": "Prime Video: Beast Games", "temporada": 3, "episodio": 2}).json()
    assert r["nombre"] == "Beast Games" and r["imagen"] == "https://img/x.jpg" and r["temporada"] == 3 and r["ep_serie"] == 2
