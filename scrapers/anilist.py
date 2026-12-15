from __future__ import annotations

import re
import threading
import time
import unicodedata
from collections import deque
from typing import Optional

from . import adulto, net
from .base import AnimeData, BaseScraper

# Session reutilizable para connection pooling (clave en importación masiva)
# v2.18.22: los 429 los maneja _post (Ritmo), no urllib3: este dormía 60 s hasta
# tres veces seguidas y luego daba el título por «no es anime».
_session = net.make_session(reintentar_429=False)   # reintentos + backoff (ver scrapers/net.py)


ANILIST_API = "https://graphql.anilist.co"

# AniList limita a 30 req/min (cabecera X-RateLimit-Limit, 2026). Los bucles
# masivos (sync, enriquecimiento) deben esperar al menos esto entre peticiones.
ANILIST_MIN_INTERVAL = 2.1

_RE_PAREN = re.compile(r"\s*\((?:TV|\d{4})\)\s*", re.I)
_RE_MOVIE = re.compile(r"\s*\b(?:the\s+)?movie(?:\s*\d+)?\s*:?\s*", re.I)


def candidatos_busqueda(nombre: str) -> list[str]:
    """Variantes de un título para reintentar en AniList cuando la búsqueda
    literal no encuentra nada. Pensado para nombres heredados de AnimeFLV:
    "Black Clover (TV)" → "Black Clover"; "Baki (2018)" → "Baki";
    "Haikyuu!! Movie: Gomisuteba no Kessen" → "Haikyuu!! Gomisuteba no Kessen".
    El primer elemento es siempre el original. Sin duplicados."""
    base = (nombre or "").strip()
    out = [base]
    # NFKC: "Date A Live Ⅲ" → "Date A Live III" (AniList no casa el numeral Unicode)
    nfkc = unicodedata.normalize("NFKC", base)
    sin_paren = _RE_PAREN.sub(" ", nfkc).strip()
    sin_movie = re.sub(r"\s{2,}", " ", _RE_MOVIE.sub(" ", sin_paren)).strip(" :-")
    for c in (nfkc, sin_paren, sin_movie):
        if c and c not in out:
            out.append(c)
    return out

QUERY = """
query ($search: String, $type: MediaType!) {
  Media(search: $search, type: $type, isAdult: false) {
    id
    isAdult
    popularity
    title { romaji english native }
    episodes
    chapters
    volumes
    format
    coverImage { large }
    genres
    description(asHtml: false)
    status
    nextAiringEpisode { episode }
  }
}
"""

# Lookup por lotes de IDs (máx. 50 por página en AniList). Una sola petición
# sustituye a N búsquedas por nombre y evita coincidencias erróneas de título.
# v2.14.1: AniList da prioridad a un sinónimo exacto aunque sea de una serie
# casi desconocida: "Demon Slayer" devolvía "Onigiri" (un corto de 2016 que
# tiene ese sinónimo) en vez de Kimetsu no Yaiba. Cuando el resultado solo
# casa por un sinónimo, se miran los primeros resultados de la búsqueda y se
# prefiere uno mucho más popular cuyo título sí contiene lo buscado.
QUERY_CANDIDATOS = """
query ($search: String, $type: MediaType!) {
  Page(perPage: 8) {
    media(search: $search, type: $type, sort: SEARCH_MATCH, isAdult: false) {
      id
      isAdult
      popularity
      title { romaji english native }
      episodes
      chapters
      volumes
      format
      coverImage { large }
      genres
      description(asHtml: false)
      status
      nextAiringEpisode { episode }
    }
  }
}
"""


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _titulo_casa(busqueda: str, media: dict) -> bool:
    """True si lo buscado aparece en el título (inglés, romaji o nativo)."""
    q = _norm(busqueda)
    if not q:
        return True
    for t in (media.get("title") or {}).values():
        n = _norm(t or "")
        if n and (q in n or n in q):
            return True
    return False


