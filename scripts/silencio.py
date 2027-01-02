"""Silencio de 0:00 a 8:00 (hora de España): ni Telegram ni la app avisan; por la mañana sale todo lo que siga vivo en el mensaje de buenos días.
La app del móvil suena con lo que haya en la clave «dinero» de docs/alertas.json: de noche se publica en «noche», y la web lee las dos.
Uso: python scripts/silencio.py   (justo antes de subir los archivos)"""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RUTA = Path(__file__).resolve().parent.parent / "docs" / "alertas.json"
DESDE, HASTA = 0, 8
MADRID = ZoneInfo("Europe/Madrid")


def callado(ahora=None):
    return DESDE <= (ahora.astimezone(MADRID) if ahora else datetime.now(MADRID)).hour < HASTA


def de_noche(iso):
    """¿Ese aviso salió mientras dormías?"""
    return callado(datetime.fromisoformat(iso.replace("Z", "+00:00")))


def aplicar(d, noche):
    """Pasa los avisos de una clave a la otra según la hora, sin repetir ninguno."""
    L = list({a["id"]: a for a in (d.get("noche") or []) + (d.get("dinero") or [])}.values()) if noche else d.get("dinero") or []
    if noche:
        d["dinero"], d["noche"] = [], L
    else:
        d["dinero"], d["noche"] = L, []
    from combinar import suena
    d["noche"] += [a for a in d["dinero"] if not suena(a)]   # en prueba: se ven en la web, pero el móvil no suena
    d["dinero"] = [a for a in d["dinero"] if suena(a)]
    return d


def guardar():
    try:
        d = json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if d.get("dinero_crudo") is not None:   # la lista se rehace desde los avisos en bruto, para no arrastrar los de otra hora
        from combinar import combinar
        d["dinero"], d["noche"] = combinar(d["dinero_crudo"]), []
    RUTA.write_text(json.dumps(aplicar(d, callado()), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    guardar()
