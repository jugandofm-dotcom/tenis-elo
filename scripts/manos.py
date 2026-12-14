"""Con qué mano juega cada jugador (diestro / zurdo), sacado de Tennis Abstract.

Tennis Abstract enseña en la ficha de cada jugador "Plays: Right / Left". Solo se consulta a los jugadores
de los partidos de la chuleta que aún no tenemos, con pausa entre peticiones y un máximo por pasada,
y se guarda para siempre en datos/manos.json ({id_flashscore: "L" | "R"}).
El nombre de la página sale de la dirección de Flashscore (p. ej. /player/aguilar-cardozo-federico/ → FedericoAguilarCardozo).
"""
import json, re, time, unicodedata, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "manos.json"
MAX_POR_PASADA = 60


def _carga():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except Exception:
        return {"manos": {}, "intentos": {}}


def _slug_ta(nombre, url):
    """'Aguilar Cardozo F.' + '.../player/aguilar-cardozo-federico/ID/' -> 'FedericoAguilarCardozo'."""
    m = re.search(r"/player/([^/]+)/", url or "")
    if not m:
        return None
    partes = m.group(1).split("-")
    n_ape = len([t for t in (nombre or "").split() if not t.endswith(".")]) or 1
    ape, nom = partes[:n_ape], partes[n_ape:]
    limpio = lambda t: unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode()
    return "".join(limpio(t).capitalize() for t in nom + ape)


def mano_ta(slug, mujer):
    url = f"https://www.tennisabstract.com/cgi-bin/{'w' if mujer else ''}player.cgi?p={slug}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (tenis-elo)"}), timeout=30) as r:
        t = r.read().decode("utf-8", "replace")
    m = re.search(r"Plays:\s*(?:<[^>]+>\s*)*(Right|Left)", t) or re.search(r"""var\s+hand\s*=\s*['"]([RL])['"]""", t)
    if not m:
        return None
    return "L" if m.group(1) in ("Left", "L") else "R"


def completar(jugadores):
    """jugadores: lista de (id, nombre, url_flashscore, es_mujer). Busca los que falten y guarda."""
    d = _carga()
    manos, intentos = d.setdefault("manos", {}), d.setdefault("intentos", {})
    hoy = datetime.now(timezone.utc).date()
    nuevos = hechos = 0
    for jid, nombre, url, mujer in jugadores:
        if jid in manos or hechos >= MAX_POR_PASADA:
            continue
        ult = intentos.get(jid)
        if ult and (hoy - datetime.fromisoformat(ult).date()).days < 30:
            continue
        slug = _slug_ta(nombre, url)
        if not slug:
            continue
        hechos += 1
        try:
            h = mano_ta(slug, mujer)
        except Exception as ex:
            h = None
            if hechos <= 3:
                print("Aviso manos:", slug, ex)
        if h:
            manos[jid] = h
            nuevos += 1
        else:
            intentos[jid] = hoy.isoformat()
        time.sleep(0.8)
    if hechos:
        d["hora"] = datetime.now(timezone.utc).isoformat()
        RUTA.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print(f"Manos (Tennis Abstract): {nuevos} encontradas de {hechos} consultadas; {len(manos)} en total, "
              f"{sum(1 for v in manos.values() if v == 'L')} zurdos")
    return manos
