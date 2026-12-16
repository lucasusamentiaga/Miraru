"""v2.18.45: Prime Video «Prime Video: Beast Games» sin episodio ya no se apunta como película vista."""
from __future__ import annotations

import subprocess
import types
from pathlib import Path

import pytest


def test_limpiar_plataforma():
    import lectura
    assert lectura.limpiar_plataforma("Prime Video: Beast Games") == "Beast Games"
    assert lectura.limpiar_plataforma("Amazon.es: The Boys") == "The Boys"
    assert lectura.limpiar_plataforma("Dune: Part Two") == "Dune: Part Two"
    assert lectura.limpiar_plataforma("Prime Video") == "Prime Video"


@pytest.fixture
def tmdb_falso(monkeypatch):
    import lectura
    from scrapers import tmdb
    monkeypatch.setattr(lectura, "_tmdb_key", lambda: "k")
    res = [types.SimpleNamespace(titulo="Beast Games", tipo="serie", tmdb_id=243911),
           types.SimpleNamespace(titulo="Dune", tipo="pelicula", tmdb_id=438631)]
    monkeypatch.setattr(tmdb, "buscar", lambda q, k, n=10, *a, **kw: res)
    monkeypatch.setattr(tmdb, "detalle", lambda i, t, k, *a, **kw: None)
    return lectura


def test_serie_sin_episodio_no_es_pelicula(db, tmdb_falso):
    r = tmdb_falso.registrar_no_anime("Prime Video: Beast Games", None, None)
    assert r["ok"] and r["accion"] == "serie sin episodio"
    m = [x for x in db.listar_media() if x["titulo"] == "Beast Games"]
    assert len(m) == 1 and m[0]["tipo"] == "serie" and m[0]["estado_usuario"] == "viendo"
    assert not [x for x in db.listar_media() if x["tipo"] == "pelicula"]


def test_pelicula_de_verdad_sigue_siendo_pelicula(db, tmdb_falso):
    r = tmdb_falso.registrar_no_anime("Dune", None, None)
    assert r["accion"] == "pelicula"


def test_extension_prefiere_la_lectura_con_episodio():
    js = r"""
    const m = require('./static/extension-animeav1/streaming.js');
    const a = {serie: 'Beast Games', temporada: 3, episodio: 1, fuente: 'web'};
    const b = {serie: 'Beast Games', fuente: 'pestaña'};
    if (m.mejorLectura(a, b) !== a || m.mejorLectura(b, a) !== a) throw 1;
    if (m.limpiarSerie('Prime Video: Beast Games') !== 'Beast Games') throw 2;
    const te = m.leerTemporadaEpisodio('Temporada 3, ep. 1 El primer juego');
    if (te.temporada !== 3 || te.episodio !== 1) throw 3;
    """
    subprocess.run(["node", "-e", js], check=True)


def test_extension_1_21_y_pistas():
    s = Path("static/extension-animeav1/background.js").read_text(encoding="utf-8")
    assert "ev.pistas" in s
    assert '"version": "1.22.0"' in Path("static/extension-animeav1/manifest.json").read_text(encoding="utf-8")


def test_fallos_log_sin_faulthandler_en_windows():
    s = Path("launcher.py").read_text(encoding="utf-8")
    assert 'if sys.platform != "win32":\n            faulthandler.enable(_FALLOS)' in s
