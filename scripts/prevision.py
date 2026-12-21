"""Previsión de la cuota de cierre: aprende hacia dónde se mueve la cuota desde que abre (no quién gana).

Usa solo lo que se sabía antes del día del partido: cuota de apertura y su margen, Elo propio (total y de superficie),
ranking, cuánto se ha movido el mercado hacia cada jugador en sus últimos partidos, resultados frente a la cuota,
DR reciente, partidos de la semana, días parado y circuito.

Reglas fijadas con mar-jun 2026 y probadas UNA vez en jul-dic 2026 (partidos no vistos): cuando prevé 2+ pts,
acierta la dirección el 75% (n=557), mueve +2,95 pts de media y la cuota de apertura es un 5,9% (±1,0) mejor que la de cierre.
A la cuota MEDIA de apertura eso solo cubre el margen (-0,6% frente al cierre sin margen): hace falta coger una casa que pague
por encima de la media. Por eso el aviso exige cuota × probabilidad prevista >= 1.

python scripts/prevision.py --prueba   -> repite la prueba
"""
import csv, json, math, sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "prevision.json"
MADRID = timezone(timedelta(hours=1))
UMBRAL = 0.02      # puntos de probabilidad que debe prever desde la apertura
QUEDA = 0.015      # y lo que aún debe faltar por moverse cuando avisamos
NS = 12            # los primeros 12 rasgos cambian de signo al cambiar de lado
TOURN = {"atp": 0, "wta": 1, "challenger-men": 2, "challenger-women": 3}


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


lg = lambda p: math.log(p / (1 - p))
sg = lambda x: 1 / (1 + math.exp(-x))
sin_margen = lambda a, b: (1 / a) / (1 / a + 1 / b)
_m = lambda v: sum(v) / len(v) if v else 0.0


class Jug:
    def __init__(s):
        s.e, s.n, s.sup, s.h, s.mv, s.res = 1500.0, 0, defaultdict(lambda: [1500.0, 0]), [], [], []


def _ini(j, rk):
    if j.n == 0 and rk:
        j.e = 1900 - 117 * math.log(max(rk, 1))


def _dr(sv, w1, w2, osv, o1, o2):
    a, b = (sv - w1 - w2) / sv, (osv - o1 - o2) / osv
    return b / a if a > 0 else None


def rasgos(a, b, ra, rb, oa, ob, sup, tour, ronda, f):
    """Rasgos del partido vistos desde el lado A (None si no hay datos suficientes)."""
    if not all(x and x > 1 for x in (oa, ob)) or a.n < 5 or b.n < 5:
        return None
    po = sin_margen(oa, ob)
    if not 0.05 < po < 0.95:
        return None
    L = lg(po)
    el = lambda j: 0.6 * j.e + 0.4 * j.sup[sup][0] if j.sup[sup][1] >= 5 else j.e

    def fe(j):
        h = [x for x in j.h if (f - x[0]).days <= 60]
        drs = [x[1] for x in h if x[1]]
        return [_m(j.mv[-8:]) * min(1, len(j.mv) / 8), _m(j.res[-10:]), len([x for x in h if (f - x[0]).days <= 7]),
                min(90, (f - j.h[-1][0]).days) if j.h else 90, math.log(max(0.4, min(2.5, _m(drs[-6:]) or 1)))]
    x = [L, (el(a) - el(b)) * math.log(10) / 400 - L, (math.log(rb) - math.log(ra)) * 0.45 - L if ra and rb else 0.0]
    x += [p - q for p, q in zip(fe(a), fe(b))]
    t = TOURN.get(tour, 2)
    x += [x[1] * (t == k) for k in range(4)]
    return x + [1 / oa + 1 / ob - 1, t, float((ronda or "").startswith("Q")), abs(L)]


def recorrer():
    """Recorre todos los partidos en orden. Devuelve (jugadores al día, X, info). Los rasgos de un día se calculan antes de usar sus resultados."""
    R = []
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        with open(p, newline="", encoding="utf-8") as fh:
            R += list(csv.DictReader(fh))
    R.sort(key=lambda r: (r["fecha"], r["match_id"]))
    P, X, M, i = defaultdict(Jug), [], [], 0
    while i < len(R):
        k = i
        while k < len(R) and R[k]["fecha"] == R[i]["fecha"]:
            k += 1
        f = date.fromisoformat(R[i]["fecha"])
        for r in R[i:k]:
            w = r["ganador_id"] < r["perdedor_id"]
            A, B = ("ganador", "perdedor") if w else ("perdedor", "ganador")
            a, b, ra, rb = P[r[A + "_id"]], P[r[B + "_id"]], fl(r[A + "_rank"]), fl(r[B + "_rank"])
            _ini(a, ra); _ini(b, rb)
            oa, ob, ca, cb = [fl(r[f"cuota_{q}_{z}"]) for q in ("apertura", "cierre") for z in (A, B)]
            if r["estado"] == "walkover" or not all(x and x > 1 for x in (oa, ob, ca, cb)):
                continue
            pc = sin_margen(ca, cb)
            x = rasgos(a, b, ra, rb, oa, ob, r["superficie"], r["tour"], r["ronda"], f)
            if x and 0.02 < pc < 0.98:
                X.append(x); M.append((r["fecha"], sin_margen(oa, ob), pc, int(w), oa, ob, ca, cb))
        for r in R[i:k]:
            if r["estado"] == "walkover":
                continue
            a, b, s = P[r["ganador_id"]], P[r["perdedor_id"]], r["superficie"]
            _ini(a, fl(r["ganador_rank"])); _ini(b, fl(r["perdedor_rank"]))
            e = 1 / (1 + 10 ** ((b.e - a.e) / 400)); es = 1 / (1 + 10 ** ((b.sup[s][0] - a.sup[s][0]) / 400))
            ka, kb = 250 / (a.n + 5) ** 0.4, 250 / (b.n + 5) ** 0.4
            a.e += ka * (1 - e); b.e -= kb * (1 - e); a.n += 1; b.n += 1
            for j, g in ((a, 1), (b, -1)):
                if j.sup[s][1] == 0:
                    j.sup[s][0] = j.e
                j.sup[s][0] += g * 250 / (j.sup[s][1] + 5) ** 0.4 * (1 - es); j.sup[s][1] += 1
            q = [fl(r[c]) for c in ("w_svpt", "w_1stWon", "w_2ndWon", "l_svpt", "l_1stWon", "l_2ndWon")]
            d = _dr(*q) if all(v is not None and v >= 0 for v in q) and q[0] and q[3] else None
            a.h.append((f, d)); b.h.append((f, 1 / d if d else None))
            o = [fl(r[c]) for c in ("cuota_apertura_ganador", "cuota_apertura_perdedor", "cuota_cierre_ganador", "cuota_cierre_perdedor")]
            if all(v and v > 1 for v in o):
                po, pc = sin_margen(o[0], o[1]), sin_margen(o[2], o[3])
                a.mv.append(pc - po); b.mv.append(po - pc); a.res.append(1 - pc); b.res.append(pc - 1)
        i = k
    return P, X, M


