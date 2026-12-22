"""Cómo juega cada jugador: 20 rasgos sacados de sus partidos del último año, corregidos por el rival que tenía enfrente."""
import csv
import glob
import re
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# clave: (nombre, grupo, más es mejor, qué significa)
RASGOS = {
    "ace": ("Aces", "saque", True, "Saques directos por cada 100 puntos de saque"),
    "p1": ("Gana con el primero", "saque", True, "Puntos que gana cuando entra su primer saque"),
    "in1": ("Primeros dentro", "saque", True, "Primeros saques que entran"),
    "p2": ("Gana con el segundo", "saque", True, "Puntos que gana cuando tiene que usar el segundo saque"),
    "df": ("Evita dobles faltas", "saque", False, "Dobles faltas por cada 100 puntos de saque"),
    "hold": ("Mantiene el saque", "saque", True, "Juegos de saque que gana"),
    "r1": ("Resta el primero", "resto", True, "Puntos que gana contra el primer saque del rival"),
    "r2": ("Ataca el segundo", "resto", True, "Puntos que gana contra el segundo saque del rival"),
    "brk": ("Rompe el saque", "resto", True, "Juegos al resto que gana"),
    "opb": ("Crea ocasiones", "resto", True, "Bolas de rotura que tiene por cada juego al resto"),
    "bps": ("Salva roturas", "cabeza", True, "Bolas de rotura en contra que salva"),
    "bpc": ("Aprovecha roturas", "cabeza", True, "Bolas de rotura a favor que gana"),
    "tb": ("Tie-breaks", "cabeza", True, "Tie-breaks que gana"),
    "s1": ("Arranque", "ritmo", True, "Juegos que gana en el primer set"),
    "s2": ("Después del primero", "ritmo", True, "Juegos que gana a partir del segundo set"),
    "dec": ("Set decisivo", "cabeza", True, "Sets decisivos que gana"),
    "rem": ("Remonta", "cabeza", True, "Partidos que gana tras perder el primer set"),
    "ppj": ("Juegos largos", "ritmo", True, "Puntos por juego"),
    "ppm": ("Juega deprisa", "ritmo", True, "Puntos por minuto"),
    "reg": ("Regularidad", "ritmo", False, "Cuánto cambia su nivel de un partido a otro"),
}
HOMBRE = ("atp", "challenger-men")


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@lru_cache(1)
def partidos():
    """[(fecha, sexo, sup, indoor, cub, [lado ganador, lado perdedor])]; cada lado es (id, cuentas) con lo suyo y lo que le hizo al rival."""
    out = []
    for r in sorted(glob.glob(str(RAIZ / "datos" / "partidos" / "*.csv"))):
        for x in csv.DictReader(open(r, encoding="utf-8")):
            if x["tour"].startswith("itf") or x["estado"] == "walkover":
                continue
            sets = [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)", x["resultado"] or "")]
            comp = x["estado"] == "completo"
            C = {}
            for s in "wl":
                C[s] = {k: _num(x[f"{s}_{k}"]) for k in ("ace", "df", "svpt", "1stIn", "1stWon", "2ndWon", "SvGms", "bpSaved", "bpFaced")}
            hay = all(C[s][k] is not None for s in "wl" for k in C[s]) and C["w"]["svpt"] >= 20 and C["l"]["svpt"] >= 20
            if hay:  # la fuente trae algún partido con los saques mal apuntados
                hay = all(.3 <= c["1stIn"] / c["svpt"] <= .9 and c["1stWon"] <= c["1stIn"] and c["2ndWon"] <= c["svpt"] - c["1stIn"] for c in C.values())
            m = _num(x["minutos"])
            lados = []
            for s, o in (("w", "l"), ("l", "w")):
                g = s == "w"
                ss = sets if g else [(b, a) for a, b in sets]
                d = {}
                if hay:
                    a, b = C[s], C[o]
                    pt = a["svpt"] + b["svpt"]
                    d = {"ace": (a["ace"], a["svpt"]), "p1": (a["1stWon"], a["1stIn"]), "in1": (a["1stIn"], a["svpt"]), "p2": (a["2ndWon"], a["svpt"] - a["1stIn"]),
                         "df": (a["df"], a["svpt"]), "hold": (a["SvGms"] - a["bpFaced"] + a["bpSaved"], a["SvGms"]),
                         "r1": (b["1stIn"] - b["1stWon"], b["1stIn"]), "r2": (b["svpt"] - b["1stIn"] - b["2ndWon"], b["svpt"] - b["1stIn"]),
                         "brk": (b["bpFaced"] - b["bpSaved"], b["SvGms"]), "opb": (b["bpFaced"], b["SvGms"]), "bps": (a["bpSaved"], a["bpFaced"]),
                         "bpc": (b["bpFaced"] - b["bpSaved"], b["bpFaced"]), "ppj": (pt, a["SvGms"] + b["SvGms"])}
                    if m and m > 30 and .8 < pt / m < 2.6:
                        d["ppm"] = (pt, m)
                    d["_sr"] = ((a["1stWon"] + a["2ndWon"]) / a["svpt"], 1 - (b["1stWon"] + b["2ndWon"]) / b["svpt"])
                if comp and ss:
                    tb = [p > q for p, q in ss if p + q == 13]
                    if tb:
                        d["tb"] = (sum(tb), len(tb))
                    d["s1"] = (ss[0][0], sum(ss[0]))
                    if len(ss) > 1:
                        d["s2"] = (sum(p for p, _ in ss[1:]), sum(p + q for p, q in ss[1:]))
                    if len(ss) in (3, 5) and sum(p > q for p, q in ss[:-1]) * 2 == len(ss) - 1:
                        d["dec"] = (int(g), 1)
                    if ss[0][0] < ss[0][1]:
                        d["rem"] = (int(g), 1)
                pre = "ganador" if g else "perdedor"
                lados.append((x[pre + "_id"], d, g, _num(x[f"cuota_cierre_{pre}"])))
            out.append((x["fecha"], "hombres" if x["tour"] in HOMBRE else "mujeres", x["superficie"], x["indoor"] == "True", x["match_id"], lados))
    return out


