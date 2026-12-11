"""
Modelo de cuotas de valor en tenis (misma lógica que la calculadora web).

Uso SIN cuotas de la casa (lo normal): chuleta de cuotas mínimas

    from modelo_tenis_valor import chuleta, imprimir_chuleta
    imprimir_chuleta(chuleta(partido))   # partido igual que abajo, sin "cuotas"

Uso CON cuotas de la casa (opcional):

    from modelo_tenis_valor import analizar, imprimir
    partido = {
        "circuito": "CH",            # "ATP", "WTA" o "CH" (Challenger)
        "superficie": "dura",        # "dura", "tierra", "hierba", "cubierta"
        "grand_slam": False,
        "next_gen": False,           # Next Gen ATP Finals (solo ATP)
        "A": {"nombre": "Hiroki Moriya", "elo": 1339.0, "elo_sup": 1309.4, "spw": 60.5, "rpw": 39.7, "itf": 0, "atp": 0},
        "B": {"nombre": "Florent Bax",   "elo": 1347.4, "elo_sup": 1319.9, "spw": 66.0, "rpw": 37.6, "itf": 0, "atp": 0},
        # "itf" y "atp": % de los partidos de la muestra de saque/resto jugados en ITF y en ATP/WTA (0-100).
        # Se ajustan los % por el nivel de los rivales: -3 puntos con toda la muestra en ITF, +2 con toda en ATP.
        "peso_elo": 50,              # 0-100 (% del Elo en la mezcla)
        "peso_elo_sup": 100,         # 100 si elo_sup es hElo/cElo/gElo de Tennis Abstract
        "fuente_elo": "TA",          # "TA" (Tennis Abstract) o "CA" (Challenger Analytics: exige +3% de valor)
        "indice_velocidad": None,    # índice TennisForesight (100 = media). Si se pone, ignora velocidad y altura
        "velocidad": None,           # -2 muy lenta, -1 lenta, 0 normal, 1 rápida, 2 muy rápida, None = media
        "altura": 0,                 # 0, 0.5 (500-1200 m), 1.5 (1200-2000 m), 2.5 (>2000 m)
        "cuotas": {                  # cuotas decimales de la casa (None si no hay)
            "ganador": [1.95, 1.85],
            "handicap_sets": {"linea": -1.5, "cuotas": [3.20, 1.33]},
            "handicap_juegos": {"linea": -2.5, "cuotas": [2.10, 1.70]},
            "total_juegos": {"linea": 22.5, "cuotas": [1.80, 1.95]},
        },
    }
    res = analizar(partido, banca=1000, kelly=25, tope=3, valor_min=None)
    imprimir(res)

Cualquier dato que falte se pone como None. Reglas del modelo:
- Si falta el Elo de alguno, se usa solo saque/resto. Si faltan SPW/RPW de alguno, se usa solo Elo.
- Si solo hay Elo, fiarse solo del ganador: hándicap de juegos y total salen de medias del circuito.
- valor_min None = 3% ATP, 4% WTA, 5% Challenger.
"""
import math

AVG = {"ATP": {"hard": .64, "clay": .62, "grass": .67, "indoor": .65},
       "WTA": {"hard": .56, "clay": .55, "grass": .58, "indoor": .57},
       "CH": {"hard": .63, "clay": .61, "grass": .66, "indoor": .64}}
MINEDGE = {"ATP": 3, "WTA": 4, "CH": 5}
NORM = {"hard": 105, "clay": 80, "grass": 140, "indoor": 130}
SURF = {"dura": "hard", "tierra": "clay", "hierba": "grass", "cubierta": "indoor",
        "hard": "hard", "clay": "clay", "grass": "grass", "indoor": "indoor"}
STD = {"G": 6, "tbAt": 6, "noAd": False}
NG = {"G": 4, "tbAt": 3, "noAd": True}


def _ok(v):
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v) and v > 0


def hold(p, no_ad=False):
    q = 1 - p
    deuce = p if no_ad else p * p / (1 - 2 * p * q)
    return p ** 4 * (1 + 4 * q + 10 * q * q) + 20 * p ** 3 * q ** 3 * deuce


