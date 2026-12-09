"""Red falsa para medir importaciones masivas sin tocar Internet (v2.18.22).

Un servidor HTTP local que imita, con latencias reales, lo que usan las
importaciones:

- **AniList** (GraphQL): ~300 ms por petición y su límite real de hoy: 30
  «puntos» por minuto. Cada campo de primer nivel de la consulta cuesta un
  punto (medido el 09-12-2026: una consulta con 12 alias `Page` gastó 12; con
  50 alias contesta «Query costs 50; the rate limit allows at most 30»). Al
  pasarse: 429 con `Retry-After: 60` y un minuto castigado, como la API real.
- **TMDB**: ~150 ms, /search/multi y /tv|movie/{id}.
- **Lista de equivalencias** (TMDB → AniList) en un JSON como el de Fribb.

`banco_netflix()` genera un historial de Netflix realista (~140 títulos: 33
anime, 77 series, 32 películas, con varios episodios) y lo que es cada cosa.
"""
from __future__ import annotations

import json
import random
import re
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t.lower())


class RedFalsa:
    def __init__(self, anilist: list[dict], tmdb: list[dict], fribb: list[dict],
                 lat_anilist: float = 0.30, lat_tmdb: float = 0.15, lat_fribb: float = 0.6,
                 limite_anilist: int = 30, castigo: int = 60):
        self.anilist = {m["id"]: m for m in anilist}
        self.tmdb = tmdb
        self.fribb = fribb
        self.lat = {"anilist": lat_anilist, "tmdb": lat_tmdb, "fribb": lat_fribb}
        self.limite = limite_anilist
        self.castigo = castigo
        self._uso: list[float] = []            # momentos de cada punto gastado
        self._castigado_hasta = 0.0
        self._lock = threading.Lock()
        self.cuenta = {"anilist": 0, "anilist_puntos": 0, "anilist_429": 0, "tmdb": 0, "fribb": 0}
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.srv.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def cerrar(self):
        self.srv.shutdown()
        self.srv.server_close()

    # ── AniList ──────────────────────────────────────────────────────────────
    def _coste(self, query: str) -> int:
        cuerpo = query[query.index("{") + 1:]
        n = len(re.findall(r"^\s*(?:\w+\s*:\s*)?(?:Page|Media)\s*\(", cuerpo, re.M))
        return max(1, n)

    def _buscar(self, s: str, per: int, formato_peli: bool | None = None) -> list[dict]:
        q = _norm(s)
        if not q:
            return []
        out = []
        for m in self.anilist.values():
            ts = [m["title"].get("english"), m["title"].get("romaji"), *(m.get("synonyms") or [])]
            ns = [_norm(t) for t in ts if t]
            if any(q == n for n in ns):
                out.append((0, -m["popularity"], m))
            elif any(q in n or (len(n) > 3 and n in q) for n in ns):
                out.append((1, -m["popularity"], m))
        out.sort(key=lambda x: (x[0], x[1]))
        return [m for *_, m in out[:per]]

    def _graphql(self, cuerpo: dict) -> tuple[int, dict, dict]:
        query = cuerpo.get("query") or ""
        var = cuerpo.get("variables") or {}
        coste = self._coste(query)
        ahora = time.time()
        with self._lock:
            self.cuenta["anilist"] += 1
            self._uso = [t for t in self._uso if t > ahora - 60]
            if ahora < self._castigado_hasta:
                self.cuenta["anilist_429"] += 1
                return 429, {"Retry-After": str(int(self._castigado_hasta - ahora) + 1)}, {"errors": [{"message": "Too Many Requests.", "status": 429}]}
            if coste > self.limite:
                return 400, {}, {"errors": [{"message": f"Query costs {coste}; the rate limit allows at most {self.limite} per 1 minute(s).", "status": 400}]}
            if len(self._uso) + coste > self.limite:
                self._castigado_hasta = ahora + self.castigo
                self.cuenta["anilist_429"] += 1
                return 429, {"Retry-After": str(self.castigo), "X-RateLimit-Remaining": "0"}, {"errors": [{"message": "Too Many Requests.", "status": 429}]}
            self._uso += [ahora] * coste
            self.cuenta["anilist_puntos"] += coste
            restantes = self.limite - len(self._uso)
        cab = {"X-RateLimit-Limit": str(self.limite), "X-RateLimit-Remaining": str(restantes)}
        data: dict = {}
        cuerpo_q = query[query.index("{") + 1:]
        for m in re.finditer(r"(?:(\w+)\s*:\s*)?(Page|Media)\s*\(([^)]*)\)", cuerpo_q):
            alias, tipo, args = m.group(1), m.group(2), m.group(3)
            clave = alias or tipo
            per = int((re.search(r"perPage:\s*(\d+)", args) or [0, 10])[1])
            if tipo == "Media":
                v = re.search(r"id:\s*\$(\w+)", args)
                med = self.anilist.get(int(var.get(v.group(1)) or 0)) if v else None
                data[clave] = med
                continue
            sub = cuerpo_q[m.end():m.end() + 200]
            vi = re.search(r"id_in:\s*\$(\w+)", sub)
            vs = re.search(r"search:\s*\$(\w+)", sub)
            if vi:
                ids = [int(x) for x in var.get(vi.group(1)) or []]
                data[clave] = {"media": [self.anilist[i] for i in ids if i in self.anilist][:per]}
            elif vs:
                data[clave] = {"media": self._buscar(str(var.get(vs.group(1)) or ""), per)}
            else:
                data[clave] = {"media": []}
        return 200, cab, {"data": data}

    # ── TMDB ─────────────────────────────────────────────────────────────────
    def _tmdb(self, ruta: str, qs: dict) -> tuple[int, dict]:
        with self._lock:
            self.cuenta["tmdb"] += 1
        if ruta.endswith("/search/multi"):
            q = _norm((qs.get("query") or [""])[0])
            res = []
            for t in self.tmdb:
                n1, n2 = _norm(t["titulo"]), _norm(t["original"])
                if q and (q in (n1, n2) or q in n1):
                    item = {"id": t["id"], "media_type": "tv" if t["tipo"] == "serie" else "movie",
                            "poster_path": f"/p{t['id']}.jpg", "overview": "Sinopsis.",
                            "genre_ids": t["generos"], "vote_average": 7.5,
                            "original_language": t["idioma"], "popularity": t.get("pop", 10)}
                    if t["tipo"] == "serie":
                        item.update({"name": t["titulo"], "original_name": t["original"], "first_air_date": "2020-01-01",
                                     "origin_country": [t["pais"]]})
                    else:
                        item.update({"title": t["titulo"], "original_title": t["original"], "release_date": "2020-01-01"})
                    res.append(item)
            res.sort(key=lambda x: 0 if _norm(x.get("name") or x.get("title")) == q else 1)
            return 200, {"results": res[:20]}
        m = re.search(r"/(tv|movie)/(\d+)$", ruta)
        if m:
            t = next((x for x in self.tmdb if x["id"] == int(m.group(2))), None)
            if not t:
                return 404, {}
            d = {"id": t["id"], "poster_path": f"/p{t['id']}.jpg", "overview": "Sinopsis.",
                 "genres": [{"id": g, "name": {16: "Animación", 18: "Drama", 35: "Comedia"}.get(g, "Drama")} for g in t["generos"]],
                 "status": "Ended", "vote_average": 7.5}
            if m.group(1) == "tv":
                d.update({"name": t["titulo"], "first_air_date": "2020-01-01", "number_of_episodes": 10, "number_of_seasons": 2})
            else:
                d.update({"title": t["titulo"], "release_date": "2020-01-01", "runtime": 110})
            return 200, d
        return 404, {}

    def _handler(self):
        red = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _enviar(self, codigo, cuerpo, cab=None):
                b = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                for k, v in (cab or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(n) or b"{}")
                time.sleep(red.lat["anilist"])
                codigo, cab, datos = red._graphql(cuerpo)
                self._enviar(codigo, datos, cab)

            def do_GET(self):
                u = urlparse(self.path)
                if u.path.startswith("/fribb"):
                    time.sleep(red.lat["fribb"])
                    with red._lock:
                        red.cuenta["fribb"] += 1
                    return self._enviar(200, red.fribb)
                time.sleep(red.lat["tmdb"])
                codigo, datos = red._tmdb(u.path, parse_qs(u.query))
                self._enviar(codigo, datos)
        return H


