"""Historial de todos los avisos que te han llegado: docs/datos/historial.json (uno por jugador y partido).

registrar(): lo llaman el vigía y el cálculo diario con los avisos ya combinados. resolver(): cuando el partido termina, apunta
quién ganó, el marcador, el valor frente al cierre y lo ganado o perdido con 1 unidad a la cuota del aviso.
unir(): junta el historial de las dos copias sin perder nada."""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "docs" / "datos" / "historial.json"
MAX = 2000


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def guardar(L):
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    RUTA.write_text(json.dumps(sorted(L, key=lambda x: x["v"])[-MAX:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def registrar(dinero):
    L = {x["k"]: x for x in leer()}
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for a in dinero:
        if a["id"].startswith("x-") and a.get("de") in L:
            L[a["de"]]["vuelta"] = 1
        d = a.get("d")
        if not d:
            continue
        k = f"{d['mid']}|{d['jug']}"
        x = L.get(k)
        if not x:
            L[k] = {"k": k, "v": ahora, "ini": a["inicio"], **d}
        else:
            x["fam"] = [f for f in ("🆕", "🔷", "📉", "🏷️", "💸") if f in set(x["fam"]) | set(d["fam"])]
            for c in ("tor", "i"):
                if not x.get(c) and d.get(c):
                    x[c] = d[c]
            if d.get("wmx") and (not x.get("wmx") or (x["wmx"] < x["min"] <= d["wmx"])):
                x["wmx"] = d["wmx"]   # la primera vez que Winamax llega a la mínima
    guardar(list(L.values()))


def cogible(precios, nombres, ahora):
    """Lo que de verdad podías coger: la mejor cuota de tus casas la primera vez que se miran 5 minutos o más después del aviso (c5). Lo llama el vigía."""
    L, n = leer(), 0
    for x in L:
        m = x["mid"]
        if x.get("res") or "c5" in x or not precios.get(m) or x["jug"] not in nombres.get(m, ()):
            continue
        if 5 <= (ahora - datetime.fromisoformat(x["v"])).total_seconds() / 60 <= 120:
            x["c5"] = max(c[nombres[m].index(x["jug"])] for c in precios[m].values())
            n += 1
    if n:
        guardar(L)


def prueba(L=None):
    """Cómo va la prueba sin dinero: {"n": medidos que se podían coger, "v": valor medio, "volaron", "pend"} de los 🆕 y, aparte, del resto."""
    from combinar import INICIO
    out = {}
    for k, es in (("abre", lambda x: "🆕" in x["fam"]), ("resto", lambda x: "🆕" not in x["fam"])):
        G = [x for x in (leer() if L is None else L) if x["v"] >= INICIO and es(x)]
        R = [x for x in G if (x.get("res") or {}).get("val5") is not None]
        out[k] = {"n": len(R), "v": sum(x["res"]["val5"] for x in R) / len(R) if R else None, "volaron": sum("c5" in x and x["c5"] < x["min"] for x in G), "pend": sum(not x.get("res") for x in G)}
    return out


def apostada(x):
    """La cuota que habrías cogido: Winamax si llegaba a la mínima y otra no pagaba un 5% más; si no, la que más pagaba."""
    return (x["wmx"], "Winamax") if x.get("wmx") and x["wmx"] >= max(x["min"], .95 * x["cuota"]) else (x["cuota"], x["casa"])


def resolver():
    L = leer()
    falta = {x["mid"] for x in L if not x.get("res")}
    if not falta:
        return
    P = {}
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
        with open(p, newline="", encoding="utf-8") as fh:
            P.update({r["match_id"]: r for r in csv.DictReader(fh) if r["match_id"] in falta})
    for x in L:
        r = P.get(x["mid"])
        if x.get("res") or not r:
            continue
        if x["jug"] not in (r["ganador"], r["perdedor"]):
            ape = x["jug"].split()[0].lower()
            if (ape in r["ganador"].lower()) == (ape in r["perdedor"].lower()):
                continue
            gana = ape in r["ganador"].lower()
        else:
            gana = x["jug"] == r["ganador"]
        res = {"g": int(gana), "s": r["resultado"], "e": r["estado"], "id": [r["ganador_id" if gana else "perdedor_id"], r["fecha"], r["perdedor_id" if gana else "ganador_id"]]}
        try:
            a, b = float(r["cuota_cierre_ganador"]), float(r["cuota_cierre_perdedor"])
            a, b = (a, b) if gana else (b, a)
            res["val"] = round(apostada(x)[0] * (1 / a) / (1 / a + 1 / b) - 1, 4)
            if (x.get("c5") or 0) >= x["min"]:
                res["val5"] = round(x["c5"] * (1 / a) / (1 / a + 1 / b) - 1, 4)
        except (ValueError, TypeError, KeyError):
            pass
        x["res"] = res
    guardar(L)


def unir(mio, suyo):
    L = {x["k"]: dict(x) for x in suyo}
    for x in mio:
        y = L.get(x["k"])
        if not y:
            L[x["k"]] = x
            continue
        z = {**(x if x["v"] <= y["v"] else y)}   # vale el primero que lo vio
        z["fam"] = [f for f in ("🆕", "🔷", "📉", "🏷️", "💸") if f in set(x["fam"]) | set(y["fam"])]
        for c in ("res", "tor", "vuelta", "i", "c5"):
            if x.get(c) or y.get(c):
                z[c] = x.get(c) or y.get(c)
        ws = [w for w in (x.get("wmx"), y.get("wmx")) if w]
        if ws:
            z["wmx"] = next((w for w in ws if w >= z["min"]), ws[0])
        L[x["k"]] = z
    return list(L.values())
