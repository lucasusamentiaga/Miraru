"""v2.18.10: «Continuar viendo» en la lista de accesos de Windows."""
import sys

import jumplist


def test_entradas_solo_viendo_y_recientes_primero():
    animes = [
        {"nombre": "A", "estado_usuario": "viendo", "episodios_vistos": 3, "capitulos": 12},
        {"nombre": "B", "estado_usuario": "viendo", "episodios_vistos": 12, "capitulos": 12},   # terminado
        {"nombre": "C", "estado_usuario": "completado", "episodios_vistos": 5, "capitulos": 5},
        {"nombre": "D", "estado_usuario": "viendo", "episodios_vistos": 1, "capitulos": 0},
        {"nombre": "E", "estado_usuario": "viendo", "episodios_vistos": 2, "capitulos": 10},     # nada marcado
        {"nombre": "M", "estado_usuario": "viendo", "episodios_vistos": 2, "tipo": "manga"},
    ]
    ult = {"A": "2026-12-01 10:00:00", "B": "2026-12-02", "C": "2026-12-03", "D": "2026-12-02 22:00:00",
           "M": "2026-12-03"}
    assert jumplist.entradas(animes, ult) == [{"nombre": "D", "siguiente": 2}, {"nombre": "A", "siguiente": 4}]


def test_maximo_y_ruta():
    animes = [{"nombre": f"X{i}", "estado_usuario": "viendo", "episodios_vistos": 0} for i in range(9)]
    ult = {f"X{i}": f"2026-12-0{i + 1}" for i in range(9)}
    assert len(jumplist.entradas(animes, ult)) == 5
    assert jumplist.ruta("Re:Zero 2/3 & más") == "/app#anime=Re%3AZero%202%2F3%20%26%20m%C3%A1s"


def test_fuera_de_windows_no_hace_nada():
    if sys.platform != "win32":
        assert jumplist.actualizar([{"nombre": "A", "siguiente": 1}]) is False



def test_capitulos_raros_no_rompen():
    animes = [{"nombre": "A", "estado_usuario": "viendo", "episodios_vistos": "4", "capitulos": "9+"},
              {"nombre": "B", "estado_usuario": "viendo", "episodios_vistos": None, "capitulos": "?"}]
    ult = {"A": "2026-12-02", "B": "2026-12-01"}
    assert jumplist.entradas(animes, ult) == [{"nombre": "A", "siguiente": 5}, {"nombre": "B", "siguiente": 1}]