NO_AJUSTA = {"reg", "tb", "dec", "rem", "ppj", "ppm"}
PESO = {"ace": 400, "p1": 250, "in1": 250, "p2": 250, "df": 400, "hold": 60, "r1": 250, "r2": 250, "brk": 60, "opb": 60, "bps": 60, "bpc": 60,
        "tb": 12, "s1": 80, "s2": 100, "dec": 10, "rem": 10, "ppj": 60, "ppm": 400}


def calcula(desde, hasta, sexo, minimo=10, sup=None, ref=None):
    """{id: {'n':.., rasgo: valor corregido}}: media del jugador, quitando lo que suelen dejar hacer sus rivales y encogida hacia la media si hay pocos datos.
    También se descuenta la pista (superficie y si es cubierta). Con ref=(E, X) usa los ajustes de otro periodo más largo."""
    P = [p for p in partidos() if desde <= p[0] < hasta and p[1] == sexo and (sup is None or p[2] == sup)]
    if ref:
        X = ref[1]
    else:
        Q, U = defaultdict(lambda: [0., 0.]), defaultdict(lambda: [0., 0.])
        for _, _, s, ind, _, L in P:
            for _, d, _, _ in L:
                for k, v in d.items():
                    if k not in ("_sr", "tb", "dec", "rem", "s1", "s2") and v[1]:
                        for z in (Q[(s, ind, k)], U[k]):
                            z[0] += v[0]; z[1] += v[1]
        X = {q: a / b - U[q[2]][0] / U[q[2]][1] for q, (a, b) in Q.items() if b > 3000 or (b > 300 and q[2] in ("hold", "brk", "opb", "bps", "bpc"))}
    P = [(f, x, s, i, m, [(j, {k: (v if k == "_sr" else (v[0] - X.get((s, i, k), 0) * v[1], v[1])) for k, v in d.items()}, g, c) for j, d, g, c in L]) for f, x, s, i, m, L in P]
    S, T = defaultdict(lambda: defaultdict(lambda: [0., 0.])), defaultdict(lambda: [0., 0.])
    N, dr = defaultdict(int), defaultdict(list)
    for _, _, _, _, _, L in P:
        for j, d, _, _ in L:
            N[j] += 1
            for k, v in d.items():
                if k != "_sr" and v[1]:
                    S[j][k][0] += v[0]; S[j][k][1] += v[1]; T[k][0] += v[0]; T[k][1] += v[1]
    M = {k: a / b for k, (a, b) in T.items() if b}
    # lo que cada jugador deja hacer a sus rivales, dos vueltas para que el nivel de unos y otros se vaya ajustando
    V = {j: {k: (a + M[k] * PESO[k]) / (b + PESO[k]) for k, (a, b) in s.items()} for j, s in S.items()}
    for _ in range(1 if ref else 3):
        D = defaultdict(lambda: defaultdict(lambda: [0., 0.]))
        for *_, L in P:
            for (j, d, _, _), (o, _, _, _) in ((L[0], L[1]), (L[1], L[0])):
                for k, v in d.items():
                    if k not in NO_AJUSTA and k != "_sr" and v[1]:
                        D[o][k][0] += v[0] - V[j].get(k, M[k]) * v[1]; D[o][k][1] += v[1]
        E = ref[0] if ref else {o: {k: a / (b + PESO[k]) for k, (a, b) in s.items()} for o, s in D.items()}
        A = defaultdict(lambda: defaultdict(lambda: [0., 0.]))
        for *_, L in P:
            for (j, d, _, _), (o, _, _, _) in ((L[0], L[1]), (L[1], L[0])):
                for k, v in d.items():
                    if k != "_sr" and v[1]:
                        A[j][k][0] += v[0] - (0 if k in NO_AJUSTA else E.get(o, {}).get(k, 0) * v[1]); A[j][k][1] += v[1]
        V = {j: {k: (a + M[k] * PESO[k]) / (b + PESO[k]) for k, (a, b) in s.items()} for j, s in A.items()}
    for *_, L in P:
        for j, d, _, _ in L:
            if "_sr" in d:
                dr[j].append(d["_sr"][0] + d["_sr"][1])
    out = {}
    for j, v in V.items():
        if N[j] < minimo or "p1" not in v:
            continue
        w = dict(v, n=N[j], aj={k: a / b for k, (a, b) in A[j].items() if b}, cr={k: S[j][k][0] / S[j][k][1] for k in S[j] if S[j][k][1]}, nn={k: S[j][k][1] for k in S[j]})
        x = dr[j]
        if len(x) >= 10:
            mu = sum(x) / len(x); w["reg"] = (sum((y - mu) ** 2 for y in x) / (len(x) - 1)) ** .5
        out[j] = w
    out["_ref"] = (E, X)
    return out


