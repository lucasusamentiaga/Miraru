"""v2.18.12: Miraru en la bandeja, abrir al encender el PC y avisos de Windows."""
import sys

import bandeja
import build_msix


def test_fuera_de_windows_no_hace_nada():
    if sys.platform != "win32":
        assert bandeja.activa() is False
        assert bandeja.avisar("a", "b") is False
        assert bandeja.arranque_activo() is False and bandeja.poner_arranque(True) is False


def test_orden_de_arranque_va_en_segundo_plano():
    orden = bandeja.orden_arranque()
    assert bandeja.ARG_FONDO in orden and orden.endswith(bandeja.ARG_ARRANQUE)


def test_arrancado_con_windows_por_argumento(monkeypatch):
    """v2.18.23: solo el acceso directo de Inicio cuenta como «se abrió solo»;
    un reinicio a mano en segundo plano no (antes había que borrar la marca)."""
    monkeypatch.setattr(sys, "argv", ["x", "--segundo-plano", "--arranque-windows"])
    assert bandeja.arrancado_con_windows() and bandeja.en_segundo_plano()
    monkeypatch.setattr(sys, "argv", ["x", "--segundo-plano"])
    assert not bandeja.arrancado_con_windows() and bandeja.en_segundo_plano()
    monkeypatch.setattr(sys, "argv", ["x"])
    assert not bandeja.arrancado_con_windows() and not bandeja.en_segundo_plano()


def test_paquete_declara_la_tarea_de_arranque_apagada():
    xml = build_msix.generar_manifiesto("123Lucas.Miraru", "CN=ABC-123", "Lucas", "2.18.12.0")
    assert 'Category="windows.startupTask"' in xml and 'Enabled="true"' in xml
    assert 'IgnorableNamespaces="uap rescap desktop"' in xml


def test_endpoint_segundo_plano(db):
    from fastapi.testclient import TestClient

    import main
    c = TestClient(main.app)
    e = c.get("/api/sistema/segundo-plano").json()
    assert e["avisos_windows"] is True and "arranque" in e
    e = c.post("/api/sistema/segundo-plano", json={"avisos_windows": False}).json()
    assert e["avisos_windows"] is False
    assert c.get("/api/notif/check").json()["nativos"] is False


def test_arranque_con_acceso_directo_en_inicio(monkeypatch, tmp_path):
    """v2.18.20: acceso directo en la carpeta Inicio (Windows se saltaba la entrada Run)."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert bandeja._ruta_lnk() == tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Miraru.lnk"
    exe, args = bandeja._partes_arranque()
    assert bandeja.ARG_FONDO in args and args.endswith(bandeja.ARG_ARRANQUE) and "launcher.py" in args
    assert bandeja.orden_arranque() == f'"{exe}" {args}'
    assert bandeja.migrar_arranque() is False or sys.platform == "win32"