def _tb_srv(k):
    if k == 0:
        return 0
    return 1 if ((k - 1) >> 1) % 2 == 0 else 0


def tiebreak(pS, pR, t):
    memo = {}

    def f(a, b):
        if a >= t and a - b >= 2:
            return 1.0
        if b >= t and b - a >= 2:
            return 0.0
        k = a + b
        w = pS if _tb_srv(k) == 0 else 1 - pR
        if a == b and a >= t - 1:
            w2 = pS if _tb_srv(k + 1) == 0 else 1 - pR
            x, y = w * w2, (1 - w) * (1 - w2)
            return x / (x + y)
        if (a, b) in memo:
            return memo[(a, b)]
        r = w * f(a + 1, b) + (1 - w) * f(a, b + 1)
        memo[(a, b)] = r
        return r
    return f(0, 0)


def set_dist(pA, pB, F, t, fm=STD):
    hA, hB = hold(pA, fm["noAd"]), hold(pB, fm["noAd"])
    T, G = fm["tbAt"], fm["G"]
    out, cur = [], {(0, 0): 1.0}
    for n in range(2 * T + 1):
        nx = {}
        for (i, j), pr in cur.items():
            if i == T and j == T:
                tA = tiebreak(pA, pB, t) if F == 0 else 1 - tiebreak(pB, pA, t)
                out += [(T + 1, T, pr * tA), (T, T + 1, pr * (1 - tA))]
                continue
            sv = F if n % 2 == 0 else 1 - F
            wA = hA if sv == 0 else 1 - hB
            for a, b, q in ((i + 1, j, wA), (i, j + 1, 1 - wA)):
                p2 = pr * q
                if (a >= G and a - b >= 2) or (b >= G and b - a >= 2):
                    out.append((a, b, p2))
                else:
                    nx[(a, b)] = nx.get((a, b), 0) + p2
        cur = nx
    return out


def match(pA, pB, bo5, finT, win_only=False, fm=STD):
    W = 3 if bo5 else 2
    cache = {}

    def sd(F, fin):
        key = (F, fin)
        if key not in cache:
            cache[key] = set_dist(pA, pB, F, finT if fin else 7, fm)
        return cache[key]
    cur = {(0, 0, 0, 0, 0): .5, (0, 0, 1, 0, 0): .5}
    res = {"win": 0.0, "sets": {}, "diff": {}, "tot": {}}
    while cur:
        nx = {}
        for (sa, sb, F, ga, gb), pr in cur.items():
            fin = sa == W - 1 and sb == W - 1
            for a, b, q in sd(F, fin):
                p2 = pr * q
                na, nb = sa + (a > b), sb + (b > a)
                g1, g2 = (0, 0) if win_only else (ga + a, gb + b)
                nF = F if (a + b) % 2 == 0 else 1 - F
                if na == W or nb == W:
                    if na == W:
                        res["win"] += p2
                    if not win_only:
                        k = f"{na}-{nb}"
                        res["sets"][k] = res["sets"].get(k, 0) + p2
                        res["diff"][g1 - g2] = res["diff"].get(g1 - g2, 0) + p2
                        res["tot"][g1 + g2] = res["tot"].get(g1 + g2, 0) + p2
                else:
                    key = (na, nb, nF, g1, g2)
                    nx[key] = nx.get(key, 0) + p2
        cur = nx
    return res


# Variación del "día" de cada jugador: en cada partido uno rinde algo por encima y el otro por debajo de su nivel.
# Sin ella el modelo da demasiados partidos a 3 sets (50% en partidos igualados frente al ~39% real) y ~2 juegos de más.
# Calibrado con los partidos de 2026: sigma = 0,045 (puntos de probabilidad de ganar el punto al saque).
SIGMA_DIA = 0.045
_GH_X = (-3.7504397177, -2.3667594107, -1.1544053947, 0.0, 1.1544053947, 2.3667594107, 3.7504397177)
_GH_W = (0.0005482689, 0.030757124, 0.2401231786, 0.4571428571, 0.2401231786, 0.030757124, 0.0005482689)


