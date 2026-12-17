"""v2.18.52: la copia avisa si no llega a su carpeta y el registro anterior no se pierde."""
from __future__ import annotations

from pathlib import Path


def test_disponible(tmp_path):
    import copia_nube
    assert copia_nube.disponible(tmp_path / "Miraru") is True          # la carpeta se crea al copiar
    assert copia_nube.disponible(tmp_path / "no" / "existe" / "Miraru") is False
    assert copia_nube.disponible(None) is False


def test_google_drive_se_reconoce_por_mi_unidad(monkeypatch):
    import copia_nube
    monkeypatch.setattr(copia_nube, "detectar_nubes", lambda: [])
    assert copia_nube._servicio_de(Path("G:/Mi unidad/Miraru")) == "Google Drive"
    assert copia_nube._servicio_de(Path("G:/My Drive/Miraru")) == "Google Drive"
    assert copia_nube._servicio_de(Path("D:/Copias/Miraru")) == "carpeta"


def test_estado_dice_si_no_llega_y_no_cuenta_como_preparada(db, tmp_path, monkeypatch):
    import copia_nube
    import puesta_a_punto
    monkeypatch.setattr(copia_nube, "carpeta_activa", lambda: tmp_path / "no" / "existe" / "Miraru")
    assert copia_nube.estado()["disponible"] is False
    assert puesta_a_punto._copia() is False
    monkeypatch.setattr(copia_nube, "carpeta_activa", lambda: tmp_path / "Miraru")
    assert copia_nube.estado()["disponible"] is True and puesta_a_punto._copia() is True


def test_ventana_de_copia_avisa_y_launcher_guarda_el_registro_anterior():
    html = Path("templates/index.html").read_text(encoding="utf-8")
    assert "d.disponible === false" in html and "No llego a la carpeta de la copia" in html
    lanz = Path("launcher.py").read_text(encoding="utf-8")
    assert 'LOG_FILE.name + ".1"' in lanz
