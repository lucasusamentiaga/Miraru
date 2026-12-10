"""Tus estrenos en el calendario del móvil o de Google (v2.18.25).

Un archivo .ics con los próximos episodios de lo que sigues (4 semanas). Se
importa una vez en Google Calendar, Outlook o el calendario del iPhone/Android.
No se actualiza solo: para eso el calendario tendría que leerlo de internet y
Miraru vive en tu PC. Vuelve a exportarlo cuando quieras (o pídeselo al bot de
Telegram con /calendario).
"""
from __future__ import annotations

import datetime
import hashlib


def _esc(t: str) -> str:
    return str(t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _plegar(linea: str) -> str:
    """Líneas de 75 octetos como pide el estándar (RFC 5545)."""
    b = linea.encode("utf-8")
    if len(b) <= 75:
        return linea
    partes, actual = [], b""
    for ch in linea:
        c = ch.encode("utf-8")
        if len(actual) + len(c) > (75 if not partes else 74):
            partes.append(actual.decode("utf-8"))
            actual = b""
        actual += c
    partes.append(actual.decode("utf-8"))
    return "\r\n ".join(partes)


def generar(salen: list[tuple[float, str, int]], duracion_min: int = 24, url_de=None) -> bytes:
    """[(timestamp, nombre, episodio)] → el .ics (UTF-8, CRLF)."""
    ahora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Miraru//Estrenos//ES", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", "X-WR-CALNAME:Miraru · estrenos", "X-WR-TIMEZONE:Europe/Madrid",
              "REFRESH-INTERVAL;VALUE=DURATION:P1D"]
    for at, nombre, ep in sorted(salen):
        ini = datetime.datetime.fromtimestamp(at, datetime.timezone.utc)
        fin = ini + datetime.timedelta(minutes=duracion_min)
        uid = hashlib.sha1(f"{nombre}|{ep}".encode()).hexdigest()[:20] + "@miraru"
        lineas += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{ahora}",
                   f"DTSTART:{ini.strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{fin.strftime('%Y%m%dT%H%M%SZ')}",
                   f"SUMMARY:{_esc(f'{nombre} · ep {ep}')}",
                   f"DESCRIPTION:{_esc(f'Episodio {ep} de {nombre}.')}", "TRANSP:TRANSPARENT"]
        url = url_de(nombre, ep) if url_de else ""
        if url:
            lineas.append(f"URL:{_esc(url)}")
        lineas.append("END:VEVENT")
    lineas.append("END:VCALENDAR")
    return ("\r\n".join(_plegar(x) for x in lineas) + "\r\n").encode("utf-8")