def match_mix(pA, pB, bo5, finT, win_only=False, fm=STD, sigma=None):
    """Igual que match(), pero promediando sobre la forma del día (mezcla gaussiana)."""
    sg = SIGMA_DIA if sigma is None else sigma
    if sg <= 0:
        return match(pA, pB, bo5, finT, win_only, fm)
    res = {"win": 0.0, "sets": {}, "diff": {}, "tot": {}}
    for x, w in zip(_GH_X, _GH_W):
        r = match(_cl(pA + sg * x), _cl(pB - sg * x), bo5, finT, win_only, fm)
        res["win"] += w * r["win"]
        for k in ("sets", "diff", "tot"):
            for kk, v in r[k].items():
                res[k][kk] = res[k].get(kk, 0) + w * v
    return res


def _extra(m):
    """+3 puntos de valor exigido si el Elo viene de Challenger Analytics (datos desfasados)."""
    return 0.03 if str(m.get("fuente_elo", "TA")).upper().startswith("CA") else 0.0


def _cl(x):
    return min(.97, max(.25, x))


def modelo(m):
    tour = m.get("circuito", "ATP").upper()
    tour = "CH" if tour.startswith("CH") else tour
    surf = SURF[m.get("superficie", "dura").lower()]
    A, B = m["A"], m["B"]
    avg = AVG[tour][surf]
    nivel_mixto = False
    stats_ok = all(_ok(x) for x in (A.get("spw"), A.get("rpw"), B.get("spw"), B.get("rpw")))

    def _lv(p):
        """Ajuste por nivel de rivales (puntos de %): -3 si toda la muestra es ITF, +2 si toda es ATP/WTA."""
        n = str(p.get("nivel") or "").upper()
        itf = p.get("itf", 100 if n == "ITF" else 0) or 0
        atp = p.get("atp", 100 if n in ("ATP", "WTA") else 0) or 0
        itf, atp = min(100, max(0, itf)), min(100, max(0, atp))
        return (-3 * itf + 2 * atp) / 100 / 100
    lA, lB = _lv(A), _lv(B)
    csi = m.get("indice_velocidad")
    vt = m.get("velocidad_torneo")
    if vt is not None:
        adj = max(-6, min(6, vt)) / 100
    elif _ok(csi):
        adj = max(-4.5, min(4.5, (6 if tour == "WTA" else 9) * math.log(csi / NORM[surf]))) / 100
    else:
        spd = m.get("velocidad") or 0
        alt = m.get("altura") or 0
        adj = (spd + alt) / 100
    pA0 = ((A["spw"] / 100 + lA) - (B["rpw"] / 100 + lB) + (1 - avg) if stats_ok else avg) + adj
    pB0 = ((B["spw"] / 100 + lB) - (A["rpw"] / 100 + lA) + (1 - avg) if stats_ok else avg) + adj
    ws = m.get("peso_elo_sup", 100) / 100

    def elo(g, f):
        if _ok(g) and _ok(f):
            return ws * f + (1 - ws) * g
        if _ok(g):
            return g
        if _ok(f):
            return f
        return None
    eA, eB = elo(A.get("elo"), A.get("elo_sup")), elo(B.get("elo"), B.get("elo_sup"))
    elo_ok = eA is not None and eB is not None
    p_elo = 1 / (1 + 10 ** ((eB - eA) / 400)) if elo_ok else None
    p_stats = match(_cl(pA0), _cl(pB0), False, 7, True)["win"] if stats_ok else None
    w = m.get("peso_elo", 50) / 100
    if not elo_ok:
        w = 0
    elif not stats_ok:
        w = 1
    discrep = elo_ok and stats_ok and abs(p_elo - p_stats) > .15
    if discrep:
        w = max(w, .8)
    target = w * (p_elo or 0) + (1 - w) * (p_stats if p_stats is not None else .5)
    if m.get("prob_objetivo") is not None:  # probabilidad final fijada desde fuera (análisis de la chuleta)
        target = min(.97, max(.03, m["prob_objetivo"]))
    ng = bool(m.get("next_gen")) and tour == "ATP"
    slam = bool(m.get("grand_slam")) and tour != "CH" and not ng
    bo5 = ng or (slam and tour == "ATP")
    finT = 10 if (slam and not ng) else 7
    fm = NG if ng else STD
    sg = m.get("sigma_dia")
    lo, hi = -.3, .3
    for _ in range(26):
        mid = (lo + hi) / 2
        if match_mix(_cl(pA0 + mid), _cl(pB0 - mid), bo5, finT, True, fm, sg)["win"] < target:
            lo = mid
        else:
            hi = mid
    d = (lo + hi) / 2
    pA, pB = _cl(pA0 + d), _cl(pB0 - d)
    r = match_mix(pA, pB, bo5, finT, False, fm, sg)
    r.update(pA=pA, pB=pB, p_elo=p_elo, p_stats=p_stats, elo_ok=elo_ok, stats_ok=stats_ok,
             bo5=bo5, ng=ng, adj=adj, tour=tour, nivel_mixto=nivel_mixto, discrep=discrep, lA=lA, lB=lB)
    return r