def _mejor_por_titulo(busqueda: str, primero: dict, media_type: str) -> Optional[dict]:
    """Entre los 8 primeros resultados, el más popular cuyo título contiene
    lo buscado, si es al menos 5 veces más popular que `primero`. Nunca lanza."""
    try:
        resp = _enviar(QUERY_CANDIDATOS, {"search": busqueda, "type": media_type}, 10, ua="AnimeTracker/2.14", max_espera=8)
        resp.raise_for_status()
        medias = ((((resp.json() or {}).get("data") or {}).get("Page") or {}).get("media") or [])
    except Exception:
        return None
    base = primero.get("popularity") or 0
    casan = [m for m in medias if m and _titulo_casa(busqueda, m) and not m.get("isAdult")]
    if not casan:
        return None
    mejor = max(casan, key=lambda m: m.get("popularity") or 0)
    if (mejor.get("popularity") or 0) >= max(1, base) * 5:
        return mejor
    return None


QUERY_IDS = """
query ($ids: [Int], $type: MediaType!) {
  Page(perPage: 50) {
    media(id_in: $ids, type: $type) {
      id
      isAdult
      title { romaji english native }
      episodes
      chapters
      volumes
      format
      coverImage { large }
      genres
      description(asHtml: false)
      status
      nextAiringEpisode { episode }
    }
  }
}
"""

QUERY_MAL = """
query ($mal: Int, $type: MediaType!) {
  Media(idMal: $mal, type: $type) {
    id
    isAdult
    title { romaji english native }
    episodes
    chapters
    volumes
    format
    coverImage { large }
    genres
    description(asHtml: false)
    status
    nextAiringEpisode { episode }
  }
}
"""

# v2.18.22: muchos a la vez (buscar_por_mals)
QUERY_MAL_IN = """
query ($ids: [Int], $type: MediaType!) {
  Page(perPage: 50) {
    media(idMal_in: $ids, type: $type, isAdult: false) {
      idMal
    id
    isAdult
    title { romaji english native }
    episodes
    chapters
    volumes
    format
    coverImage { large }
    genres
    description(asHtml: false)
    status
    nextAiringEpisode { episode }
  }
  }
}
"""

_STATUS_MAP = {
    "FINISHED": "Finalizado",
    "RELEASING": "En emisión",
    "NOT_YET_RELEASED": "Sin estrenar",
    "CANCELLED": "Cancelado",
    "HIATUS": "En pausa",
}


def _parse_media(media: dict, nombre: str, fuente: str,
                 media_type: str = "ANIME") -> Optional[AnimeData]:
    """Convierte un resultado de AniList en AnimeData (anime o manga)."""
    title = (
        media["title"].get("english")
        or media["title"].get("romaji")
        or nombre
    )
    fmt = (media.get("format") or "").upper()
    is_manga = media_type == "MANGA"

    if is_manga:
        chapters = media.get("chapters") or 0
        capitulos: int | str = chapters if chapters > 0 else "?"
    else:
        episodes = media.get("episodes") or 0
        if fmt == "MOVIE":
            capitulos = "película"
        elif episodes > 0:
            capitulos = episodes
        else:
            # Para anime en emisión, usar nextAiringEpisode para saber
            # cuántos episodios han salido hasta ahora
            nae = media.get("nextAiringEpisode") or {}
            next_ep = nae.get("episode") or 0
            capitulos = f"{next_ep - 1}+" if next_ep > 1 else "?"

    emitidos = 0
    if not is_manga and media.get("status") == "RELEASING":
        nae_e = (media.get("nextAiringEpisode") or {}).get("episode") or 0
        emitidos = max(0, int(nae_e) - 1) if nae_e else 0
    d = AnimeData(
        nombre=title,
        capitulos=capitulos,
        imagen=media["coverImage"].get("large", ""),
        genero=media.get("genres", []),
        sinopsis=(media.get("description") or "")[:500],
        fuente=fuente,
        estado_anime=_STATUS_MAP.get(media.get("status", ""), "Desconocido"),
        anilist_id=media.get("id", 0),
        tipo="manga" if is_manga else "anime",
        volumenes_totales=media.get("volumes") or 0,
        eps_emitidos=emitidos,
    )
    if media.get("isAdult"):
        # v2.14.1: lo marca para que el filtro de scrapers/adulto.py lo descarte.
        d.__dict__["adulto"] = True
    return d


