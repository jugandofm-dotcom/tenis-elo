"""Cuotas de bet365 ES, Betfair ES y Pinnacle desde OddsPapi (plan gratis: 250 consultas al mes).
Se cruzan con nuestros partidos por el código de Flashscore. Cuenta las consultas en datos/oddspapi_uso.json
y no pasa nunca del tope (LIMITE). Clave en la variable de entorno ODDSPAPI_KEY."""
import json, os, re, unicodedata, urllib.request, urllib.parse, urllib.error
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
USO = RAIZ / "datos" / "oddspapi_uso.json"
MERC = json.load(open(RAIZ / "datos" / "oddspapi_mercados.json"))
BASE = "https://api.oddspapi.io/v4"
LIMITE = 240           # de 250 al mes, con margen
CASAS = {"pinnacle": "Pinnacle"}  # bet365 llega por Flashscore España; Betfair daba siempre 404 y gastaba consultas


def _uso():
    mes = date.today().strftime("%Y-%m")
    try:
        u = json.load(open(USO))
    except Exception:
        u = {}
    return u if u.get("mes") == mes else {"mes": mes, "n": 0}


def _get(ruta, **params):
    u = _uso()
    if u["n"] >= LIMITE:
        raise RuntimeError(f"tope de consultas del mes alcanzado ({u['n']})")
    params["apiKey"] = os.environ["ODDSPAPI_KEY"]
    url = f"{BASE}/{ruta}?{urllib.parse.urlencode(params)}"
    import time
    time.sleep(2.5)  # el plan gratis corta si se pregunta muy seguido (error 429)
    try:
        for intento in range(3):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    return json.load(r)
            except urllib.error.HTTPError as ex:
                if ex.code == 429 and intento < 2:
                    time.sleep(8 * (intento + 1)); continue
                if ex.code == 404:
                    return []  # esa casa no tiene cuotas en esos torneos
                raise
    finally:
        u["n"] += 1
        USO.parent.mkdir(parents=True, exist_ok=True)
        json.dump(u, open(USO, "w"))


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", " ", s).split()


def _apellido(nombre_op):
    """'Martin Manzano, Juan Cruz' -> ['martin','manzano']"""
    return _norm((nombre_op or "").split(",")[0])


def _orden(fx, a, b):
    """True si participant1 de OddsPapi es nuestro jugador A; False si es B; None si no se sabe."""
    p1, p2 = _apellido(fx.get("participant1Name")), _apellido(fx.get("participant2Name"))
    na, nb = _norm(a), _norm(b)
    enc = lambda ap, n: bool(ap) and n[:len(ap)] == ap
    if enc(p1, na) or enc(p2, nb):
        return True
    if enc(p1, nb) or enc(p2, na):
        return False
    return None


def _precio(mk, oid):
    o = (mk.get("outcomes") or {}).get(str(oid)) or {}
    pl = (o.get("players") or {}).get("0") or {}
    return pl.get("price")


def _leer(bo):
    """Mercados de una casa -> {'g':[p1,p2], 's1':[p1,p2], 'tot':{linea:[o,u]}, 'hcp':{linea_p1:[p1,p2]}}"""
    out = {"tot": {}, "hcp": {}}
    for mid, mk in (bo.get("markets") or {}).items():
        c = MERC.get(str(mid))
        if not c or mk.get("marketActive") is False:
            continue
        a, b = _precio(mk, c["o"][0]), _precio(mk, c["o"][1])
        if not a or not b:
            continue
        if c["t"] == "moneyline" and c["p"] == "result":
            out["g"] = [a, b]
        elif c["t"] == "moneyline" and c["p"] == "p1":
            out["s1"] = [a, b]
        elif c["t"] == "totals-games":
            out["tot"][c["h"]] = [a, b]
        elif c["t"] == "spreads-games":
            out["hcp"][c["h"]] = [a, b]
    return out


def enriquecer(lin, nombres, dia):
    """Añade bet365/Betfair a 'casas', 'set1', 'hcp_c', 'total_c' y Pinnacle en 'pinnacle' (sin tocar el precio justo)."""
    if not os.environ.get("ODDSPAPI_KEY"):
        print("OddsPapi: sin clave (ODDSPAPI_KEY), se omite")
        return 0
    d1 = (date.fromisoformat(dia) + timedelta(days=1)).isoformat()
    fx = _get("fixtures", sportId=12, **{"from": dia, "to": d1})
    por_fs = {}
    for f in fx if isinstance(fx, list) else []:
        fs = (f.get("externalProviders") or {}).get("flashscoreId")
        if fs in lin and f.get("hasOdds"):
            por_fs[fs] = f
    torneos = sorted({f["tournamentId"] for f in por_fs.values()})
    if not torneos:
        print("OddsPapi: ningún partido nuestro con cuotas")
        return 0
    fid_fs = {f["fixtureId"]: fs for fs, f in por_fs.items()}
    n = 0
    for slug, nombre in CASAS.items():
        for i in range(0, len(torneos), 5):
            try:
                res = _get("odds-by-tournaments", bookmaker=slug, tournamentIds=",".join(map(str, torneos[i:i + 5])))
            except Exception as ex:
                print(f"OddsPapi {slug}: {ex}")
                break
            for f in res if isinstance(res, list) else []:
                fs = fid_fs.get(f.get("fixtureId"))
                bo = (f.get("bookmakerOdds") or {}).get(slug)
                if not fs or not bo:
                    continue
                a, b = nombres.get(fs, ("", ""))
                orden = _orden(por_fs[fs], a, b)
                if orden is None:
                    continue
                L = _leer(bo)
                gira = (lambda x: x) if orden else (lambda x: [x[1], x[0]])
                v = lin[fs]
                if slug == "pinnacle":
                    if L.get("g"):
                        v["pinnacle"] = gira(L["g"])
                    if L.get("s1"):
                        v["pin_s1"] = gira(L["s1"])
                    if v.get("total") and L["tot"].get(v["total"][0]):
                        v["pin_tot"] = L["tot"][v["total"][0]]
                    if v.get("hcp"):
                        x = L["hcp"].get(v["hcp"][0] if orden else -v["hcp"][0])
                        if x:
                            v["pin_hcp"] = gira(x)
                    continue
                if L.get("g") and v.get("casas") is not None:
                    v["casas"][nombre] = gira(L["g"]); n += 1
                if L.get("s1"):
                    v.setdefault("set1", {})[nombre] = gira(L["s1"])
                if v.get("total") and L["tot"].get(v["total"][0]):
                    v.setdefault("total_c", {})[nombre] = L["tot"][v["total"][0]]
                if v.get("hcp"):
                    ln = v["hcp"][0] if orden else -v["hcp"][0]   # línea vista desde participant1
                    x = L["hcp"].get(ln)
                    if x:
                        v.setdefault("hcp_c", {})[nombre] = gira(x)
    print(f"OddsPapi: {n} cuotas de bet365/Betfair añadidas · consultas este mes: {_uso()['n']}")
    return n