def _sum(dist, fn):
    w = p = l = 0.0
    for k, v in dist.items():
        x = fn(k)
        if x > 0:
            w += v
        elif x == 0:
            p += v
        else:
            l += v
    return w, p, l


def _side(pw, pp, pl, o, o2, s):
    fair = (pw + pl) / pw if pw > 0 else float("inf")
    mk = (1 / o) / (1 / o + 1 / o2) if (o and o2 and o > 1 and o2 > 1) else None
    e = s["valor_min"] / 100
    min_o = 1 + (e + pl) / pw if pw > 0 else float("inf")
    ev, stake, yes = None, 0.0, False
    if o and o > 1:
        ev = pw * (o - 1) - pl
        b = o - 1
        f = (b * pw - pl) / (b * (pw + pl))
        yes = ev >= e and f > 0
        if yes:
            stake = min(s["banca"] * s["kelly"] / 100 * f, s["banca"] * s["tope"] / 100)
            stake = math.floor(stake * 2) / 2
    return {"prob": pw, "nulo": pp, "cuota_justa": fair, "prob_mercado": mk, "cuota_minima": min_o,
            "valor": ev, "valor_ok": yes, "apuesta": stake, "cuota_casa": o}


def analizar(m, banca=1000, kelly=25, tope=3, valor_min=None):
    r = modelo(m)
    s = {"banca": banca, "kelly": kelly, "tope": tope,
         "valor_min": (MINEDGE[r["tour"]] if valor_min is None else valor_min) + _extra(m) * 100}
    A, B = m["A"].get("nombre", "Jugador A"), m["B"].get("nombre", "Jugador B")
    setd = {}
    for k, v in r["sets"].items():
        a, b = map(int, k.split("-"))
        setd[a - b] = setd.get(a - b, 0) + v
    c = m.get("cuotas", {}) or {}
    mk = []

    def add(nombre, la, lb, da, db, odds):
        o = list(odds) if odds else [None, None]
        mk.append((nombre, la, _side(*da, o[0], o[1], s)))
        mk.append((nombre, lb, _side(*db, o[1], o[0], s)))
    add("Ganador", A, B, _sum(setd, lambda d: d), _sum(setd, lambda d: -d), c.get("ganador"))
    hs = (c.get("handicap_sets") or {}).get("linea", -1.5)
    add("Hándicap sets", f"{A} {hs:+g}", f"{B} {-hs:+g}", _sum(setd, lambda d: d + hs),
        _sum(setd, lambda d: -(d + hs)), (c.get("handicap_sets") or {}).get("cuotas"))
    hg = (c.get("handicap_juegos") or {}).get("linea", -2.5)
    add("Hándicap juegos", f"{A} {hg:+g}", f"{B} {-hg:+g}", _sum(r["diff"], lambda d: d + hg),
        _sum(r["diff"], lambda d: -(d + hg)), (c.get("handicap_juegos") or {}).get("cuotas"))
    tl = (c.get("total_juegos") or {}).get("linea", 22.5)
    add("Total juegos", f"Más de {tl:g}", f"Menos de {tl:g}", _sum(r["tot"], lambda t: t - tl),
        _sum(r["tot"], lambda t: tl - t), (c.get("total_juegos") or {}).get("cuotas"))
    media = sum(k * v for k, v in r["tot"].items())
    avisos = []
    if r["elo_ok"] and not r["stats_ok"]:
        avisos.append("Sin saque/resto de los dos: fíate solo del ganador.")
    if not r["elo_ok"] and not r["stats_ok"]:
        avisos.append("Faltan datos: el modelo da 50%. NO APOSTAR.")
    g = mk[0][2]
    if g["prob_mercado"] is not None and abs(g["prob"] - g["prob_mercado"]) > .15:
        avisos.append("El modelo se separa más de 15 puntos del mercado en el ganador: revisa lesiones o datos.")
    return {"partido": f"{A} vs {B}", "prob_A": r["win"], "prob_elo": r["p_elo"], "prob_saque": r["p_stats"],
            "media_juegos": media, "sets": r["sets"], "mercados": mk, "avisos": avisos,
            "saque_ajustado": (r["pA"], r["pB"])}