class AniListScraper(BaseScraper):

    @property
    def nombre_fuente(self) -> str:
        return "anilist"

    def buscar(self, nombre: str, media_type: str = "ANIME") -> Optional[AnimeData]:
        """Busca por título; si AniList no encuentra el literal, reintenta con
        las variantes de `candidatos_busqueda` (máx. 2 peticiones extra)."""
        for cand in candidatos_busqueda(nombre):
            r = self._buscar_literal(cand, media_type)
            if r is not None:
                return r
        return None

    def _buscar_literal(self, nombre: str, media_type: str) -> Optional[AnimeData]:
        try:
            resp = _enviar(QUERY, {"search": nombre, "type": media_type}, 10, ua="AnimeTracker/2.9.0", max_espera=8)
            resp.raise_for_status()
            data = resp.json()

            media = data.get("data", {}).get("Media")
            if not media:
                return None

            if not _titulo_casa(nombre, media):
                media = _mejor_por_titulo(nombre, media, media_type) or media
            return _parse_media(media, nombre, self.nombre_fuente, media_type)
        except Exception:
            return None

    def buscar_manga(self, nombre: str) -> Optional[AnimeData]:
        """Búsqueda específica de manga en AniList."""
        return self.buscar(nombre, media_type="MANGA")

    def buscar_por_ids(self, ids: list[int],
                       media_type: str = "ANIME") -> dict[int, AnimeData]:
        """Lookup de hasta 50 IDs de AniList en una sola petición.

        Devuelve {anilist_id: AnimeData}. IDs no encontrados se omiten.
        Nunca lanza: ante error devuelve {}."""
        ids = [int(i) for i in ids if i][:50]
        if not ids:
            return {}
        try:
            resp = _enviar(QUERY_IDS, {"ids": ids, "type": media_type}, 15, ua="AnimeTracker/2.9.0", max_espera=8)
            resp.raise_for_status()
            medias = (((resp.json() or {}).get("data") or {})
                      .get("Page") or {}).get("media") or []
            out: dict[int, AnimeData] = {}
            for m in medias:
                if not m or not m.get("id"):
                    continue
                r = _parse_media(m, "", self.nombre_fuente, media_type)
                if r:
                    out[int(m["id"])] = r
            return out
        except Exception:
            return {}

    def buscar_por_mals(self, mal_ids: list[int], media_type: str = "ANIME") -> dict[int, AnimeData]:
        """v2.18.22: varios IDs de MyAnimeList de golpe (50 por petición, un punto
        de AniList cada una, en vez de uno por anime). {mal_id: AnimeData}; sin
        las fichas para adultos. Nunca lanza."""
        ids = list(dict.fromkeys(int(i) for i in mal_ids if i))
        out: dict[int, AnimeData] = {}
        for i in range(0, len(ids), 50):
            try:
                data = _post(QUERY_MAL_IN, {"ids": ids[i:i + 50], "type": media_type}, timeout=20)
            except Exception:
                continue
            for m in ((data.get("Page") or {}).get("media") or []):
                if not m or not m.get("idMal") or m.get("isAdult"):
                    continue
                r = _parse_media(m, "", self.nombre_fuente, media_type)
                if r and not adulto.es_adulto(r):
                    out[int(m["idMal"])] = r
        return out

    def buscar_por_mal(self, mal_id: int,
                       media_type: str = "ANIME") -> Optional[AnimeData]:
        """Lookup exacto en AniList a partir de un ID de MyAnimeList."""
        if not mal_id:
            return None
        try:
            resp = _enviar(QUERY_MAL, {"mal": int(mal_id), "type": media_type}, 10, ua="AnimeTracker/2.9.0", max_espera=8)
            resp.raise_for_status()
            media = ((resp.json() or {}).get("data") or {}).get("Media")
            return _parse_media(media, "", self.nombre_fuente, media_type) if media else None
        except Exception:
            return None


