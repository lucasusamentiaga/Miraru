"""v2.18.38: «Títulos vistos» se puede abrir como lista."""
import importlib

from fastapi.testclient import TestClient


def test_lista_de_titulos_vistos(db, monkeypatch):
    import main
    importlib.reload(main)
    db.guardar_anime({"nombre": "Frieren", "anilist_id": 1, "estado_usuario": "completado", "puntuacion": 9, "tipo": "anime"})
    db.guardar_anime({"nombre": "Mob Psycho 100", "anilist_id": 2, "estado_usuario": "completado", "tipo": "anime"})
    db.guardar_anime({"nombre": "Mob Psycho 100 II", "anilist_id": 3, "estado_usuario": "viendo", "tipo": "anime"})
    db.guardar_anime({"nombre": "Pendiente", "anilist_id": 4, "estado_usuario": "pendiente", "tipo": "anime"})
    db.guardar_anime({"nombre": "Berserk", "anilist_id": 5, "estado_usuario": "completado", "tipo": "manga"})
    db.guardar_media({"titulo": "Matrix", "tipo": "pelicula", "tmdb_id": 603})
    db.actualizar_media(db.listar_media()[0]["id"], {"estado_usuario": "completado"})
    monkeypatch.setattr(main, "_relaciones_guardadas", lambda: {2: [3], 3: [2]})
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        d = c.get("/api/stats/titulos-vistos").json()
        nombres = [f["nombre"] for f in d["titulos"]]
        assert d["total"] == 2 and "Frieren" in nombres and "Pendiente" not in nombres and "Berserk" not in nombres
        mob = next(f for f in d["titulos"] if f["nombre"] != "Frieren")
        assert mob["partes"] == 2 and mob["terminadas"] == 1 and mob["ir"] == "Mob Psycho 100"
        assert c.get("/api/stats").json()["titles_watched"] == d["total"]          # la cifra y la lista cuadran
        t = c.get("/api/stats/titulos-vistos?ambito=total").json()
        assert t["total"] == 4 and {f["tipo"] for f in t["titulos"]} == {"anime", "manga", "pelicula"}
        assert c.get("/api/stats/total").json()["titulos_vistos"] == t["total"]
