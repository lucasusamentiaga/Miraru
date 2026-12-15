"""«¿En qué orden lo veo?» (v2.18.30).

A partir de la saga que da AniList (`scrapers.anilist.franquicia`: cada entrada
con su fecha y sus relaciones), dice en qué orden verla y qué es cada cosa:

- **Historia principal**: las temporadas y las películas que siguen la historia
  (la cadena de secuelas/precuelas que sale de la serie principal). Hay que verlas.
- **Extra**: OVAs, especiales, historias paralelas y spin-offs. Opcionales; van
  justo después de aquello de lo que salen.
- **Resumen**: recopilatorios de lo que ya has visto. Se pueden saltar.
- **Otra versión**: remakes o adaptaciones alternativas (FMA vs. FMA:B): se ve
  una u otra, no las dos.

El orden es el de estreno (el que recomienda casi todo el mundo, y con el que
se entienden las sorpresas), con los extras pegados a su origen.

Sin red ni base de datos: recibe las entradas y devuelve el resultado.
"""
from __future__ import annotations

SERIES = {"TV", "TV_SHORT", "ONA"}
CADENA = {"SEQUEL", "PREQUEL"}
RESUMEN = {"SUMMARY", "COMPILATION"}

_MIN_EP = 24            # minutos por episodio, para el tiempo total
_MIN_PELI = 110
_MIN_CAP = 5            # v2.18.32: minutos por capítulo de manga (lectura)
MANGA = {"MANGA"}


def _fecha(e: dict) -> tuple:
    return (e.get("anio") or 9999, e.get("mes") or 99, e.get("dia") or 99, e.get("anilist_id") or 0)


def _caps(e: dict) -> int:
    try:
        return int(str(e.get("capitulos") or "").strip())
    except ValueError:
        return 0


def _minutos(e: dict) -> int:
    if (e.get("formato") or "") in ("MANGA", "NOVEL", "ONE_SHOT"):
        return max(_caps(e), 1) * _MIN_CAP if e.get("formato") != "NOVEL" else _caps(e) * 15
    if (e.get("formato") or "") == "MOVIE":
        return _MIN_PELI
    n = _caps(e)
    return n * (12 if (e.get("formato") or "") == "TV_SHORT" else _MIN_EP) if n else 0