def chuleta(m, valor_min=None):
    """Cuotas mínimas a las que apostar, sin cuotas de la casa.
    Para hándicap de juegos y total da varias líneas alrededor de la línea justa."""
    r = modelo(m)
    e = (MINEDGE[r["tour"]] if valor_min is None else valor_min) / 100 + _extra(m)
    A, B = m["A"].get("nombre", "Jugador A"), m["B"].get("nombre", "Jugador B")
    filas = []

    def fila(merc, lado, w, p, l):
        if w <= 0:
            return
        filas.append({"mercado": merc, "lado": lado, "prob": w / (w + l) if (w + l) else 0,
                      "cuota_justa": (w + l) / w, "cuota_minima": 1 + (e + l) / w})
    setd = {}
    for k, v in r["sets"].items():
        a, b = map(int, k.split("-"))
        setd[a - b] = setd.get(a - b, 0) + v
    solo_elo = r["elo_ok"] and not r["stats_ok"]
    sin_datos = not r["elo_ok"] and not r["stats_ok"]
    if not sin_datos:
        fila("Ganador", A, *_sum(setd, lambda d: d))
        fila("Ganador", B, *_sum(setd, lambda d: -d))
    if solo_elo or sin_datos:
        return {"partido": f"{A} vs {B}", "prob_A": r["win"], "linea_justa_handicap": None,
                "linea_justa_total": None, "valor_min": e, "filas": filas,
                "avisos": (["Saque/resto de niveles distintos (ITF frente a Challenger/ATP): no se usan."] if r["nivel_mixto"] else [])
                + ["Sin saque/resto de los dos: solo mercado de ganador." if solo_elo
                   else "Faltan datos: NO APOSTAR este partido."]}
    for hs in ((-1.5,) if not r["bo5"] else (-1.5, -2.5)):
        fila("Hándicap sets", f"{A} {hs:+g}", *_sum(setd, lambda d: d + hs))
        fila("Hándicap sets", f"{B} {-hs:+g}", *_sum(setd, lambda d: -(d + hs)))
        fila("Hándicap sets", f"{A} {-hs:+g}", *_sum(setd, lambda d: d - hs))
        fila("Hándicap sets", f"{B} {hs:+g}", *_sum(setd, lambda d: -(d - hs)))

    def justa(dist, fn):
        best = None
        for i in range(-81, 122, 2):
            L = i / 2
            w, _, l = _sum(dist, lambda x: fn(x, L))
            g = abs(w - l)
            if best is None or g < best[0]:
                best = (g, L)
        return best[1]
    hj = justa(r["diff"], lambda d, L: d + L)
    for L in (hj - 2, hj - 1, hj, hj + 1, hj + 2):
        fila("Hándicap juegos", f"{A} {L:+g}", *_sum(r["diff"], lambda d: d + L))
        fila("Hándicap juegos", f"{B} {-L:+g}", *_sum(r["diff"], lambda d: -(d + L)))
    tj = justa(r["tot"], lambda t, L: t - L)
    for L in (tj - 2, tj - 1, tj, tj + 1, tj + 2):
        fila("Total juegos", f"Más de {L:g}", *_sum(r["tot"], lambda t: t - L))
        fila("Total juegos", f"Menos de {L:g}", *_sum(r["tot"], lambda t: L - t))
    avisos = []
    if r["discrep"]:
        avisos.append("Elo y saque/resto se separan más de 15 puntos: el Elo pesa el 80%.")
    if r["lA"] or r["lB"]:
        avisos.append(f"Ajuste por nivel de rivales: A {r['lA'] * 100:+.1f}, B {r['lB'] * 100:+.1f} puntos.")
    if r["elo_ok"] and not r["stats_ok"]:
        avisos.append("Sin saque/resto de los dos: usa SOLO el mercado de ganador.")
    if not r["elo_ok"] and not r["stats_ok"]:
        avisos.append("Faltan datos: NO APOSTAR este partido.")
    return {"partido": f"{A} vs {B}", "prob_A": r["win"], "linea_justa_handicap": hj,
            "linea_justa_total": tj, "valor_min": e, "filas": filas, "avisos": avisos}