# ---------- perfil listo para enseñar ----------
CLAVES = list(RASGOS)
ESTABLES = ["ace", "p1", "in1", "p2", "df", "r1", "r2", "ppm", "ppj"]   # se repiten de un año a otro (0,5-0,9): definen el estilo
PARECIDO = ["ace", "p1", "in1", "p2", "df", "hold", "r1", "r2", "brk", "ppm"]
SUPS = ("hard", "clay", "grass")


def _pct(v, l, alto):
    import bisect
    p = 100 * bisect.bisect_left(l, v) / max(1, len(l) - 1)
    return max(1, min(99, round(p if alto else 100 - p)))


def tipo(p, z):
    """Nombre corto del estilo: cuánto más saca que resta (o al revés) y su nivel en las dos cosas."""
    s, r = z["hold"], z["brk"]
    if s - r >= .6:
        return "Completo, mejor al saque" if r >= .7 else "Gran sacador" if p["ace"] >= 80 and s >= .5 else "Sacador"
    if r - s >= .6:
        return "Completo, mejor al resto" if s >= .7 else "Gran restador" if r >= 1 else "Restador"
    m = (s + r) / 2
    return "Completo" if m >= .6 else "Equilibrado" if m >= -.6 else "Por debajo de la media"


def genero(t, sexo):
    if sexo != "mujeres":
        return t
    for a, b in (("Completo", "Completa"), ("Equilibrado", "Equilibrada"), ("acador", "acadora"), ("estador", "estadora")):
        t = t.replace(a, b)
    return t


