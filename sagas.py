"""
sagas.py — A qué saga pertenece cada anime de tu lista (v2.18.32).

Antes las cajas solo juntaban animes con relación DIRECTA en AniList: si tenías
la 1.ª y la 3.ª temporada pero no la 2.ª, o la película de en medio no estaba
en tu lista, quedaban en cajas distintas. Aquí se recorren las relaciones de
AniList (secuela, precuela, historia paralela…) también por lo que NO tienes,
y a cada anime se le da la «raíz» de su saga: mismos números = misma caja.

Lógica pura: `post(query, variables)` es la función de AniList (inyectable).
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from scrapers.anilist import QUERY_RELACIONES, RELACIONES_SAGA

SALTOS = 6            # rondas de exploración desde tus animes
MAX_PETICIONES = 60   # tope por pasada (cada una trae hasta 50 animes)
MAX_POR_SAGA = 80     # franquicias gigantes (Gundam, Lupin…): no se exploran sin fin


class _Uniones:
    def __init__(self):
        self.p: dict[int, int] = {}

    def raiz(self, x: int) -> int:
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def unir(self, a: int, b: int) -> None:
        ra, rb = self.raiz(a), self.raiz(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def calcular(ids: Iterable[int], post: Callable, esperar: Callable[[], None] = lambda: None) -> dict[int, int]:
    """{id de tu lista: id raíz de su saga}. Dos animes con la misma raíz son de
    la misma saga. Si AniList no contesta, devuelve lo que haya podido ({} si
    nada); nunca lanza."""
    mios = sorted({int(i) for i in ids if i})
    if not mios:
        return {}
    uf = _Uniones()
    for i in mios:
        uf.raiz(i)
    vistos: set[int] = set()
    tam: dict[int, int] = {}            # nodos explorados por saga (raíz de su tuyo)
    origen: dict[int, int] = {i: i for i in mios}
    frontera = list(mios)
    peticiones = 0
    for _ in range(SALTOS + 1):
        pedir = [i for i in dict.fromkeys(frontera) if i not in vistos]
        if not pedir:
            break
        siguiente: list[int] = []
        for k in range(0, len(pedir), 50):
            if peticiones >= MAX_PETICIONES:
                break
            lote = pedir[k:k + 50]
            try:
                data = post(QUERY_RELACIONES, {"ids": lote}) or {}
            except Exception:
                data = {}
            peticiones += 1
            medias = ((data.get("Page") or {}).get("media") or [])
            if not medias and peticiones == 1:
                return {}                # AniList no responde: no se toca nada
            vistos.update(lote)
            for m in medias:
                if not m or not m.get("id"):
                    continue
                a = int(m["id"])
                de = origen.get(a, a)
                for e in ((m.get("relations") or {}).get("edges") or []):
                    node = e.get("node") or {}
                    if e.get("relationType") not in RELACIONES_SAGA or node.get("type") != "ANIME" or not node.get("id"):
                        continue
                    b = int(node["id"])
                    uf.unir(a, b)
                    if b not in vistos and b not in origen:
                        r = uf.raiz(de)
                        if tam.get(r, 0) < MAX_POR_SAGA:
                            tam[r] = tam.get(r, 0) + 1
                            origen[b] = de
                            siguiente.append(b)
            esperar()
        frontera = siguiente
    return {i: uf.raiz(i) for i in mios}


def relaciones_extra(saga_de: dict, ids_lista: Iterable[int]) -> dict[str, list[int]]:
    """Convierte {id: raíz} en relaciones «directas» entre los animes de tu lista
    de la misma saga (el formato que usa franquicias.agrupar_franquicias)."""
    por_raiz: dict[int, list[int]] = {}
    for i in {int(x) for x in ids_lista if x}:
        r = saga_de.get(str(i), saga_de.get(i))
        if r:
            por_raiz.setdefault(int(r), []).append(i)
    out: dict[str, list[int]] = {}
    for miembros in por_raiz.values():
        if len(miembros) < 2:
            continue
        for i in miembros:
            out[str(i)] = [j for j in miembros if j != i]
    return out