def ordenar(entradas: list[dict], tipo_obra: str = "anime") -> list[dict]:
    """Devuelve las entradas en orden de visionado (o de lectura, si
    `tipo_obra="manga"`), cada una con `tipo` ("principal" | "extra" |
    "resumen" | "alternativa"), `motivo` y, si es un extra, `tras` (el
    anilist_id del que sale)."""
    if not entradas:
        return []
    manga = tipo_obra == "manga"
    series_fmt = MANGA if manga else SERIES
    por_id = {int(e["anilist_id"]): e for e in entradas if e.get("anilist_id")}
    ids = set(por_id)
    # Relaciones dentro de la saga: rel[a] = [(tipo, b)] = «b es <tipo> de a»
    rel: dict[int, list] = {i: [(t, int(j)) for t, j in (por_id[i].get("rel") or []) if int(j) in ids] for i in ids}

    # Resúmenes: alguien de la saga dice que esta entrada es su resumen.
    resumenes = {j for i in ids for t, j in rel[i] if t in RESUMEN}
    # Otras versiones: de cada par «ALTERNATIVE», la menos vista es la alternativa
    # (la popular es la que se recomienda).
    alternativas: set = set()
    for i in ids:
        for t, j in rel[i]:
            if t == "ALTERNATIVE":
                a, b = por_id[i], por_id[j]
                menos = j if (b.get("popularidad") or 0) < (a.get("popularidad") or 0) else i
                alternativas.add(menos)
    apartadas = resumenes | alternativas

    # Raíz de la historia: la serie más vista que no esté apartada (o la que se buscó).
    candidatas = [e for e in entradas if e.get("anilist_id") and int(e["anilist_id"]) not in apartadas]
    series = [e for e in candidatas if (e.get("formato") or "") in series_fmt]
    pool = series or candidatas or entradas
    raiz = max(pool, key=lambda e: ((e.get("popularidad") or 0), bool(e.get("raiz"))))
    raiz_id = int(raiz.get("anilist_id") or 0)

    # Historia principal: lo que se alcanza desde la raíz por secuelas y precuelas
    # (series y películas; las OVAs de la cadena también cuentan si son largas).
    principal = {raiz_id} if raiz_id else set()
    pendientes = [raiz_id] if raiz_id else []
    while pendientes:
        i = pendientes.pop()
        vecinos = [j for t, j in rel.get(i, []) if t in CADENA]
        vecinos += [k for k in ids for t, j in rel[k] if j == i and t in CADENA]
        for j in vecinos:
            if j in principal or j in apartadas:
                continue
            f = (por_id[j].get("formato") or "")
            if f in series_fmt or (not manga and (f == "MOVIE" or (f in ("OVA", "SPECIAL") and _caps(por_id[j]) >= 6))):
                principal.add(j)
                pendientes.append(j)

    # De dónde sale cada extra: su PARENT/PREQUEL, o quien lo lista como historia paralela.
    origen: dict[int, int] = {}
    for i in ids:
        for t, j in rel[i]:
            if t in ("SIDE_STORY", "SPIN_OFF", "CHARACTER", "OTHER") and j not in principal:
                origen.setdefault(j, i)
            if t in ("PARENT", "PREQUEL") and i not in principal:
                origen.setdefault(i, j)
            if t in RESUMEN:
                origen.setdefault(j, i)
            if t == "ALTERNATIVE" and j in alternativas:
                origen.setdefault(j, i)

    def tipo(i: int) -> str:
        if i in resumenes:
            return "resumen"
        if i in alternativas:
            return "alternativa"
        if i in principal:
            return "principal"
        return "extra"

    # Orden: la historia principal por fecha; cada extra, justo después de su
    # origen (o, si no se sabe, en su fecha).
    orden_principal = sorted((por_id[i] for i in principal), key=_fecha)
    resto = sorted((por_id[i] for i in ids - principal), key=_fecha)
    colocados: list[dict] = list(orden_principal)
    for e in resto:
        i = int(e["anilist_id"])
        o = origen.get(i)
        pos = None
        if o is not None:
            idx = next((k for k, x in enumerate(colocados) if int(x["anilist_id"]) == o), None)
            if idx is not None:
                # tras su origen y tras los extras de ese origen ya colocados que son anteriores
                pos = idx + 1
                while pos < len(colocados) and int(colocados[pos]["anilist_id"]) not in principal \
                        and _fecha(colocados[pos]) <= _fecha(e):
                    pos += 1
        if pos is None:
            pos = next((k for k, x in enumerate(colocados) if _fecha(x) > _fecha(e)), len(colocados))
        colocados.insert(pos, e)
    # Lo que no tiene anilist_id (Kitsu) va al final, por fecha.
    colocados += sorted((e for e in entradas if not e.get("anilist_id")), key=_fecha)

    out = []
    for e in colocados:
        i = int(e.get("anilist_id") or 0)
        t = tipo(i) if i else "principal"
        f = e.get("formato") or ""
        o = origen.get(i)
        motivo = {
            "principal": "Película de la historia: no te la saltes" if f == "MOVIE" else "Historia principal",
            "extra": {"MOVIE": "Película extra", "OVA": "OVA", "SPECIAL": "Especial", "NOVEL": "Novela",
                      "ONE_SHOT": "One-shot"}.get(f, "Spin-off") + ": opcional",
            "resumen": "Resumen de lo que ya has visto: puedes saltarla",
            "alternativa": ("La misma historia en película: puedes saltarla" if f == "MOVIE"
                            else "Otra versión de la misma historia: elige una"),
        }[t]
        out.append({**e, "tipo": t, "motivo": motivo, "tras": o if t != "principal" else None,
                    "minutos": _minutos(e)})
    return out


def resumen(pasos: list[dict]) -> dict:
    pr = [p for p in pasos if p["tipo"] == "principal"]
    return {
        "principales": len(pr),
        "extras": sum(1 for p in pasos if p["tipo"] == "extra"),
        "saltables": sum(1 for p in pasos if p["tipo"] in ("resumen", "alternativa")),
        "horas_principal": round(sum(p["minutos"] for p in pr) / 60),
        "horas_todo": round(sum(p["minutos"] for p in pasos if p["tipo"] in ("principal", "extra")) / 60),
    }
