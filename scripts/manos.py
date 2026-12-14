"""Con qué mano juega cada jugador (diestro / zurdo), sacado de Tennis Explorer (y si no, de Tennis Abstract).

Tennis Abstract enseña en la ficha de cada jugador "Plays: Right / Left". Solo se consulta a los jugadores
de los partidos de la chuleta que aún no tenemos, con pausa entre peticiones y un máximo por pasada,
y se guarda para siempre en datos/manos.json ({id_flashscore: "L" | "R"}).
El nombre de la página sale de la dirección de Flashscore (p. ej. /player/aguilar-cardozo-federico/ → FedericoAguilarCardozo).
"""
import json, re, time, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "manos.json"
MAX_POR_PASADA = 150


def _carga():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except Exception:
        return {"manos": {}, "intentos": {}}


def _slugs_ta(nombre, url):
    """Nombres posibles de la página de Tennis Abstract, del más probable al menos.
    'Aguilar Cardozo F.' + '.../player/aguilar-cardozo-federico/ID/' -> 'FedericoAguilarCardozo', ..."""
    m = re.search(r"/player/([^/]+)/", url or "")
    if not m:
        return []
    partes = m.group(1).split("-")
    limpio = lambda t: unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().capitalize()
    n_ape = len([t for t in (nombre or "").split() if not t.endswith(".")]) or 1
    out = []
    for k in dict.fromkeys([n_ape, 1, 2, len(partes) - 1]):
        if 1 <= k < len(partes):
            out.append("".join(limpio(t) for t in partes[k:] + partes[:k]))
            out.append("".join(limpio(t) for t in partes[k:k + 1] + partes[:k]))  # solo el primer nombre
    return list(dict.fromkeys(out))


def mano_ta(slug, mujer):
    url = f"https://www.tennisabstract.com/cgi-bin/{'w' if mujer else ''}player.cgi?p={slug}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (tenis-elo)"}), timeout=30) as r:
        t = r.read().decode("utf-8", "replace")
    m = re.search(r"Plays:\s*(?:<[^>]+>\s*)*(Right|Left)", t) or re.search(r"""var\s+hand\s*=\s*['"]([RL])['"]""", t)
    if not m:
        return None
    return "L" if m.group(1) in ("Left", "L") else "R"


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (tenis-elo)"}), timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def _norm(t):
    return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()


def mano_te(url_fs, nombre):
    """Tennis Explorer: ficha /player/<apellidos>/ con "Plays: right/left". Si el apellido es común, usa su buscador
    y comprueba que el nombre de pila coincide."""
    m = re.search(r"/player/([^/]+)/", url_fs or "")
    if not m:
        return None
    partes = m.group(1).split("-")
    n_ape = len([t for t in (nombre or "").split() if not t.endswith(".")]) or 1
    ape, nom = partes[:n_ape], partes[n_ape:]

    def lee(html):
        mm = re.search(r"Plays:\s*(right|left)", html, re.I)
        tit = re.search(r"<title>([^<]+)</title>", html)
        if not mm or not tit:
            return None
        t = _norm(tit.group(1))
        if nom and _norm(nom[0]) not in t:
            return None  # otro jugador con el mismo apellido
        return "L" if mm.group(1).lower() == "left" else "R"

    try:
        h = lee(_get(f"https://www.tennisexplorer.com/player/{'-'.join(ape)}/"))
        if h:
            return h
    except Exception:
        pass
    try:  # buscador de jugadores
        res = _get("https://www.tennisexplorer.com/list-players/?search-text-pl=" + urllib.parse.quote(" ".join(ape)))
        for enlace, txt in re.findall(r'href="(/player/[^"]+/)"[^>]*>([^<]+)</a>', res):
            if nom and _norm(nom[0]) in _norm(txt) and all(_norm(a) in _norm(txt) for a in ape):
                time.sleep(0.5)
                h = lee(_get("https://www.tennisexplorer.com" + enlace))
                if h:
                    return h
    except Exception:
        pass
    return None


def completar(jugadores):
    """jugadores: lista de (id, nombre, url_flashscore, es_mujer). Busca los que falten y guarda."""
    d = _carga()
    manos, intentos = d.setdefault("manos", {}), d.setdefault("intentos3", {})
    d.pop("intentos", None)
    d.pop("intentos2", None)
    hoy = datetime.now(timezone.utc).date()
    nuevos = hechos = 0
    for jid, nombre, url, mujer in jugadores:
        if jid in manos or hechos >= MAX_POR_PASADA:
            continue
        ult = intentos.get(jid)
        if ult and (hoy - datetime.fromisoformat(ult).date()).days < 30:
            continue
        hechos += 1
        h = mano_te(url, nombre)  # primero Tennis Explorer
        slugs = [] if h else _slugs_ta(nombre, url)
        for slug in slugs[:3]:  # si no, Tennis Abstract
            try:
                h = mano_ta(slug, mujer)
            except Exception as ex:
                h = None
            if h:
                break
            time.sleep(0.5)
        if h:
            manos[jid] = h
            nuevos += 1
        else:
            intentos[jid] = hoy.isoformat()
        time.sleep(0.8)
    if hechos:
        d["hora"] = datetime.now(timezone.utc).isoformat()
        RUTA.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print(f"Manos (Tennis Explorer / Tennis Abstract): {nuevos} encontradas de {hechos} consultadas; {len(manos)} en total, "
              f"{sum(1 for v in manos.values() if v == 'L')} zurdos")
    return manos
