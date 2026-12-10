"""
core.py — Infraestructura compartida entre main.py y los routers.

Existe para romper el import circular: los routers necesitan el executor y la
versión, pero no pueden importar main.py (que a su vez los importa a ellos).
Mantener esto pequeño y sin lógica de negocio.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

# ÚNICA fuente de verdad de la versión. Llegó a estar declarada en cuatro
# sitios distintos y los cuatro discrepaban: main.py decía 2.8.0, esto 2.7.0,
# el instalador 2.4.0 y el manifest de la PWA 2.7.0. El instalador escribía esa
# versión falsa en el registro de Windows y el cliente móvil la compara para
# decidir si el servidor le vale. Quien necesite la versión la importa de aquí;
# `tests/test_version.py` vigila que nadie vuelva a declararla por su cuenta.
VERSION = "2.18.23"

# Pool compartido para llamadas bloqueantes (scrapers, Sheets, TMDB) sin
# bloquear el event loop de FastAPI.
#
# 12 y no 6: una sola búsqueda lanza las 8 fuentes en paralelo, así que con 6
# hilos dos ya se quedaban en cola. Y cancelar un Future NO detiene el hilo que
# hay debajo: si una web tarda en responder, ese hilo sigue ocupado hasta que
# vence su timeout. Con el pool justo, un par de búsquedas contra una fuente
# lenta lo agotaban y se congelaba la app entera —estadísticas incluidas—,
# porque todo lo bloqueante pasa por aquí. Son hilos esperando red, no CPU.
executor = ThreadPoolExecutor(max_workers=12, thread_name_prefix="miraru")

log = logging.getLogger("miraru")


def en_paralelo(fn: Callable, items: Iterable, a_la_vez: int = 6) -> list:
    """`fn(item)` para cada item en el executor compartido, como mucho
    `a_la_vez` a la vez (para no comerse el pool de la app ni pasarse con el
    límite de una API). Resultados en el mismo orden; si una llamada falla, en
    su sitio queda la excepción (no se lanza)."""
    items = list(items)
    out: list = [None] * len(items)
    pendientes: dict = {}
    siguiente = 0
    while siguiente < len(items) or pendientes:
        while siguiente < len(items) and len(pendientes) < max(1, a_la_vez):
            pendientes[executor.submit(fn, items[siguiente])] = siguiente
            siguiente += 1
        hechos, _ = wait(list(pendientes), return_when=FIRST_COMPLETED)
        for f in hechos:
            i = pendientes.pop(f)
            try:
                out[i] = f.result()
            except Exception as e:  # noqa: BLE001 — quien llama decide
                out[i] = e
    return out