FRASES = {  # rasgo: (si es lo suyo, si es su punto flojo, lo neutro)
    "ace": ("Hace daño con el saque: {n} aces por cada 100 puntos", "Hace pocos aces ({n} por cada 100 puntos), así que tiene que ganarse el punto jugando", "los aces ({n} por cada 100 puntos)"),
    "p1": ("Cuando entra su primer saque es muy difícil de parar: gana el {n}%", "Su primer saque no hace daño: gana solo el {n}% de esos puntos", "los puntos con su primer saque (gana el {n}%)"),
    "in1": ("Mete muchos primeros saques: el {n}%", "Falla muchos primeros saques: solo entra el {n}%", "los primeros saques que mete ({n}%)"),
    "p2": ("Aguanta bien cuando saca segundo: gana el {n}%", "Su segundo saque es atacable: gana solo el {n}% de esos puntos", "su segundo saque (gana el {n}%)"),
    "df": ("Casi no regala dobles faltas: {n} por cada 100 puntos", "Regala dobles faltas: {n} por cada 100 puntos", "las dobles faltas ({n} por cada 100 puntos)"),
    "r1": ("Devuelve muy bien los primeros saques: gana el {n}%", "Sufre contra los primeros saques: gana solo el {n}%", "el resto del primer saque (gana el {n}%)"),
    "r2": ("Castiga los segundos saques: gana el {n}%", "No aprovecha los segundos saques: gana solo el {n}%", "el resto del segundo saque (gana el {n}%)"),
}


def retrato(p, v, z, sexo):
    """Lo que más le define, comparado consigo mismo: sus dos armas y su punto flojo, con números."""
    n = lambda k: (f"{v[k] * 100:.1f}" if k == "df" else f"{v[k] * 100:.0f}").replace(".", ",")
    zz = {k: z[k] * (1 if RASGOS[k][2] else -1) for k in FRASES}
    o = sorted(zz, key=zz.get, reverse=True)
    f = []
    for i, k in enumerate(o[:2]):
        if p[k] >= 60:
            f.append(FRASES[k][0].format(n=n(k)))
        elif i == 0:
            f.append("Lo mejor que tiene: " + FRASES[k][2].format(n=n(k)))
    k = o[-1]
    f.append(FRASES[k][1].format(n=n(k)) if p[k] <= 40 else "Lo menos fuerte: " + FRASES[k][2].format(n=n(k)) + (", y aun así está por encima de la media" if p[k] >= 60 else ""))
    if p["ppm"] >= 85:
        f.append("Juega muy deprisa")
    elif p["ppm"] <= 15:
        f.append("Juega despacio, con puntos o pausas largas")
    return ". ".join(f) + "."


