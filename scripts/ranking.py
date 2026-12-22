"""Puntos de ranking con las normas de 2026-27: qué cuenta para cada jugador, cuándo le caduca y cuánto pierde DE VERDAD.

Hombres (reglamento ATP 2026, cap. 9): Grand Slams + 8 Masters obligatorios + los 6 mejores del resto (18 en total), más las ATP Finals.
  Por cada Grand Slam o Masters que no jugó, cuenta uno más del resto. Hasta 3 Masters malos se pueden tapar con un ATP 500/250 mejor jugado después.
Mujeres (WTA): Grand Slams + 6 WTA 1000 mixtos + 1 WTA 1000 solo femenino + los 7 mejores del resto (18), más las WTA Finals.
Los puntos se suman el lunes siguiente al torneo (los ITF, un lunes después) y caducan a las 52 semanas.
Lo que aquí se calcula sale de los resultados; no incluye sanciones con cero puntos ni las normas de compromiso de los de arriba."""
import csv
import glob
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RONDAS = ["1/64-finals", "1/32-finals", "1/16-finals", "1/8-finals", "Quarter-finals", "Semi-finals", "Final"]
# puntos de quien pierde en cada ronda, de la final hacia atrás; W = campeón. Q: (se clasifica, pierde en la última previa, pierde antes)
H = {"GS": (2000, 1300, 800, 400, 200, 100, 50, 10), "1000g": (1000, 650, 400, 200, 100, 50, 30, 10), "1000": (1000, 650, 400, 200, 100, 50, 10),
     "500g": (500, 330, 200, 100, 50, 25, 0), "500": (500, 330, 200, 100, 50, 0), "250g": (250, 165, 100, 50, 25, 13, 0), "250": (250, 165, 100, 50, 25, 0),
     "CH-175": (175, 90, 50, 25, 13, 0), "CH-125": (125, 64, 35, 16, 8, 0), "CH-100": (100, 50, 25, 14, 7, 0), "CH-75": (75, 44, 22, 12, 6, 0), "CH-50": (50, 25, 14, 8, 4, 0),
     "M25": (25, 16, 8, 3, 1, 0), "M15": (15, 8, 4, 2, 1, 0)}
HQ = {"GS": (30, 16, 8), "1000g": (20, 10, 0), "1000": (30, 16, 0), "500g": (16, 8, 0), "500": (25, 13, 0), "250g": (8, 4, 0), "250": (13, 7, 0),
      "CH-175": (6, 3, 0), "CH-125": (5, 3, 0), "CH-100": (4, 2, 0), "CH-75": (4, 2, 0), "CH-50": (3, 1, 0)}
M = {"GS": (2000, 1300, 780, 430, 240, 130, 70, 10), "1000g": (1000, 650, 390, 215, 120, 65, 35, 10), "1000": (1000, 650, 390, 215, 120, 65, 10),
     "500g": (500, 325, 195, 108, 60, 32, 1), "500": (500, 325, 195, 108, 60, 1), "250g": (250, 163, 98, 54, 30, 18, 1), "250": (250, 163, 98, 54, 30, 1),
     "125": (125, 81, 49, 27, 15, 1), "W100": (100, 65, 39, 21, 12, 1), "W75": (75, 49, 29, 16, 9, 1), "W60": (60, 39, 23, 13, 7, 1), "W50": (50, 33, 20, 11, 6, 1),
     "W35": (35, 23, 14, 8, 4, 1), "W15": (15, 10, 6, 3, 1, 0)}
MQ = {"GS": (40, 30, 20), "1000g": (30, 20, 2), "1000": (30, 20, 2), "500g": (25, 13, 1), "500": (25, 13, 1), "250g": (18, 12, 1), "250": (18, 12, 1), "125": (6, 4, 1),
      "W100": (5, 3, 0), "W75": (3, 2, 0), "W60": (3, 2, 0), "W50": (2, 1, 0), "W35": (1, 0, 0), "W15": (0, 0, 0)}
GS = ("australian open", "french open", "roland garros", "wimbledon", "us open")
H1000 = {"indian wells", "miami", "madrid", "rome", "montreal", "toronto", "cincinnati", "shanghai", "paris"}   # obligatorios; Montecarlo va con el resto
H500 = {"rotterdam", "dallas", "rio de janeiro", "acapulco", "dubai", "doha", "barcelona", "munich", "halle", "london", "hamburg", "washington", "beijing", "tokyo", "basel", "vienna"}
W1000M = {"indian wells", "miami", "madrid", "rome", "montreal", "toronto", "cincinnati", "beijing"}
W1000F = {"doha", "dubai", "wuhan"}
W500 = {"adelaide", "brisbane", "abu dhabi", "linz", "charleston", "stuttgart", "strasbourg", "london", "berlin", "bad homburg", "washington", "monterrey", "guadalajara", "seoul", "singapore", "ningbo", "tokyo", "merida"}


def llano(s):
    s = unicodedata.normalize("NFD", (s or "").lower().replace("ø", "o").replace("ł", "l").replace("đ", "d").replace("ß", "ss"))
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