# ── Historial realista ───────────────────────────────────────────────────────
def banco_netflix(semilla: int = 7) -> dict:
    """~140 títulos de Netflix (33 anime, 77 series, 32 películas)."""
    rnd = random.Random(semilla)
    anilist, tmdb, fribb, filas, verdad = [], [], [], [], {}
    aid, tid = 1000, 50000

    def media(id_, titulo, romaji, formato, eps=12, sinonimos=(), secuela=None, pop=1000):
        edges = [{"relationType": "SEQUEL", "node": {"id": secuela, "type": "ANIME", "format": "TV"}}] if secuela else []
        return {"id": id_, "isAdult": False, "popularity": pop, "format": formato, "status": "FINISHED",
                "episodes": eps, "title": {"romaji": romaji, "english": titulo, "native": ""},
                "synonyms": list(sinonimos), "coverImage": {"large": f"https://img/{id_}.jpg"},
                "genres": ["Action", "Drama"], "description": "Sinopsis del anime.", "nextAiringEpisode": None,
                "relations": {"edges": edges}}

    def fecha():
        return f"{rnd.randint(1, 28)}/{rnd.randint(1, 12)}/{rnd.randint(23, 26)}"

    # 33 anime: 22 series (8 con 2-3 temporadas), 2 con título en español en
    # Netflix, 3 que no están en la lista de equivalencias, 6 películas.
    for i in range(33):
        nombre = f"Anime Serie {i:02d}" if i < 27 else f"Anime Pelicula {i:02d}"
        peli = i >= 27
        temporadas = 1 if peli else (3 if i % 4 == 0 else 2 if i % 4 == 1 else 1)
        ids = [aid + k for k in range(temporadas)]
        aid += temporadas
        for k, x in enumerate(ids):
            tit = nombre if k == 0 else f"{nombre} Season {k + 1}"
            anilist.append(media(x, tit, f"{nombre} Romaji" + ("" if k == 0 else f" {k + 1}"),
                                 "MOVIE" if peli else "TV", eps=1 if peli else 12,
                                 secuela=ids[k + 1] if k + 1 < len(ids) else None, pop=5000 - i))
        netflix = f"Anime en Español {i:02d}" if i in (5, 9) else nombre
        tid += 1
        # El 12: TMDB lo tiene con su nombre en español y Netflix con el inglés.
        tmdb.append({"id": tid, "titulo": "Doce en español" if i == 12 else netflix, "original": f"アニメ{i}",
                     "alias": [netflix], "tipo": "pelicula" if peli else "serie",
                     "generos": [16, 18], "idioma": "ja", "pais": "JP"})
        if i not in (20, 21, 22):            # 3 sin equivalencia: hay que buscarlos en AniList
            for k, x in enumerate(ids):
                e = {"type": "MOVIE" if peli else "TV", "anilist_id": x,     # como Fribb: las pelis, en lista
                     "themoviedb_id": {"movie": [tid]} if peli else {"tv": tid}}
                if not peli:
                    e["season"] = {"tmdb": k + 1}
                fribb.append(e)
        verdad[netflix] = "anime"
        if peli:
            filas.append({"titulo": netflix, "fecha": fecha()})
        else:
            for t in range(1, temporadas + 1):
                for ep in range(1, rnd.randint(3, 10) + 1):
                    filas.append({"titulo": f"{netflix}: Temporada {t}: Episodio {ep} de {netflix}", "fecha": fecha()})
    # Relleno de AniList: animes con nombres parecidos que no deben casar.
    for j in range(60):
        anilist.append(media(aid, f"Serie Ruido {j}", f"Noise {j}", "TV", pop=10))
        aid += 1

    # 77 series que no son anime: 72 con ficha exacta en TMDB, 3 con otro
    # nombre en TMDB, 2 de animación occidental.
    for i in range(77):
        titulo = f"Serie Normal {i:02d}"
        tid += 1
        nombre_tmdb = titulo if i < 72 or i >= 75 else f"{titulo} (EE. UU.)"
        animacion = i >= 75
        tmdb.append({"id": tid, "titulo": nombre_tmdb, "original": titulo + " Original",
                     "tipo": "serie", "generos": [16, 35] if animacion else [18],
                     "idioma": "en", "pais": "US"})
        verdad[titulo] = "serie"
        for t in range(1, rnd.choice([1, 1, 2, 3]) + 1):
            for ep in range(1, rnd.randint(2, 9) + 1):
                filas.append({"titulo": f"{titulo}: Temporada {t}: Capítulo {ep}", "fecha": fecha()})
    # 32 películas: 30 exactas en TMDB y 2 sin ficha.
    for i in range(32):
        titulo = f"Pelicula Normal {i:02d}"
        if i < 30:
            tid += 1
            tmdb.append({"id": tid, "titulo": titulo, "original": titulo, "tipo": "pelicula",
                         "generos": [35], "idioma": "es", "pais": "ES"})
        verdad[titulo] = "pelicula"
        filas.append({"titulo": titulo, "fecha": fecha()})
    rnd.shuffle(filas)
    return {"anilist": anilist, "tmdb": tmdb, "fribb": fribb, "filas": filas, "verdad": verdad}