# ── Franquicias (v2.13) ──────────────────────────────────────────────────────
# Relaciones que cuentan como "la misma saga". SPIN_OFF, ALTERNATIVE (remakes),
# SUMMARY (resúmenes) y CHARACTER se quedan fuera: suelen ser otra cosa.
# v2.16.3: también ALTERNATIVE / SUMMARY / COMPILATION. Las películas resumen
# de Attack on Titan solo enlazan así con la serie, y al juntar «Shingeki no
# Kyojin» con «Attack on Titan» se quedaban en una carpeta aparte.
RELACIONES_SAGA = {"SEQUEL", "PREQUEL", "PARENT", "SIDE_STORY", "ALTERNATIVE", "SUMMARY", "COMPILATION"}
FORMATOS_MANGA = {"MANGA", "NOVEL", "ONE_SHOT"}
RELACIONES_VERSION = "2"     # sube si cambia el conjunto: se vuelven a pedir
FORMATOS_SAGA = {"TV", "TV_SHORT", "ONA", "MOVIE", "OVA", "SPECIAL"}
_MAX_FRANQUICIA = 60

_CAMPOS_FRANQUICIA = """
      id
      isAdult
      popularity
      title { romaji english native }
      episodes
      format
      type
      coverImage { large }
      genres
      status
      startDate { year month day }
      nextAiringEpisode { episode }
      relations { edges { relationType node { id type } } }
"""

QUERY_FRANQUICIA_BUSCAR = """
query ($search: String, $tipo: MediaType) {
  Page(perPage: 30) {
    media(search: $search, type: $tipo, sort: SEARCH_MATCH, isAdult: false) {CAMPOS}
  }
}
""".replace("{CAMPOS}", "{" + _CAMPOS_FRANQUICIA + "}")

QUERY_FRANQUICIA_IDS = """
query ($ids: [Int], $tipo: MediaType) {
  Page(perPage: 50) {
    media(id_in: $ids, type: $tipo) {CAMPOS}
  }
}
""".replace("{CAMPOS}", "{" + _CAMPOS_FRANQUICIA + "}")

QUERY_RELACIONES = """
query ($ids: [Int]) {
  Page(perPage: 50) {
    media(id_in: $ids, type: ANIME) {
      id
      relations { edges { relationType node { id type } } }
    }
  }
}
"""


def relacionados_saga(media: dict, tipo: str = "ANIME") -> list[int]:
    """IDs relacionados con `media` como parte de la misma saga (del mismo tipo:
    anime con anime, manga con manga)."""
    out = []
    for e in ((media.get("relations") or {}).get("edges") or []):
        node = e.get("node") or {}
        if e.get("relationType") in RELACIONES_SAGA and node.get("type") == tipo and node.get("id"):
            out.append(int(node["id"]))
    return out


