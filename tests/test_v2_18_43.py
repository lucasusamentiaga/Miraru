"""v2.18.43: oferta de bienvenida (60 días de Plus, un solo pago, una vez por PC)."""
from __future__ import annotations

import json
import subprocess
import time


def _sin_plus_con_prueba_acabada(db, monkeypatch, empaquetado=True):
    import plus
    monkeypatch.setenv("MIRARU_PLUS", "0")
    monkeypatch.setenv("MIRARU_PRUEBA", "1")
    monkeypatch.setenv("MIRARU_VENTA", "1")
    monkeypatch.setattr(plus, "empaquetado", lambda: empaquetado)
    monkeypatch.setattr(plus, "refrescar", lambda: plus.estado(refrescar_si_toca=False))
    db.set_config(plus.CLAVE, json.dumps({"plus": False, "comprobado": time.time()}))
    db.set_config(plus.CLAVE_PRUEBA, str(int(time.time() - 8 * 86400)))
    db.set_config(plus.CLAVE_EN_STORE, json.dumps(["anual", "bienvenida", "mensual"]))
    return plus


def test_oferta_aparece_al_acabar_la_prueba_y_dura_72_horas(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch)
    r = plus.estado(refrescar_si_toca=False)
    assert r["plus"] is False
    o = r["oferta"]
    assert o["plan"] == "bienvenida" and o["dias"] == 60 and o["precio"] == "1,09 €"
    assert 71 <= o["horas"] <= 72
    # la ventana empezó la primera vez: pasadas 72 h ya no vuelve
    ini = json.loads(db.get_config(plus.CLAVE_OFERTA))["inicio"]
    assert plus.oferta(ini + 71 * 3600) is not None
    assert plus.oferta(ini + 72 * 3600 + 1) is None


def test_sin_oferta_durante_la_prueba_ni_tras_haber_pagado(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch)
    db.set_config(plus.CLAVE_PRUEBA, str(int(time.time())))
    r = plus.estado(refrescar_si_toca=False)
    assert r["fuente"] == "prueba" and not r.get("oferta")
    assert db.get_config(plus.CLAVE_OFERTA) in (None, "")   # no gasta la ventana
    db.set_config(plus.CLAVE_PRUEBA, str(int(time.time() - 8 * 86400)))
    db.set_config(plus.CLAVE, json.dumps({"plus": False, "termino": {"plan": "mensual", "fecha": time.time()}}))
    assert not plus.estado(refrescar_si_toca=False).get("oferta")


def test_sin_store_no_se_gasta_la_oferta(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch, empaquetado=False)
    assert not plus.estado(refrescar_si_toca=False).get("oferta")
    assert db.get_config(plus.CLAVE_OFERTA) in (None, "")


def test_oferta_usada_no_vuelve(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch)
    assert plus.estado(refrescar_si_toca=False)["oferta"]
    plus.oferta_usada()
    assert not plus.estado(refrescar_si_toca=False).get("oferta")


def test_comprar_bienvenida_sin_oferta_se_niega(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch)
    db.set_config(plus.CLAVE_OFERTA, json.dumps({"inicio": int(time.time() - 100 * 3600)}))
    assert plus.comprar("bienvenida") == {"ok": False, "motivo": "oferta terminada"}


def test_recordatorio_una_semana_antes_de_acabar_los_60_dias(db):
    import plus
    ahora = time.time()
    r = plus.recordatorio(True, "bienvenida", ahora + 6 * 86400, ahora)
    assert r and r["plan"] == "bienvenida" and r["dias"] == 6
    assert plus.recordatorio(True, "bienvenida", ahora + 9 * 86400, ahora) is None


def test_licencia_de_bienvenida_se_reconoce(monkeypatch):
    import plus
    assert plus.OFERTAS["bienvenida"] == "miraru_plus_bienvenida"
    assert "bienvenida" in plus.AVISAR_DIAS


def test_plus_js_compila_y_trae_la_oferta():
    subprocess.run(["node", "--check", "static/plus.js"], check=True)
    from pathlib import Path
    s = Path("static/plus.js").read_text(encoding="utf-8")
    for t in ("'bienvenida'", "Oferta de bienvenida", "Empezar mis 60 días", "oferta terminada"):
        assert t in s