def _espejo(A):
    B = A.copy(); B[:, :NS] *= -1
    return B


def entrenar(X, M):
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.array(X)
    T = np.clip([lg(m[2]) - lg(m[1]) for m in M], -1, 1)
    c = HistGradientBoostingRegressor(max_iter=250, learning_rate=0.04, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=5.0, random_state=0)
    return c.fit(np.vstack([X, _espejo(X)]), np.r_[T, -T])


def aplicar(c, X, pos):
    """Probabilidad de cierre prevista del lado A."""
    import numpy as np
    X = np.array(X)
    return [sg(lg(p) + d) for p, d in zip(pos, (c.predict(X) - c.predict(_espejo(X))) / 2)]


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except Exception:
        return {}


def actualizar(partidos, aperturas):
    """partidos: registros de vistos.json; aperturas: {matchId: [c1, c2]}. Guarda {matchId: {"o": prob. apertura J1, "p": prevista, "ini"}}."""
    ahora = datetime.now(timezone.utc)
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    prev = {k: v for k, v in leer().items() if t(v["ini"]) > ahora}
    pend = [r for r in partidos if r.get("matchId") in aperturas and r["matchId"] not in prev and r.get("startTime") and t(r["startTime"]) > ahora]
    if pend:
        P, X, M = recorrer()
        fila = []
        for r in pend:
            a, b = r.get("player1") or {}, r.get("player2") or {}
            ia, ib = a.get("playerId"), b.get("playerId")
            oa, ob = aperturas[r["matchId"]]
            if ia not in P or ib not in P:
                continue
            x = rasgos(P[ia], P[ib], fl(a.get("rank") or r.get("player1Rank")), fl(b.get("rank") or r.get("player2Rank")), oa, ob,
                       r.get("surface") or "", r.get("tour"), r.get("round"), t(r["startTime"]).astimezone(MADRID).date())
            if x:
                fila.append((r, x, sin_margen(oa, ob)))
        if fila:
            ds = [i for i, m in enumerate(M) if m[0] >= "2025-02-01"]
            c = entrenar([X[i] for i in ds], [M[i] for i in ds])
            for (r, _, po), ph in zip(fila, aplicar(c, [x for _, x, _ in fila], [p for *_, p in fila])):
                prev[r["matchId"]] = {"o": round(po, 4), "p": round(ph, 4), "ini": r["startTime"]}
        print(f"Previsión de cierre: {len(fila)} partidos nuevos, {len(prev)} en total")
    RUTA.write_text(json.dumps(prev, separators=(",", ":")), encoding="utf-8")
    return prev


def oportunidad(pv, p_ahora, casas):
    """(lado, casa, cuota, cuota mínima, pts que faltan) si la cuota va a bajar, aún falta y tu mejor casa paga con valor."""
    if not pv or not p_ahora or not casas:
        return None
    for lado, s in ((0, 1), (1, -1)):
        if (pv["p"] - pv["o"]) * s < UMBRAL or (pv["p"] - p_ahora) * s < QUEDA:
            continue
        casa, c = max(casas.items(), key=lambda kv: kv[1][lado])
        ph = pv["p"] if lado == 0 else 1 - pv["p"]
        if 1.3 <= c[lado] <= 4 and c[lado] * ph >= 1:
            return lado, casa, c[lado], math.ceil(100 / ph) / 100, abs(pv["p"] - p_ahora) * 100
    return None


def prueba():
    _, X, M = recorrer()
    tr = [i for i, m in enumerate(M) if "2025-02-01" <= m[0] < "2026-07-01"]
    te = [i for i, m in enumerate(M) if m[0] >= "2026-07-01"]
    c = entrenar([X[i] for i in tr], [M[i] for i in tr])
    n = ok = 0; clv = 0.0
    for i, ph in zip(te, aplicar(c, [X[i] for i in te], [M[i][1] for i in te])):
        _, po, pc, w, oa, ob, ca, cb = M[i]
        s = 1 if ph > po else -1
        o, z = (oa, ca) if s == 1 else (ob, cb)
        if abs(ph - po) < UMBRAL or not 1.3 <= o <= 4:
            continue
        n += 1; ok += (pc - po) * s > 0; clv += o / z - 1
    print(f"Prueba jul-dic 2026: {n} partidos, dirección {ok / n:.0%}, cuota {clv / n:+.1%} mejor que el cierre")


if __name__ == "__main__":
    prueba()