def imprimir_chuleta(c):
    print(f"\n=== {c['partido']} ===")
    if c["linea_justa_handicap"] is not None:
        print(f"Línea justa hándicap juegos (A): {c['linea_justa_handicap']:+g} · línea justa total: {c['linea_justa_total']:g}")
    print(f"Valor mínimo exigido: {c['valor_min'] * 100:.0f}%")
    print(f"{'Mercado':<16} {'Lado':<30} {'Prob':>6} {'Justa':>6} {'APOSTAR SI CUOTA >=':>20}")
    for f in c["filas"]:
        print(f"{f['mercado']:<16} {f['lado'][:30]:<30} {_pct(f['prob']):>6} {_odd(f['cuota_justa']):>6} "
              f"{_odd(f['cuota_minima']):>20}")
    for a in c["avisos"]:
        print("AVISO:", a)


def _pct(x):
    return "–" if x is None else f"{x * 100:.1f}%"


def _odd(x):
    return "–" if x is None or not math.isfinite(x) or x > 999 else f"{x:.2f}"


def imprimir(res):
    print(f"\n=== {res['partido']} ===")
    print(f"Prob. A: {_pct(res['prob_A'])} (solo Elo {_pct(res['prob_elo'])}, solo saque {_pct(res['prob_saque'])})"
          f" · media de juegos {res['media_juegos']:.1f}")
    print(f"{'Mercado':<16} {'Lado':<28} {'Prob':>6} {'Justa':>6} {'Casa':>6} {'Mín.':>6} {'Valor':>7} {'Apuesta':>8}")
    for nombre, lado, x in res["mercados"]:
        flag = "  <-- VALOR" if x["valor_ok"] else ""
        print(f"{nombre:<16} {lado[:28]:<28} {_pct(x['prob']):>6} {_odd(x['cuota_justa']):>6} "
              f"{_odd(x['cuota_casa']):>6} {_odd(x['cuota_minima']):>6} {_pct(x['valor']):>7} "
              f"{x['apuesta']:>7.2f}€{flag}")
    for a in res["avisos"]:
        print("AVISO:", a)


if __name__ == "__main__":
    ejemplo = {
        "circuito": "CH", "superficie": "dura",
        "A": {"nombre": "Hiroki Moriya", "elo": 1339.0, "elo_sup": 1309.4, "spw": 60.5, "rpw": 39.7},
        "B": {"nombre": "Florent Bax", "elo": 1347.4, "elo_sup": 1319.9, "spw": 66.0, "rpw": 37.6},
        "indice_velocidad": 160,
    }
    imprimir_chuleta(chuleta(ejemplo))