class Ritmo:
    """Control de ritmo de AniList (v2.18.22): en vez de dormir a ciegas entre
    peticiones, lleva la cuenta de lo gastado en el último minuto y solo espera
    cuando de verdad no queda cupo.

    Medido el 09-12-2026: AniList permite 30 «puntos» por minuto y CADA campo
    de primer nivel de la consulta gasta uno (12 alias `Page` = 12 puntos; con
    50 alias contesta «Query costs 50»). Juntar búsquedas en una petición ahorra
    viajes, no cupo. Lo que sí ahorra cupo: pedir muchos IDs con `id_in` (un
    solo campo, hasta 50 animes). Si la respuesta trae X-RateLimit-Remaining,
    se cree a AniList (la misma IP la comparten otros procesos); ante un 429 se
    espera lo que diga Retry-After."""

    def __init__(self, limite: int = 30, ventana: float = 60.0, margen: int = 1):
        self.limite, self.ventana, self.margen = limite, ventana, margen
        self._uso: deque = deque()
        self._lock = threading.Lock()

    def _limpiar(self, ahora: float) -> None:
        while self._uso and self._uso[0] <= ahora - self.ventana:
            self._uso.popleft()

    def espera(self, coste: int = 1) -> float:
        """Segundos hasta poder gastar `coste` puntos (0 = ya)."""
        with self._lock:
            ahora = time.time()
            self._limpiar(ahora)
            cupo = self.limite - self.margen
            sobra = len(self._uso) + coste - cupo
            if sobra <= 0:
                return 0.0
            if sobra > len(self._uso):
                return self.ventana
            return max(0.0, self._uso[sobra - 1] + self.ventana - ahora)

    def gastar(self, coste: int = 1, cancelado=None) -> None:
        """Espera (lo justo) hasta que haya cupo y lo apunta."""
        coste = max(1, min(int(coste), self.limite - self.margen))
        while True:
            with self._lock:
                ahora = time.time()
                self._limpiar(ahora)
                if len(self._uso) + coste <= self.limite - self.margen:
                    self._uso.extend([ahora] * coste)
                    return
            if cancelado and cancelado():
                return
            time.sleep(min(1.0, max(0.05, self.espera(coste))))

    def segun_aniList(self, restantes: int, limite: Optional[int] = None) -> None:
        """AniList dice cuánto queda (y su límite): si es menos de lo que creemos,
        se apunta la diferencia. Si cambia el límite (vuelve a 90), se adopta."""
        with self._lock:
            if limite and 1 <= int(limite) <= 1000:
                self.limite = int(limite)
            ahora = time.time()
            self._limpiar(ahora)
            falta = min(self.limite, (self.limite - len(self._uso)) - max(0, int(restantes)))
            if falta > 0:
                self._uso.extend([ahora] * falta)
                while len(self._uso) > self.limite:
                    self._uso.popleft()

    def castigo(self, segundos: float) -> None:
        """Tras un 429: nada hasta dentro de `segundos`."""
        with self._lock:
            momento = time.time() + max(0.0, segundos) - self.ventana
            self._uso = deque([momento] * min(self.limite, 1000))


RITMO = Ritmo()
_RE_PALABRA = re.compile(r"[A-Za-z_]\w*")


def coste_consulta(query: str) -> int:
    """Puntos que gasta una consulta: uno por campo de primer nivel (con o sin alias)."""
    i = query.find("{")
    if i < 0:
        return 1
    n, llaves, parens, j = 0, 1, 0, i + 1
    while j < len(query) and llaves > 0:
        c = query[j]
        if c == "{":
            llaves += 1
        elif c == "}":
            llaves -= 1
        elif c == "(":
            parens += 1
        elif c == ")":
            parens -= 1
        elif c == '"':
            j = query.find('"', j + 1)
            if j < 0:
                break
        elif llaves == 1 and parens == 0 and (c.isalpha() or c == "_"):
            m = _RE_PALABRA.match(query, j)
            fin_p = m.end()
            k = fin_p
            while k < len(query) and query[k].isspace():
                k += 1
            if k >= len(query) or query[k] != ":":      # «alias:» no cuenta; el campo de después sí
                n += 1
            j = fin_p
            continue
        j += 1
    return max(1, n)


def esperar_cupo(coste: int = 1, sleep=time.sleep, tope: float = 120) -> None:
    """Para los bucles masivos: espera lo justo hasta que AniList deje `coste`
    consultas más (antes se dormía 2,1 s fijos tras cada una, hiciera falta o no)."""
    esperado = 0.0
    while esperado < tope:
        w = RITMO.espera(coste)
        if w <= 0:
            return
        sleep(min(w, 1.0))
        esperado += min(w, 1.0)


class SinCupo(Exception):
    """AniList no deja más consultas ahora mismo y quien pregunta no puede esperar."""


