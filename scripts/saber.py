"""Lo que hay que saber de un jugador: puntos que se juega (con la pérdida real), inscripciones, torneos favoritos y carrera."""
import json
import re
from bisect import bisect_left
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import ranking as RK
from carrera import sede

RAIZ = Path(__file__).resolve().parent.parent
RES = {"W": "campeón", "Final": "final", "Semi-finals": "semifinales", "Quarter-finals": "cuartos", "1/8-finals": "octavos", "1/16-finals": "1/16", "1/32-finals": "1/32",
       "1/64-finals": "1/64", "F": "final", "SF": "semifinales", "QF": "cuartos", "R16": "octavos", "R32": "1/16", "R64": "1/32", "": "", "itf": ""}
ORD = {8: "campeón", 7: "final", 6: "semifinales", 5: "cuartos", 4: "octavos", 3: "1/16", 2: "1/32", 1: "1/64", 0: "grupo", -1: "previa"}
RND = {"Final": 7, "Semi-finals": 6, "Quarter-finals": 5, "1/8-finals": 4, "1/16-finals": 3, "1/32-finals": 2, "1/64-finals": 1}


def _j(r, v):
    try:
        return json.loads((RAIZ / "datos" / r).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return v


carrera = lru_cache(1)(lambda: _j("carrera.json", {}))
inscritos = lru_cache(1)(lambda: _j("inscritos.json", {"torneos": [], "j": {}, "bajas": []}))


@lru_cache(1)
def oficiales():
    """{id: ranking oficial}"""
    d = json.loads((RAIZ / "docs" / "jugadores" / "indice.json").read_text(encoding="utf-8"))["jugadores"]
    o = _j("oficial.json", {}).get("j", {})
    return {x[0]: (o.get(x[0]) or int(x[5]), x[3]) for x in d if o.get(x[0]) or str(x[5] or "").isdigit()}


@lru_cache(4)
def totales(dia):
    """{sexo: ([totales de mayor a menor en negativo], ...)} con los que tienen ranking oficial, y {id: total}"""
    of, T = oficiales(), {}
    for j, L in RK.resultados().items():
        if j in of:
            T[j] = RK.cuenta(L, dia, arr(j))[0]
    return {s: sorted(-v for j, v in T.items() if of[j][1] == s) for s in ("hombres", "mujeres")}, T


def puesto(total, sexo, dia):
    return bisect_left(totales(dia)[0][sexo], -total) + 1


def tabla(hoy):
    """{id: [oficial, puntos, puesto en vivo, puntos en vivo, puesto en la race, puntos de la race, fiable]} de los 1.000 primeros de cada circuito.
    En vivo = el ranking del lunes que viene con lo jugado hasta ahora. A quien nos falta algún torneo se le corrige el punto de partida con su puesto oficial."""
    of, R = oficiales(), RK.resultados()
    d0 = RK.lunes(hoy)
    d1 = d0 + timedelta(7)
    ano = (hoy + timedelta(4)).year   # la temporada empieza con la semana de Año Nuevo
    ini = {"hombres": RK.lunes(date(ano, 1, 1)) - timedelta(4), "mujeres": RK.lunes(date(ano, 1, 1)) - timedelta(4)}
    fin = {"hombres": date(ano + 1, 1, 1), "mujeres": date(ano + 1, 1, 1)}
    for c, tour, _, a, _, _ in RK.torneos():   # en la WTA la race va de una semana antes de unas Finals a dos semanas antes de las siguientes
        if c == "Finals" and tour == "wta":
            if a.year == ano - 1:
                ini["mujeres"] = a - timedelta(9)
            elif a.year == ano:
                fin["mujeres"] = a - timedelta(9)
    orden, T0 = totales(d0)
    out = {}
    for s in ("hombres", "mujeres"):
        V, C = [], []
        for j, (o, sx) in of.items():
            if sx != s or o > 1000:
                continue
            L = R.get(j, [])
            t0, t1 = T0.get(j, 0), RK.cuenta(L, d1, arr(j))[0]
            base = -orden[s][min(o, len(orden[s])) - 1] if orden[s] else t0
            V.append((base + t1 - t0, -o, j, t0, t1))
            # la race de la WTA no cuenta WTA 125 ni ITF; ninguna de las dos cuenta las Finals del año anterior
            Z = [x for x in L if ini[s] <= x["ini"] < fin[s] and x["c"] != "Finals" and not (s == "mujeres" and x["c"] not in ("GS", "1000", "500", "250", "UC"))]
            C.append((RK.cuenta(Z, max((RK.entra(x) for x in Z), default=d1), arr(j), todo=True)[0], -o, j))
        V.sort(reverse=True); C.sort(reverse=True)
        race = {j: (i + 1, p) for i, (p, _, j) in enumerate(C) if p}
        for i, (_, o, j, t0, t1) in enumerate(V):
            p = puesto(t0, s, d0)
            out[j] = [-o, t0, i + 1, t1, *(race.get(j) or (None, 0)), int(abs(p + o) <= max(5, .15 * -o))]
    return out


def arr(j):
    o = oficiales().get(j)
    return o[0] if o and o[1] == "hombres" and o[0] <= 30 else None


def txt(x):
    r = x["r"]
    if x["c"] == "Finals":
        return "Finals"
    if r in ("Q1", "Q2", "Q3"):
        return "previa"
    return "campeón" if x["g"] and r in ("Final", "W") else RES.get(r, r)


@lru_cache(4000)
def puntos(j, hoy, semanas=16):
    """Total, puesto, fiabilidad, lo que cuenta y lo que caduca cada semana: bruto (lo que se va) y neto (lo que de verdad pierde)."""
    L = RK.resultados().get(j)
    of = oficiales().get(j)
    if not L or not of:
        return None
    d0 = RK.lunes(hoy)
    tot, S, F = RK.cuenta(L, d0, arr(j))
    if not tot:
        return None
    p = puesto(tot, of[1], d0)
    f = lambda x: [x["t"], x["c"], x["pts"], txt(x), (RK.entra(x) + timedelta(364)).isoformat()]
    sem, ant = [], tot
    for k in range(semanas):
        d = d0 + timedelta(7 * (k + 1))
        n, S2, _ = RK.cuenta(L, d, arr(j))
        v = {id(x) for x in S2}
        cae = [x for x in RK.cuenta(L, d - timedelta(7), arr(j))[1] if RK.entra(x) + timedelta(364) <= d]
        sem.append({"l": (d - timedelta(7)).isoformat(), "b": sum(x["pts"] for x in cae), "n": ant - n, "t": [[x["t"], x["c"], x["pts"], txt(x)] for x in sorted(cae, key=lambda x: -x["pts"]) if x["pts"]]})
        ant = n
    return {"tot": tot, "p": p, "of": of[0], "ok": int(abs(p - of[0]) <= max(5, .15 * of[0])), "cu": [f(x) for x in sorted(S, key=lambda x: -x["pts"]) if x["pts"]],
            "fu": [f(x) for x in sorted(F, key=lambda x: -x["pts"])[:5]], "sem": sem}


def aqui(j, partidos, torneo, ini):
    """Sus partidos ya jugados en este torneo, del más antiguo al más nuevo."""
    return sorted((p for p in partidos if p[1] == torneo and 0 <= (ini - date.fromisoformat(p[0])).days <= 14), key=lambda p: (p[0], RND.get(p[5], 0)))


def ronda_de(pa, pb, tour, torneo, ini):
    """La fuente no dice la ronda de los partidos por jugar: se deduce de lo que cada uno ha ganado ya en el torneo."""
    r = 0
    for P in (pa, pb):
        if P and P[-1][10]:
            r = max(r, RND[P[-1][5]] + 1 if P[-1][5] in RND else 0)
    if not r:   # estreno de los dos: primera ronda del cuadro, si el cuadro ya ha empezado
        T = [RND[x["ronda"]] for x in RK.filas() if x["torneo"] == torneo and x["tour"] == tour and x["ronda"] in RND and 0 <= (ini - date.fromisoformat(x["fecha"])).days <= 14]
        r = min(T, default=0)
        r = r if r <= 3 else 0
    return next((k for k, v in RND.items() if v == r), None) if r <= 7 else None


def si_pasa(j, tour, torneo, ini, ronda, prev=()):
    """(total y puesto si pierde este partido, si lo gana) cuando se cierre la semana. None si no se puede saber."""
    of = oficiales().get(j)
    L = RK.resultados().get(j) or []
    if not of or ronda not in RND:
        return None
    muj = of[1] == "mujeres"
    c = RK.categoria(tour, torneo, ini)
    tab = (RK.M if muj else RK.H).get(c)
    if not tab:
        return None
    fin = RK.lunes(ini) + timedelta(6)
    dia = RK.lunes(fin) + timedelta(7)
    base = [x for x in L if not (x["ini"] >= ini - timedelta(9) and x["t"] == torneo)]
    out = []
    for g in (0, 1):
        o = RND[ronda] + g
        d = 7 - o
        pts = tab[0] if o == 8 else tab[1 + d] if 1 + d < len(tab) else 0
        if any(p[5] in RK.PREVIA and p[10] for p in prev):   # viene de la previa: esos puntos también cuentan
            pts += (RK.MQ if muj else RK.HQ).get(c, (0,))[0]
        x = {"c": c, "t": torneo, "tour": tour, "ini": RK.lunes(ini), "fin": fin, "pts": pts, "r": ronda, "g": g, "m": muj}
        n = RK.cuenta(base + [x], dia, arr(j))[0]
        out.append((n, puesto(n, of[1], RK.lunes(ini)), pts))
    return out


def agenda(j, hoy):
    """Próximos torneos en los que está inscrito: [lunes, torneo, categoría, pista, estado, puesto, ranking protegido]"""
    I = inscritos()
    l = RK.lunes(hoy).isoformat()
    es = lambda t: [t[0], {"Australian Open Qualifying": "Previa del Open de Australia", "Australian Open": "Open de Australia"}.get(t[1], t[1]), t[2], t[3]]
    return sorted([[*es(I["torneos"][x[0]]), *x[1:]] for x in I["j"].get(j, []) if I["torneos"][x[0]][0] >= l], key=lambda x: (x[0], x[4] in ("baja", "reserva")))


def bajas(j):
    return [[b[0], b[2], b[3]] for b in inscritos().get("bajas", []) if b[1] == j]


def torneos_de(j, partidos):
    """Historial por torneo (carrera hasta 2024 + nuestros partidos desde 2025), con lo que se aparta de su nivel normal."""
    C = carrera().get(j) or {}
    S = {k: list(v) for k, v in (C.get("s") or {}).items()}
    W, N = {}, {"c": [0, 0], "t": [0, 0]}
    for k, v in (C.get("niv") or {}).items():
        if k in "gtc":
            N["c" if k == "c" else "t"][0] += v[0]; N["c" if k == "c" else "t"][1] += v[1]
    for p in partidos:
        if p[12] == "walkover" or p[2].startswith("itf") or p[0] < "2024-12-29":
            continue
        z = "c" if p[2].startswith("chall") else "t"
        N[z][1 - p[10]] += 1
        k = sede(p[1]) + "|" + z
        x = S.setdefault(k, [0, 0, -1, 0, 0, 0])
        x[5] = max(x[5], int(p[0][:4]))
        x[1 - p[10]] += 1
        W.setdefault(k, [set(), p[1]])[0].add(p[0][:4])
        o = 8 if p[5] == "Final" and p[10] else RND.get(p[5], -1)
        if o >= x[2]:
            x[2], x[3] = o, int(p[0][:4])
    out = []
    for k, x in S.items():
        n, z = k.split("|")
        w, l = x[0], x[1]
        a, b = N[z]
        e = a / max(1, a + b)
        out.append({"k": k, "t": NOMBRE.get(n) or (re.sub(r"\s\d+$", "", W[k][1]) if k in W else n.title()), "w": w, "l": l, "m": ORD.get(x[2], ""), "o": x[2], "y": x[3], "a": x[4] + len(W.get(k, [()])[0]),
                    "u": x[5], "d": round((w - (w + l) * e) / (w + l + 6), 3), "z": z})
    return out


NOMBRE = {"french open": "Roland Garros", "australian open": "Open de Australia", "canada": "Canadá", "us open": "US Open", "finals": "Finals", "london": "Londres", "hertogenbosch": "'s-Hertogenbosch", "olympics": "Juegos Olímpicos"}


def favoritos(j, partidos):
    L = [x for x in torneos_de(j, partidos) if "cup" not in x["k"] and "next gen" not in x["k"]]
    # solo los de los últimos 4 años; a los del circuito grande se les enseña antes ese nivel
    a = max((x["u"] for x in L), default=0)
    L = [x for x in L if x["u"] >= a - 3 and x["w"] + x["l"] >= 5]
    g = sum(1 for p in partidos[:25] if p[2] in ("atp", "wta")) >= 13
    b = sorted((x for x in L if x["d"] > .04 and x["w"] > x["l"]), key=lambda x: -(x["d"] + .02 * (x["o"] == 8) + (.15 if g and x["z"] == "t" else 0)))[:5]
    m = sorted((x for x in L if x["d"] < -.06 and "finals" not in x["k"]), key=lambda x: x["d"])[:3]
    c = lambda x: [x["t"], x["w"], x["l"], x["m"], x["y"], x["a"], x["z"]]
    return [c(x) for x in b], [c(x) for x in m]


def en_este(j, partidos, torneo, tour):
    """Su historial completo en este torneo."""
    k = sede(torneo) + "|" + ("c" if tour.startswith("chall") else "t")
    return next((x for x in torneos_de(j, partidos) if x["k"] == k), None)


def vida(j, partidos, hoy):
    """Edad, altura, mano, mejor ranking, balance por superficie y títulos de toda la carrera."""
    C = carrera().get(j)
    if not C:
        return None
    s = {k: list(v) for k, v in C["sup"].items()}
    t, f = dict(C["tit"]), dict(C["fin"])
    for p in partidos:
        if p[12] == "walkover" or p[0] < "2024-12-29":
            continue
        k = {"hard": "d", "clay": "t", "grass": "h", "carpet": "d"}.get(p[3])
        if k:
            s[k][1 - p[10]] += 1
        if p[5] == "Final" and "Next Gen" not in p[1]:
            n = "g" if any(g in RK.llano(p[1]) for g in RK.GS) else "t" if p[2] in ("atp", "wta") else "c"
            d = t if p[10] else f
            d[n] = d.get(n, 0) + 1
    r = C.get("r")
    of = oficiales().get(j)
    if of and r and of[0] < r[0]:
        r = [of[0], hoy.strftime("%Y%m%d")]
    n = C.get("n") or ""
    ed = None
    if len(n) == 8 and n[4:] != "0000":
        b = date(int(n[:4]), int(n[4:6]), max(1, int(n[6:])))
        ed = hoy.year - b.year - ((hoy.month, hoy.day) < (b.month, b.day))
    return {"ed": ed, "h": C.get("h"), "m": C.get("m"), "r": r, "sup": s, "tit": t, "fin": f}


def todo(j, partidos, itf, hoy):
    b, m = favoritos(j, partidos)
    itf = [p for p in itf if p[0] >= "2025-01-01"]
    return {k: v for k, v in {"v": vida(j, partidos + itf, hoy), "p": puntos(j, hoy), "a": agenda(j, hoy), "b": bajas(j), "f": b, "x": m}.items() if v}
