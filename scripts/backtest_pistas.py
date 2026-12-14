"""¿Sirven las pistas 👀? Para cada pista, compara lo que ganó de verdad el jugador señalado con lo que
le daba el mercado al cierre (sin margen). Si la pista aporta, el jugador debería ganar más (o menos) de lo esperado.

Uso: python scripts/backtest_pistas.py   ->  datos/backtest/pistas.json + resumen en pantalla
Solo usa información anterior a cada partido."""
import json, math, glob, sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import contexto as CX  # noqa: E402

F = {}
for ruta in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
    d = json.load(open(ruta, encoding="utf-8"))
    if isinstance(d, dict) and d.get("partidos"):
        F[d["id"]] = d


def dr(st):
    return st[1] / (100 - st[0]) if st and st[0] is not None and st[1] is not None and st[0] < 100 else None


def media(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def previos(f, d):
    return [p for p in f["partidos"] if p[0] < d and p[12] != "walkover"]


def forma(f, d):
    """Puntuación de forma (-2..+2) con los partidos de los 7 días anteriores, como en la chuleta."""
    hoy = date.fromisoformat(d)
    ps = previos(f, d)
    dias = lambda x: (hoy - date.fromisoformat(x)).days
    sem = [p for p in ps if dias(p[0]) <= 7]
    if not sem:
        return None, 0
    hg = media([dr(p[16]) for p in ps if dias(p[0]) > 7 and p[10] and p[16]])
    hp = media([dr(p[16]) for p in ps if dias(p[0]) > 7 and not p[10] and p[16]])
    par = [(dr(p[16]), hg if p[10] else hp) for p in sem if p[16] and dr(p[16]) is not None]
    par = [(x, b) for x, b in par if b]
    if not par:
        return 0.0, len(sem)
    diff = sum(x - b for x, b in par) / len(par)
    return max(-2, min(2, diff / 0.25)), len(sem)


def carga(f, d):
    hoy = date.fromisoformat(d)
    ps = previos(f, d)
    sem = [p for p in ps if (hoy - date.fromisoformat(p[0])).days <= 7]
    return len(sem), sum(p[13] or 0 for p in sem)


def retirada_reciente(f, d):
    hoy = date.fromisoformat(d)
    return any(p[12] == "retirada" and not p[10] and (hoy - date.fromisoformat(p[0])).days <= 21
               for p in f["partidos"] if p[0] < d)


def viaje(f, d, torneo, pais):
    hoy = date.fromisoformat(d)
    ps = [p for p in f["partidos"] if p[0] < d]
    if not ps or ps[0][1] == torneo:
        return None
    try:
        ga = CX.geo(torneo, pais)
        gb = CX.geo(ps[0][1], ps[0][23] if len(ps[0]) > 23 else None)
    except Exception:
        return None
    if not ga or not gb:
        return None
    return round(CX.distancia(ga, gb)), (hoy - date.fromisoformat(ps[0][0])).days


R = defaultdict(lambda: {"n": 0, "w": 0.0, "p": 0.0, "v": 0.0, "roi": 0.0, "nroi": 0})


def anota(clave, gana, prob, cuota):
    r = R[clave]
    r["n"] += 1; r["w"] += gana; r["p"] += prob; r["v"] += prob * (1 - prob)
    if cuota and cuota > 1:
        r["nroi"] += 1; r["roi"] += (cuota - 1) if gana else -1


vistos = set()
for pid, f in F.items():
    for p in f["partidos"]:
        rid = p[6]
        if p[12] != "completo" or rid not in F or p[14] is None or p[0] < "2025-08-01":
            continue
        clave = (p[0], tuple(sorted((pid, rid))))
        if clave in vistos:
            continue
        vistos.add(clave)
        q = next((x for x in F[rid]["partidos"] if x[0] == p[0] and x[6] == pid), None)
        if not q:
            continue
        d = p[0]
        lados = [(pid, p), (rid, q)]
        info = {}
        for jid, row in lados:
            fa, n = forma(F[jid], d)
            info[jid] = {"row": row, "prob": row[14] / 100, "gana": row[10], "cu": row[18] if len(row) > 18 else None,
                         "forma": fa, "nsem": n, "carga": carga(F[jid], d), "ret": retirada_reciente(F[jid], d)}
        A, B = info[pid], info[rid]
        # base: cualquiera (comprobación: debería salir ~0)
        anota("base (todos los jugadores)", A["gana"], A["prob"], A["cu"])
        # carga de partidos
        nA, nB = A["carga"][0], B["carga"][0]
        if max(nA, nB) >= 4 and abs(nA - nB) >= 2:
            X = A if nA > nB else B
            anota("🔋 llega con 2+ partidos más que su rival (y 4+)", X["gana"], X["prob"], X["cu"])
        mA, mB = A["carga"][1], B["carga"][1]
        if max(mA, mB) >= 360 and abs(mA - mB) >= 150:
            X = A if mA > mB else B
            anota("🔋 llega con 2,5 h más en pista en 7 días (y 6 h+)", X["gana"], X["prob"], X["cu"])
        # retirada reciente
        for X in (A, B):
            if X["ret"]:
                anota("🚩 se retiró en los últimos 21 días", X["gana"], X["prob"], X["cu"])
        # forma
        if A["nsem"] and B["nsem"] and A["forma"] is not None and B["forma"] is not None and abs(A["forma"] - B["forma"]) >= 1.2:
            X = A if A["forma"] > B["forma"] else B
            anota("🔥 llega en bastante mejor forma que su rival", X["gana"], X["prob"], X["cu"])
        for X in (A, B):
            if X["nsem"] and X["forma"] is not None and X["forma"] >= 0.9:
                anota("🔥 forma 'gran momento' (sin mirar al rival)", X["gana"], X["prob"], X["cu"])
            if X["nsem"] and X["forma"] is not None and X["forma"] <= -0.9:
                anota("📉 forma 'mal momento'", X["gana"], X["prob"], X["cu"])
        # mercado: movimiento apertura -> cierre
        if len(p) > 21 and p[21] and len(q) > 21 and q[21] and p[18] and q[18]:
            oa = (1 / p[21]) / (1 / p[21] + 1 / q[21]); ca = (1 / p[18]) / (1 / p[18] + 1 / q[18])
            mv = (ca - oa) * 100
            if abs(mv) >= 5:
                X = A if mv > 0 else B
                anota("💸 el mercado se movió 5+ pts hacia él (evaluado al cierre)", X["gana"], X["prob"], X["cu"])
                Xo = (oa if X is A else 1 - oa)
                r = R["💸 … y si le apostabas a la cuota de apertura"]
                ap = p[21] if X is A else q[21]
                r["n"] += 1; r["w"] += X["gana"]; r["p"] += Xo; r["v"] += Xo * (1 - Xo); r["nroi"] += 1
                r["roi"] += (ap - 1) if X["gana"] else -1
        # motivación por puntos (necesita un año de historial previo)
        if d >= "2026-08-01":
            hoy = date.fromisoformat(d)
            for jid in (pid, rid):
                X = info[jid]
                pseudo = {"partidos": [x for x in F[jid]["partidos"] if x[0] < d]}
                try:
                    dfs = CX.defensa(pseudo, hoy, 3) or []
                except Exception:
                    dfs = []
                if not dfs:
                    continue
                ahora = dfs[0]["pts"]
                fut = max(dfs[1:], key=lambda z: z["pts"]) if len(dfs) > 1 else {"pts": 0}
                if fut["pts"] >= 50 and fut["pts"] >= 3 * max(ahora, 1):
                    anota("🎯 defiende muchos puntos en las próximas semanas (puede dosificarse)", X["gana"], X["prob"], X["cu"])
                elif ahora >= 100:
                    anota("🎯 defiende 100+ puntos esta semana (le aprieta)", X["gana"], X["prob"], X["cu"])
        # viaje largo
        torneo, pais = p[1], (p[23] if len(p) > 23 else None)
        for jid in (pid, rid):
            v = viaje(F[jid], d, torneo, pais)
            if v and v[0] >= 5000 and v[1] <= 4:
                X = info[jid]
                anota("✈️ viene de 5.000+ km con 4 días o menos", X["gana"], X["prob"], X["cu"])

out = []
for k, r in R.items():
    if not r["n"]:
        continue
    exc = (r["w"] - r["p"]) / r["n"] * 100
    z = (r["w"] - r["p"]) / math.sqrt(r["v"]) if r["v"] else 0
    out.append({"pista": k, "n": r["n"], "gana_real": round(r["w"] / r["n"] * 100, 1), "gana_mercado": round(r["p"] / r["n"] * 100, 1),
                "diferencia": round(exc, 1), "z": round(z, 2),
                "roi_apostando_a_favor": round(r["roi"] / r["nroi"] * 100, 1) if r["nroi"] else None})
out.sort(key=lambda x: x["pista"])
(RAIZ / "datos" / "backtest").mkdir(parents=True, exist_ok=True)
json.dump(out, open(RAIZ / "datos" / "backtest" / "pistas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for x in out:
    print(f"{x['pista'][:70]:70} n={x['n']:5}  real {x['gana_real']:5.1f}%  mercado {x['gana_mercado']:5.1f}%  dif {x['diferencia']:+5.1f}  z {x['z']:+5.2f}  ROI {x['roi_apostando_a_favor']}")