@lru_cache(1)
def _cat():
    try:
        return json.loads((RAIZ / "datos" / "categorias.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lunes(d):
    return d - timedelta(d.weekday())


def categoria(tour, torneo, ini):
    """Categoría del torneo: Grand Slams y grandes por nombre; challengers y WTA por el calendario guardado."""
    n = llano(torneo)
    c = re.sub(r" \d+$", "", n)
    if any(g in n for g in GS):
        return "GS"
    if tour.startswith("itf"):
        m = re.match(r"([MW]\d+)", torneo or "")
        return m.group(1) if m else None
    if "finals" in n or "cup" in n:
        return "NG" if "next gen" in n else "Finals" if "finals" in n and "cup" not in n else "UC" if "united" in n else None
    s = "h" if tour in ("atp", "challenger-men") else "m"
    for k in (0, -7, 7):
        for x in (n, c):
            v = _cat().get(f"{s}|{(lunes(ini) + timedelta(k)).isoformat()}|{x}")
            if v and (v.startswith("CH") if tour == "challenger-men" else v == "125" if tour == "challenger-women" else v in ("250", "500", "1000")):
                return v
    if tour == "atp":
        return "1000" if c in H1000 or c == "monte carlo" else "500" if c in H500 else "250"
    if tour == "wta":
        return "1000" if c in W1000M | W1000F else "500" if c in W500 else "250"
    return "125" if tour == "challenger-women" else "CH-75"


@lru_cache(1)
def filas():
    R = []
    for d in ("partidos", "itf"):
        for p in sorted(glob.glob(str(RAIZ / "datos" / d / "*.csv"))):
            with open(p, newline="", encoding="utf-8") as fh:
                # los ITF de enero a mayo de 2026 vienen de datos/puntos_itf.json (completos y con rondas)
                R += [r for r in csv.DictReader(fh) if r["fecha"] >= ("2025-11-01" if d == "partidos" else "2026-06-08")]
    return R


CORTE = (10, 20, 30, 50, 100, 250, 9999)   # puntos por victoria en la United Cup según el ranking del rival y la fase
UC = {"g": (55, 45, 40, 35, 25, 20, 15), "q": (80, 65, 55, 40, 35, 25, 20), "s": (130, 105, 90, 60, 40, 35, 25), "f": (180, 140, 120, 90, 60, 40, 35)}


@lru_cache(1)
def torneos():
    """[(categoría, nombre, primer día, último día, partidos)] de cada torneo jugado."""
    T = defaultdict(list)
    for r in filas():
        T[(r["tour"], r["torneo"])].append(r)
    out = []
    for (tour, tor), L in T.items():
        L.sort(key=lambda r: r["fecha"])
        g = [[L[0]]]
        for r in L[1:]:   # el mismo nombre puede repetirse en el año
            (g[-1].append(r) if (date.fromisoformat(r["fecha"]) - date.fromisoformat(g[-1][-1]["fecha"])).days <= 5 else g.append([r]))
        for x in g:
            a, b = date.fromisoformat(x[0]["fecha"]), date.fromisoformat(x[-1]["fecha"])
            c = categoria(tour, tor, a + (b - a) / 2)
            if c:
                out.append((c, tour, tor, a, b, x))
    return out


def _uc(rank, fase="g"):
    try:
        n = int(rank)
    except (TypeError, ValueError):
        n = 9999
    return UC[fase][next(i for i, t in enumerate(CORTE) if n <= t)]


@lru_cache(1)
def resultados():
    """{id: [{'c','t','fin','pts','r','g'}]}: puntos de cada jugador en cada torneo."""
    out = defaultdict(list)
    for c, tour, tor, a, b, L in torneos():
        muj = tour in ("wta", "challenger-women", "itf-women")
        rs = {r["ronda"] for r in L}
        pr = next((i for i, x in enumerate(RONDAS) if x in rs), None)
        J = defaultdict(list)
        for r in L:
            for s, o in (("ganador", "perdedor"), ("perdedor", "ganador")):
                J[r[s + "_id"]].append((r, s == "ganador", r[o + "_rank"]))
        if c in ("NG", None):
            continue
        for j, P in J.items():
            P.sort(key=lambda z: (z[0]["fecha"], (RONDAS.index(z[0]["ronda"]) if z[0]["ronda"] in RONDAS else -1)))
            if c == "Finals":
                w = [x for x in P if x[1]]
                pts = sum(400 if x[0]["ronda"] == "Semi-finals" else 500 if x[0]["ronda"] == "Final" else 200 for x in w)
                rd = P[-1][0]["ronda"]
            elif c == "UC":
                fs = lambda r: (lambda k: "f" if k == 0 else "s" if k == 1 else "q" if k <= 4 else "g")((b - date.fromisoformat(r["fecha"])).days) if (b - a).days >= 8 else "g"
                pts, rd = sum(_uc(x[2], fs(x[0])) for x in P if x[1]), ""
            else:
                tab, tq = (M, MQ) if muj else (H, HQ)
                k = c + ("g" if c in ("1000", "500", "250") and pr is not None and pr <= {"1000": 0, "500": 1, "250": 1}[c] else "")
                if k not in tab:
                    continue
                main = [x for x in P if x[0]["ronda"] in RONDAS]
                q = [x for x in P if x[0]["ronda"].startswith("Q") and x[0]["ronda"] in ("Q1", "Q2", "Q3")]
                pts, rd = 0, P[-1][0]["ronda"]
                if main:
                    u = main[-1]
                    i = RONDAS.index(u[0]["ronda"])
                    if u[1] and u[0]["ronda"] == "Final":
                        pts = tab[k][0]
                    else:
                        i += u[1]   # ganó su último partido registrado: sigue vivo o se retiró después
                        if not u[1] and len(main) == 1 and pr is not None and i > pr and i - pr <= 1:
                            i -= 1   # exento en primera ronda y pierde: puntos de primera ronda
                        t = tab[k][1:]
                        d = len(RONDAS) - 1 - i
                        pts = t[d] if d < len(t) else 0
                    if q and k in tq:
                        pts += tq[k][0]
                elif q:
                    n = max((x["ronda"] for x in L if x["ronda"] in ("Q1", "Q2", "Q3")), default="Q2")
                    if q[-1][1]:
                        pts = tq.get(k, (0, 0, 0))[0]
                    else:
                        pts = tq.get(k, (0, 0, 0))[1 if q[-1][0]["ronda"] == n else 2]
                elif not any(x["ronda"] for x in L):   # ITF sin rondas: se deduce por las victorias seguidas
                    w = sum(x[1] for x in P)
                    t = tab[k]
                    pts = t[0] if w >= 5 and P[-1][1] else t[max(1, 5 - w)] if w < 5 else t[1]
                    rd = "itf"
            out[j].append({"c": c, "t": tor, "tour": tour, "ini": a, "fin": b, "pts": pts, "r": rd, "g": P[-1][1], "m": muj})
    try:
        for j, L in json.loads((RAIZ / "datos" / "puntos_itf.json").read_text(encoding="utf-8")).items():
            for c, n, f, p, rd in L:
                b = date.fromisoformat(f)
                out[j].append({"c": c, "t": n, "tour": "itf-women" if c[0] == "W" else "itf-men", "ini": b - timedelta(6), "fin": b, "pts": p, "r": rd, "g": rd == "W", "m": c[0] == "W"})
    except (OSError, ValueError):
        pass
    return out


def entra(x):
    """Lunes en que se suman los puntos."""
    return lunes(x["fin"]) + timedelta(14 if x["tour"].startswith("itf") else 7)


def cuenta(L, dia, arriba=False):
    """(total, resultados que cuentan, los que se quedan fuera) en el ranking de ese lunes. arriba: top 30 de la ATP, a quien la United Cup le cuenta aparte."""
    V = [x for x in L if entra(x) <= dia < entra(x) + timedelta(364)]
    if not V:
        return 0, [], []
    muj = V[0]["m"]
    n = llano
    fijo, extra, resto = [], [], []
    for x in V:
        c = re.sub(r" \d+$", "", n(x["t"]))
        if x["c"] == "Finals" or (arriba and x["c"] == "UC"):
            extra.append(x)
        elif x["c"] == "GS" or (x["c"] == "1000" and not x["r"].startswith("Q") and (c in H1000 if not muj else c in W1000M)):
            (fijo if not x["r"].startswith("Q") else resto).append(x)
        else:
            resto.append(x)
    if muj:
        gs = [x for x in fijo if x["c"] == "GS"]
        mil = sorted((x for x in fijo if x["c"] != "GS"), key=lambda x: -x["pts"])
        f = sorted((x for x in resto if x["c"] == "1000" and re.sub(r" \d+$", "", n(x["t"])) in W1000F), key=lambda x: -x["pts"])
        fijo = gs + mil[:6] + f[:1]
        usados = {id(x) for x in fijo}
        resto = mil[6:] + [x for x in resto if id(x) not in usados]
    libres = 18 - len(fijo)
    resto.sort(key=lambda x: -x["pts"])
    dentro, fuera = resto[:libres], resto[libres:]
    for _ in range(3):   # un ATP 500 o 250 mejor, jugado después, tapa un Masters (en la WTA, desde 2027)
        if muj and dia < date(2027, 1, 1):
            break
        mm = sorted((x for x in fijo if x["c"] == "1000"), key=lambda x: x["pts"])
        ok = next(((a, b) for b in fuera if b["c"] in ("500", "250") for a in mm if b["pts"] > a["pts"] and b["ini"] > a["ini"]), None)
        if not ok:
            break
        a, b = ok
        fijo.remove(a); fuera.remove(b); dentro.append(b); fuera.append(a)
    S = [x for x in fijo + dentro + extra]
    return sum(x["pts"] for x in S), S, [x for x in fuera if x["pts"]]