@lru_cache(4)
def perfiles(hoy_iso):
    """{id: perfil} de quien tiene 10 partidos o más en el último año, y las medias de cada circuito."""
    hoy = date.fromisoformat(hoy_iso)
    d1, d3, m = (hoy - timedelta(365)).isoformat(), (hoy - timedelta(100)).isoformat(), (hoy + timedelta(1)).isoformat()
    J, G = {}, {}
    for sx in ("hombres", "mujeres"):
        V = calcula(d1, m, sx, 10)
        ref = V.pop("_ref")
        L = {k: sorted(v[k] for v in V.values() if k in v) for k in CLAVES}
        med = {k: l[len(l) // 2] for k, l in L.items() if l}
        sd = {k: (sum((x - sum(l) / len(l)) ** 2 for x in l) / len(l)) ** .5 or 1 for k, l in L.items() if l}
        G[sx] = {"med": med, "sd": sd, "n": len(V)}
        S = {s: calcula(d1, m, sx, 5, s) for s in SUPS}
        for x in S.values():
            x.pop("_ref", None)
        LS = {s: {k: sorted(v[k] for v in x.values() if k in v) for k in ("hold", "brk")} for s, x in S.items()}
        R = calcula(d3, m, sx, 8, None, ref)
        R.pop("_ref", None)
        dif = lambda j, k: (lambda r, v: r["aj"][k] - (v["aj"][k] * v["nn"][k] - r["aj"][k] * r["nn"][k]) / (v["nn"][k] - r["nn"][k]))(R[j], V[j])
        vale = lambda j, k: j in R and j in V and k in R[j]["aj"] and R[j]["nn"][k] >= 60 and V[j]["nn"][k] > R[j]["nn"][k] * 1.5
        dm = {}
        for k in ("ace", "p1", "in1", "p2", "df", "r1", "r2"):
            l = sorted(dif(j, k) for j in V if vale(j, k))
            dm[k] = l[len(l) // 2] if len(l) >= 30 else 0
        for j, v in V.items():
            p = {k: _pct(v[k], L[k], RASGOS[k][2]) for k in CLAVES if k in v}
            if not all(k in p for k in PARECIDO):
                continue
            z = {k: (v[k] - med[k]) / sd[k] for k in p}
            cam = []
            for k in ("ace", "p1", "in1", "p2", "df", "r1", "r2"):  # últimos 100 días frente a su año, solo si se sale de lo normal
                if vale(j, k):
                    d, a, b = dif(j, k) - dm[k], R[j]["nn"][k], v["nn"][k] - R[j]["nn"][k]
                    q = min(.95, max(.02, v["aj"][k]))
                    if abs(d) > 2.3 * (q * (1 - q) * (1 / a + 1 / b)) ** .5:
                        cam.append((k, round(d, 4)))
            J[j] = {"sx": sx, "n": v["n"], "p": p, "v": {k: v[k] for k in CLAVES if k in v}, "tipo": genero(tipo(p, z), sx), "txt": retrato(p, v, z, sx), "cam": cam, "nn": v["nn"],
                    "sup": {s: [_pct(x[j]["hold"], LS[s]["hold"], True), _pct(x[j]["brk"], LS[s]["brk"], True), x[j]["n"]] for s, x in S.items() if j in x and "hold" in x[j] and "brk" in x[j]},
                    "z": [(v[k] - med[k]) / sd[k] for k in PARECIDO]}
    for j, x in J.items():
        x["par"] = cercanos(j, J, 3)
    return J, G


def cercanos(j, J, n):
    z, sx = J[j]["z"], J[j]["sx"]
    return [o for _, o in sorted((sum((a - b) ** 2 for a, b in zip(z, x["z"])), o) for o, x in J.items() if o != j and x["sx"] == sx)[:n]]


def contra_parecidos(ficha, rival, hoy):
    """Cómo le ha ido en 2 años contra los 40 jugadores que más se parecen al rival de hoy."""
    J, _ = perfiles(hoy.isoformat())
    if rival not in J or not ficha:
        return None
    C = {o: i for i, o in enumerate(cercanos(rival, J, 40))}
    ps = [p for p in ficha.get("partidos", []) if p[6] in C and p[12] != "walkover" and 0 < (hoy - date.fromisoformat(p[0])).days <= 730]
    if not ps:
        return None
    q = [p for p in ps if p[14] is not None]
    return {"n": len(ps), "g": sum(1 for p in ps if p[10]), "esp": sum(p[14] for p in q) / 100 if len(q) == len(ps) else None, "ps": sorted(ps, key=lambda p: p[0], reverse=True)[:6]}


def escribir(hoy, iso={}):
    """docs/datos/perfiles.json, para las fichas y los partidos."""
    import json
    J, G = perfiles(hoy.isoformat())
    out = {"v": 2, "hoy": hoy.isoformat(), "k": CLAVES, "r": {k: list(v) for k, v in RASGOS.items()},
           "m": {s: {k: round(x, 4) for k, x in g["med"].items()} for s, g in G.items()},
           "sd": {s: {k: round(x, 4) for k, x in g["sd"].items()} for s, g in G.items()}, "j": {}}
    for j, x in J.items():
        try:
            f = json.loads((RAIZ / "docs" / "jugadores" / f"{j}.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        out["j"][j] = {"s": x["sx"][0], "n": x["n"], "a": f.get("nombre"), "c": iso.get(f.get("pais"), "").lower(), "rk": int(f["ranking"]) if str(f.get("ranking") or "").isdigit() else None,
                       "p": [x["p"].get(k) for k in CLAVES], "v": [round(x["v"][k], 3) if k in x["v"] else None for k in CLAVES],
                       "t": x["tipo"], "x": x["txt"], "u": x["sup"], "q": x["par"], "d": x["cam"], "o": [round(x["nn"].get(k, 0)) for k in ("tb", "dec", "rem")]}
    (RAIZ / "docs" / "datos" / "perfiles.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(out["j"])