def _enviar(query: str, variables: dict, timeout: float = 15, ua: str = "AnimeTracker/2.13",
            max_espera: Optional[float] = None, cancelado=None):
    """La petición a AniList respetando el ritmo (ver Ritmo). Ante un 429 espera
    lo que pida Retry-After (como mucho 65 s) y lo intenta una vez más.

    `max_espera`: para búsquedas que hace la persona (no puede quedarse un minuto
    esperando): si no hay cupo en ese tiempo, SinCupo sin gastar nada."""
    coste = coste_consulta(query)
    resp = None
    for intento in range(2):
        if max_espera is not None and RITMO.espera(coste) > max_espera:
            raise SinCupo("AniList: sin cupo ahora mismo")
        RITMO.gastar(coste, cancelado)
        resp = _session.post(
            ANILIST_API,
            json={"query": query, "variables": variables},
            headers={"User-Agent": ua, "Accept": "application/json", "Accept-Encoding": "identity"},
            timeout=timeout,
        )
        try:
            restantes = resp.headers.get("X-RateLimit-Remaining")
            if isinstance(restantes, (str, int)):
                lim = resp.headers.get("X-RateLimit-Limit")
                RITMO.segun_aniList(int(restantes), int(lim) if isinstance(lim, (str, int)) else None)
        except (TypeError, ValueError, AttributeError):
            pass
        if getattr(resp, "status_code", 200) == 429 and intento == 0:
            try:
                espera = float(resp.headers.get("Retry-After") or 60)
            except (TypeError, ValueError, AttributeError):  # noqa: PERF203
                espera = 60.0
            RITMO.castigo(min(65.0, espera))
            if max_espera is not None and min(65.0, espera) > max_espera:
                break
            continue
        break
    return resp


def _post(query: str, variables: dict, timeout: int = 15, cancelado=None) -> dict:
    """POST a AniList (para procesos en segundo plano: espera lo que haga falta)."""
    resp = _enviar(query, variables, timeout, cancelado=cancelado)
    resp.raise_for_status()
    return (resp.json() or {}).get("data") or {}


# Coletillas que rompen la búsqueda de AniList y no cambian de qué saga se habla
# («Kimetsu no Yaiba: Mugen Ressha-hen Arc TV» → 0 resultados; sin «Arc TV», 8).
_COLETILLAS = re.compile(
    r"(\s*[-:(\[]?\s*\b(?:tv|arc|hen|part|parte|cour|season|temporada|the movie|movie|película|"
    r"\d+(?:st|nd|rd|th)?|ii+|iv|vi*|final|special|ova|ona)\b\s*[)\]]?)+$", re.I)


def _variantes_busqueda(nombre: str) -> list[str]:
    """La búsqueda tal cual y, por si no da nada, versiones más cortas."""
    out = [nombre.strip()]
    sin = _COLETILLAS.sub("", nombre).strip(" -:")
    if sin and sin.casefold() != out[0].casefold():
        out.append(sin)
    palabras = (sin or nombre).split()
    for n in (len(palabras) - 1, len(palabras) - 2):      # quitando la última palabra (o dos)
        if n >= 2:
            out.append(" ".join(palabras[:n]).strip(" -:"))
    vistos, res = set(), []
    for v in out:
        if v and v.casefold() not in vistos:
            vistos.add(v.casefold())
            res.append(v)
    return res[:4]


