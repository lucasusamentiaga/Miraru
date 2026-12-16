"""
noticias.py — Agregador de noticias de anime vía RSS.

Sin dependencias nuevas: los feeds son XML y la stdlib ya trae un parser
(xml.etree). feedparser habría añadido peso al .exe para poco más.

La parte pura (parsear XML → lista de dicts) está separada de la de red para
poder testearla sin internet.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# Portales en WordPress exponen su feed añadiendo /feed/ a la URL.
FUENTES = [
    {"id": "kudasai",     "nombre": "Kudasai",       "url": "https://somoskudasai.com/feed/"},
    {"id": "crunchyroll", "nombre": "Crunchyroll",   "url": "https://www.crunchyroll.com/news/rss"},
    {"id": "ann",         "nombre": "Anime News Network",
     "url": "https://www.animenewsnetwork.com/all/rss.xml"},
]

# v2.18.36: noticias de cine y series (para «Series y pelis»), en el idioma de
# Miraru. Feeds comprobados el 16-12-2026 (todos traen imagen).
FUENTES_MEDIA: dict[str, list[dict]] = {
    "es": [{"id": "sensacine", "nombre": "SensaCine", "url": "https://www.sensacine.com/rss/noticias-cine.xml"},
           {"id": "sensacine-series", "nombre": "SensaCine Series", "url": "https://www.sensacine.com/rss/noticias-series.xml"},
           {"id": "espinof", "nombre": "Espinof", "url": "https://www.espinof.com/index.xml"}],
    "en": [{"id": "variety", "nombre": "Variety", "url": "https://variety.com/feed/"},
           {"id": "deadline", "nombre": "Deadline", "url": "https://deadline.com/feed/"},
           {"id": "slashfilm", "nombre": "/Film", "url": "https://www.slashfilm.com/feed/"}],
    "fr": [{"id": "allocine", "nombre": "AlloCiné", "url": "https://www.allocine.fr/rss/news.xml"},
           {"id": "allocine-series", "nombre": "AlloCiné Séries", "url": "https://www.allocine.fr/rss/news-series.xml"},
           {"id": "ecranlarge", "nombre": "Écran Large", "url": "https://www.ecranlarge.com/rss"}],
    "de": [{"id": "filmstarts", "nombre": "Filmstarts", "url": "https://www.filmstarts.de/rss/nachrichten.xml"},
           {"id": "moviepilot", "nombre": "Moviepilot", "url": "https://www.moviepilot.de/rss/news"},
           {"id": "serienjunkies", "nombre": "Serienjunkies", "url": "https://www.serienjunkies.de/rss/news.xml"}],
    "pt": [{"id": "pipoca", "nombre": "Pipoca Moderna", "url": "https://pipocamoderna.com.br/feed/"},
           {"id": "observatorio", "nombre": "Observatório do Cinema", "url": "https://observatoriodocinema.com.br/feed/"},
           {"id": "rapadura", "nombre": "Cinema com Rapadura", "url": "https://cinemacomrapadura.com.br/feed/"}],
}


def fuentes(tipo: str = "anime", lang: str = "es") -> list[dict]:
    """Las fuentes de anime (las de siempre) o las de cine y series del idioma."""
    if tipo == "media":
        return FUENTES_MEDIA.get((lang or "es")[:2], FUENTES_MEDIA["en"])
    return FUENTES

_TAGS = re.compile(r"<[^>]+>")


def _limpiar(texto: str, limite: int = 240) -> str:
    """Quita HTML y normaliza espacios de un resumen."""
    if not texto:
        return ""
    txt = html.unescape(_TAGS.sub(" ", texto))
    return re.sub(r"\s+", " ", txt).strip()[:limite]


def _imagen_de_item(item: ET.Element) -> str:
    """La imagen destacada puede venir en varios sitios según el portal."""
    for tag, attr in (
        ("{http://search.yahoo.com/mrss/}content", "url"),
        ("{http://search.yahoo.com/mrss/}thumbnail", "url"),
        ("enclosure", "url"),
    ):
        el = item.find(tag)
        if el is not None and el.get(attr):
            return html.unescape(el.get(attr) or "")
    # Último recurso: primera <img> incrustada en la descripción
    for tag in ("description", "{http://purl.org/rss/1.0/modules/content/}encoded"):
        el = item.find(tag)
        if el is not None and el.text:
            m = re.search(r'<img[^>]+src=["\']([^"\']+)', el.text)
            if m:
                return html.unescape(m.group(1))   # v2.18.36: «&amp;» en la URL daba 404
    return ""


def _fecha_iso(texto: str) -> str:
    """RFC-822 (formato de RSS) → ISO. Cadena vacía si no se puede."""
    if not texto:
        return ""
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(texto.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            continue
    return ""


def _texto(item: ET.Element, *tags: str) -> str:
    """Primer valor no vacío entre varios tags (RSS y Atom nombran distinto).

    Se define FUERA del bucle a propósito: como función anidada capturaba la
    variable del bucle por referencia, un patrón que rompe en cuanto la llamada
    deja de ser inmediata.
    """
    for t in tags:
        el = item.find(t)
        if el is not None:
            if el.text:
                return el.text
            if el.get("href"):        # Atom: <link href="...">
                return el.get("href") or ""
    return ""


def parsear_feed(xml_text: str, fuente: str = "", limite: int = 12) -> list[dict]:
    """Parsea un RSS/Atom y devuelve noticias normalizadas. Nunca lanza."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out: list[dict] = []
    for item in items[:limite]:
        titulo = _limpiar(_texto(item, "title", "{http://www.w3.org/2005/Atom}title"), 180)
        if not titulo:
            continue
        out.append({
            "titulo":   titulo,
            "link":     _texto(item, "link", "{http://www.w3.org/2005/Atom}link").strip(),
            "resumen":  _limpiar(_texto(item, "description", "{http://www.w3.org/2005/Atom}summary")),
            "imagen":   _imagen_de_item(item),
            "fecha":    _fecha_iso(_texto(item, "pubDate", "{http://www.w3.org/2005/Atom}updated")),
            "fuente":   fuente,
        })
    return out


def ordenar_por_fecha(noticias: list[dict]) -> list[dict]:
    """Más recientes primero; las que no traen fecha van al final."""
    return sorted(noticias, key=lambda n: n.get("fecha") or "", reverse=True)