def franquicia(nombre: str, post=_post, max_saltos: int = 5, tipo: str = "ANIME",
               desde_id: int | None = None) -> list[dict]:
    """Todas las entradas de la saga del anime (o manga, `tipo="MANGA"`) que mejor
    casa con `nombre`, o que empieza en `desde_id` si se sabe (v2.18.32: es lo
    fiable cuando ya está en tu lista; por nombre, AniList falla con coletillas).

    Una búsqueda (30 resultados con sus relaciones) suele traer ya toda la saga;
    lo que falte se pide por IDs (máx. `max_saltos` peticiones más). Devuelve
    dicts {anilist_id, nombre, formato, capitulos, estado_anime, imagen, genero,
    anio, mes, dia, raiz} ordenados por fecha de estreno; [] si no hay nada.
    Nunca lanza."""
    tipo = "MANGA" if str(tipo).upper() == "MANGA" else "ANIME"
    medias: list = []
    if desde_id:
        try:
            medias = ((post(QUERY_FRANQUICIA_IDS, {"ids": [int(desde_id)], "tipo": tipo}).get("Page") or {})
                      .get("media") or [])
        except Exception:
            medias = []
    if not medias:
        for q in _variantes_busqueda(nombre or ""):
            try:
                medias = ((post(QUERY_FRANQUICIA_BUSCAR, {"search": q, "tipo": tipo}).get("Page") or {})
                          .get("media") or [])
            except Exception:
                medias = []
            medias = [m for m in medias if m and m.get("id")]
            if medias:
                nombre = q
                break
    medias = [m for m in medias if m and m.get("id")]
    if not medias:
        return []
    por_id = {int(m["id"]): m for m in medias}
    # v2.14.1: como en la búsqueda normal, un sinónimo exacto de una serie
    # minoritaria no debe ganar a la saga que la gente busca ("Demon Slayer").
    primero = medias[0]
    if not desde_id and not _titulo_casa(nombre, primero):
        casan = [m for m in medias if _titulo_casa(nombre, m)]
        if casan:
            mejor = max(casan, key=lambda m: m.get("popularity") or 0)
            if (mejor.get("popularity") or 0) >= max(1, primero.get("popularity") or 0) * 5:
                primero = mejor
    raiz = int(primero["id"])

    visto = {raiz}
    frontera = [raiz]
    saltos = 0
    while frontera and len(visto) < _MAX_FRANQUICIA:
        faltan = []
        siguiente = []
        for i in frontera:
            m = por_id.get(i)
            if m is None:
                faltan.append(i)
                continue
            for j in relacionados_saga(m, tipo):
                if j not in visto and len(visto) < _MAX_FRANQUICIA:
                    visto.add(j)
                    siguiente.append(j)
        if faltan:
            if saltos >= max_saltos:
                break
            saltos += 1
            try:
                nuevos = ((post(QUERY_FRANQUICIA_IDS, {"ids": faltan[:50], "tipo": tipo}).get("Page") or {})
                          .get("media") or [])
            except Exception:
                nuevos = []
            for m in nuevos:
                if m and m.get("id"):
                    por_id[int(m["id"])] = m
            # Los que acaban de llegar se exploran en la siguiente vuelta.
            siguiente = [i for i in faltan if i in por_id] + siguiente
        frontera = siguiente

    out = []
    for i in visto:
        m = por_id.get(i)
        if not m or (m.get("format") or "") not in (FORMATOS_MANGA if tipo == "MANGA" else FORMATOS_SAGA):
            continue
        if adulto.es_adulto(m):
            continue
        d = _parse_media(m, "", "anilist", tipo)
        if not d:
            continue
        sd = m.get("startDate") or {}
        out.append({
            "anilist_id": i,
            "nombre": d.nombre,
            "formato": m.get("format") or "",
            "capitulos": d.capitulos,
            "estado_anime": d.estado_anime,
            "imagen": d.imagen,
            "genero": d.genero,
            "anio": sd.get("year") or 0,
            "mes": sd.get("month") or 0,
            "dia": sd.get("day") or 0,
            "raiz": i == raiz,
            "url": f"https://anilist.co/{'manga' if tipo == 'MANGA' else 'anime'}/{i}",
            "titulos": [t for t in (m.get("title") or {}).values() if t],
            # v2.18.30: para «¿En qué orden lo veo?» (orden_visionado.py)
            "popularidad": m.get("popularity") or 0,
            "rel": [[e.get("relationType"), int((e.get("node") or {})["id"])]
                    for e in ((m.get("relations") or {}).get("edges") or [])
                    if e.get("relationType") in RELACIONES_SAGA and (e.get("node") or {}).get("id")
                    and int(e["node"]["id"]) in visto],
        })
    out.sort(key=lambda e: (e["anio"] or 9999, e["mes"] or 99, e["dia"] or 99, e["anilist_id"]))
    return out


def relaciones_por_ids(ids: list[int], post=_post) -> dict[int, list[int]]:
    """{id: [ids de la misma saga]} para hasta 50 animes. {} si falla."""
    ids = [int(i) for i in ids if i][:50]
    if not ids:
        return {}
    try:
        medias = ((post(QUERY_RELACIONES, {"ids": ids}).get("Page") or {})
                  .get("media") or [])
    except Exception:
        return {}
    return {int(m["id"]): relacionados_saga(m) for m in medias if m and m.get("id")}
