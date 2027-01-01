"""Fun del día: una combinada pequeña (cuota total de 3 a 4,6) para seguir los partidos con emoción. NO es una apuesta de valor.

Cómo elige: en cada partido mira ganador, primer set, hándicap de juegos, total de juegos y si acaba en dos sets. Para cada opción calcula la
probabilidad con la cuota de todas las casas sin margen y los últimos 12 partidos de los dos, y solo admite las que tienen los números a favor.
Combina de 2 a 5 partidos con tipos de apuesta distintos (tres si puede). Regla ajustada con enero-junio de 2026 y probada en julio-noviembre
(173 días, cuota 3,42): acierta el 28% y queda en +0,5% (±12). Lo normal a la larga es perder algo: es diversión, no valor.
Una por día. Se fija la noche anterior a partir de las 22 (o en cuanto haya partidos ese día) y ya no cambia.
Salida: docs/datos/fun.json, con todas las que ha propuesto y cómo acabaron."""
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from zoneinfo import ZoneInfo

from contexto import tras_llegar_lejos

RAIZ = Path(__file__).resolve().parent.parent
WEB = "https://jugandofm-dotcom.github.io/tenis-elo/"
RUTA = RAIZ / "docs" / "datos" / "fun.json"
MADRID = ZoneInfo("Europe/Madrid")
CMIN, CMAX, TMIN, TMAX, PATAS = 1.15, 2.05, 3.0, 4.6, 5
# el hándicap de favorito salía a 1,33, pero con pocos partidos a cuotas bajas: se deja prudente, como los demás mercados
# probabilidad real de cada mercado según la de las casas sin margen y las estadísticas de los jugadores: (a, b, c), ajustado con 2026
MOD = {"ganador": (-.0107, 1.2035, 0), "hcp+": (.0218, 1.1776, .0045), "hcp-": (-.02, 1.15, .0055), "s25": (-.0797, 1.216, .2372), "set1": (.002, 1.1561, 0),
       "to": (-.0575, 1.0856, .0167), "tu": (.0481, 1.0458, .0161)}
# lo mismo, ajustado a las cuotas de los picks (1,60-2,50)
PMIN, PMAX = 1.60, 2.50
MODP = {"ganador": (-.0013, 1.1689, 0), "hcp+": (.0147, 1.2675, .0058), "hcp-": (-.0135, 1.2544, .0064), "s25": (-.121, 1.2997, .2856), "set1": (.0022, 1.1139, 0),
        "to": (-.0506, 1.0296, .0165), "tu": (.0495, 1.048, .0162)}
MODF = {"to": "to", "tu": "tu"}
OPT = .92   # al elegir siempre lo que mejor pinta, la previsión sale algo optimista: en la prueba decía 31% y fue 28%


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def ficha12(F):
    """Medias de sus últimos 12 partidos al mejor de tres: juegos totales, diferencia de juegos, sets y primer set ganado."""
    v = []
    for p in F["partidos"]:
        if p[12] != "completo" or len(v) == 12:
            continue
        try:
            q = [tuple(int(z) for z in x.split("(")[0].split("-")) for x in p[11].split()]
        except ValueError:
            continue
        if len(q) < 2 or max(sum(a > b for a, b in q), sum(a < b for a, b in q)) != 2:
            continue
        a, b = sum(x[0] for x in q), sum(x[1] for x in q)
        v.append((a + b, a - b, len(q), q[0][0] > q[0][1]))
    n = len(v)
    return None if n < 6 else {"n": n, "tot": sum(x[0] for x in v) / n, "dif": sum(x[1] for x in v) / n, "sets": sum(x[2] for x in v) / n, "s1": sum(x[3] for x in v), "dos": sum(x[2] == 2 for x in v)}


def prob(fam, q, x, mod=None):
    a, b, c = (mod or MOD)[fam]
    return 1 / (1 + math.exp(-(a + b * math.log(q / (1 - q)) + c * x)))


nf = lambda x, d=1: f"{x:.{d}f}".replace(".", ",")


def candidatos(filas, casas, ficha, movido, ahora, cmin=None, cmax=None, motivo=None, mod=None):
    """De cada partido, las opciones de cada mercado con sus cuotas, su probabilidad y los datos que las respaldan."""
    out, motivo = [], {} if motivo is None else motivo
    cmin, cmax = cmin or CMIN, cmax or CMAX
    hace = lambda x: (ahora.date() - datetime.fromisoformat(x).date()).days
    for f in filas:
        mk, r = f.get("mk") or {}, f["r"]
        ini = r.get("startTime")
        if mk.get("justa") is None or not ini:
            motivo[r.get("matchId")] = "cuotas"   # aún no hemos bajado las cuotas de este partido
            continue
        ini = datetime.fromisoformat(ini.replace("Z", "+00:00"))
        if ini < ahora + timedelta(minutes=45):
            continue
        J = [((r.get(k) or {}).get("playerId"), f[z]["nombre"]) for k, z in (("player1", "A"), ("player2", "B"))]
        F = [ficha(j) if j else None for j, _ in J]
        if not all(F):
            motivo[r.get("matchId")] = "datos"
            continue
        # vuelve tras más de dos meses: se avisa, pero no se descarta. Medido en 2025-26: en el primer partido tras 120 días o más ganan lo que dicen
        # las casas (357 partidos), y apostar siempre contra ellos pierde como cualquier otra cosa
        nota = [f"{y[1]} vuelve tras {hace(x['partidos'][0][0])} días sin partidos en nuestros datos: puede llegar mejor o peor de lo que dicen sus números" for y, x in zip(J, F) if x.get("partidos") and hace(x["partidos"][0][0]) > 90]
        if any(hace(m[0]) <= 14 for x in F for m in x.get("mto") or []) or any(p[12] == "retirada" and not p[10] and hace(p[0]) <= 21 for x in F for p in x["partidos"][:3]):
            motivo[r.get("matchId")] = "fisico"
            continue   # con dudas físicas en cualquiera de los dos, fuera el partido entero
        # quien llega de ganar o de una final y cambia de superficie, o vuelve de un parón, rinde peor en su primer partido: no se apuesta por él
        flojos = {j for (j, _), x in zip(J, F) if (tras_llegar_lejos(x, f["torneo"], r.get("surface") or "hard", ini.astimezone(MADRID).date()) or {}).get("malo")}
        S = [ficha12(x) for x in F]
        largo = r.get("tour") == "atp" and any(k in f["torneo"].lower() for k in ("australian open", "french open", "wimbledon", "us open")) and "qualif" not in (r.get("tournamentStage") or "").lower()
        sup = f.get("sup_txt") or f["sup"]
        base = {"mid": r.get("matchId"), "ini": ini.isoformat(), "hora": f["hora"], "t": f["torneo"], "c": f["circ"], "s": sup, "a": list(J[0]), "b": list(J[1])}

        def mete(fam, k, q, x, cu, lab, por, **mas):
            cu = {casas[c]: o for c, o in cu.items() if c in casas and o and cmin <= o <= cmax}
            if cu and .2 < q < .95 and mas.get("jid") not in flojos:
                out.append({**base, "fam": fam, "k": k, "q": round(prob(MODF.get(k) or (fam if fam != "hcp" else "hcp-" if mas["neg"] else "hcp+"), q, x, mod), 4), "cu": cu, "lab": lab, "por": por + nota, **mas})

        todas = lambda d, l: {c: v[l] for c, v in (d or {}).items() if v and v[0] and v[1]}
        justo = lambda d: (lambda v: sum(v) / len(v) if len(v) >= 2 else None)([(1 / v[0]) / (1 / v[0] + 1 / v[1]) for v in (d or {}).values() if v and v[0] and v[1]])
        for l in (0, 1):
            yo, riv = J[l], J[1 - l]
            q = mk["justa"] if l == 0 else 1 - mk["justa"]
            u = [p for p in F[l]["partidos"] if p[12] != "walkover" and p[14] is not None][:10]
            g, esp = sum(p[10] for p in u), sum(p[14] for p in u) / 100
            if len(u) >= 6 and g > esp and movido(mk) * (1 if l == 0 else -1) >= -1:
                cru = {"dura": "hard", "cubierta": "hard", "tierra": "clay", "hierba": "grass"}.get(sup, "?")
                V = [p[10] for p in F[l]["partidos"] if p[12] != "walkover" and hace(p[0]) <= 365 and cru in str(p[3]).lower()]
                por = [f"Ha ganado {g} de sus últimos {len(u)}; las casas esperaban {nf(esp)}"]
                if len(V) >= 5 and sum(V) * 2 > len(V):
                    por.append(f"{sum(V)}-{len(V) - sum(V)} en {'dura' if sup == 'cubierta' else sup} en el último año")
                mete("ganador", f"g{l}", q, 0, todas(mk.get("casas"), l), f"Gana {yo[1]}", por, jid=yo[0])
            if not all(S):
                continue
            q1 = justo(mk.get("set1"))
            if q1 and (mod is None or S[l]["s1"] / S[l]["n"] > S[1 - l]["s1"] / S[1 - l]["n"]):   # en los picks, solo quien suele ganarlo más que el rival
                mete("set1", f"s{l}", q1 if l == 0 else 1 - q1, S[l]["s1"] / S[l]["n"] - S[1 - l]["s1"] / S[1 - l]["n"], todas(mk.get("set1"), l), f"{yo[1]} gana el primer set",
                     [f"Ha ganado el primer set en {S[l]['s1']} de sus últimos {S[l]['n']}", f"{riv[1]}, en {S[1 - l]['s1']} de {S[1 - l]['n']}"], jid=yo[0])
            if largo:
                continue
            for ln, qh, cs in (mk.get("alt") or {}).get("h", []):
                L = ln if l == 0 else -ln
                d = S[l]["dif"] - S[1 - l]["dif"]
                if d <= 0:
                    continue   # solo si los números van a su favor
                dice = lambda v: f"gana por {nf(v)} juegos de media" if v > 0 else f"pierde por {nf(-v)} juegos de media" if v < 0 else "acaba empatado a juegos de media"
                mete("hcp", f"h{l}", qh if l == 0 else 1 - qh, d, todas(cs, l), f"{yo[1]} {'+' if L > 0 else '−'}{nf(abs(L))} juegos",
                     [f"En sus últimos {S[l]['n']}, {dice(S[l]['dif'])}", f"{riv[1]} {dice(S[1 - l]['dif'])}", ("Vale aunque pierda por menos de " if L > 0 else "Tiene que ganar por más de ") + f"{nf(abs(L))} juegos"], jid=yo[0], lin=L, neg=int(L < 0))
        if largo or not all(S):
            continue
        for ln, qt, cs in (mk.get("alt") or {}).get("t", []):
            m = (S[0]["tot"] * S[0]["n"] + S[1]["tot"] * S[1]["n"]) / (S[0]["n"] + S[1]["n"]) - ln
            for l, sel in ((0, "over"), (1, "under")):
                if (m > 0) == (l == 0):   # solo hacia donde apuntan sus partidos
                    mete("tot", "to" if l == 0 else "tu", qt if l == 0 else 1 - qt, abs(m), todas(cs, l), f"{'Más' if l == 0 else 'Menos'} de {nf(ln)} juegos",
                         [f"Los últimos {S[0]['n']} de {J[0][1]}: {nf(S[0]['tot'])} juegos de media", f"Los últimos {S[1]['n']} de {J[1][1]}: {nf(S[1]['tot'])}"], sel=sel, lin=ln)
        q2 = justo(mk.get("sets25"))
        m = (S[0]["sets"] * S[0]["n"] + S[1]["sets"] * S[1]["n"]) / (S[0]["n"] + S[1]["n"])
        if q2 and m < 2.4:
            mete("s25", "u25", 1 - q2, 2.4 - m, todas(mk.get("sets25"), 1), "Acaba en dos sets", [f"{x[1]}: {s['dos']} de sus últimos {s['n']} acabaron en dos sets" for x, s in zip(J, S)], sel="under")
    return out


def monta(C):
    """La combinada: de cada partido, lo que mejor sale en los números; con tipos de apuesta distintos, todas en la misma casa
    y, si se puede, de 9 a 24 h para poder verla."""
    despierto = lambda x: 9 <= datetime.fromisoformat(x["ini"]).astimezone(MADRID).hour
    op = []
    for casa in sorted({c for x in C for c in x["cu"]}):
        B = {}
        for x in C:
            if casa in x["cu"]:
                v, k = math.log(x["q"] * x["cu"][casa]), (x["mid"], x["fam"])
                if k not in B or v > B[k][0]:
                    B[k] = (v, x)
        L, c = [], {}
        for z in sorted(B.values(), key=lambda z: (not despierto(z[1]), -z[0])):   # hasta 6 de cada tipo
            if c.get(z[1]["fam"], 0) < 6:
                c[z[1]["fam"]] = c.get(z[1]["fam"], 0) + 1
                L.append(z)
        for n in range(2, PATAS + 1):
            for S in combinations(L[:22], n):
                o = math.prod(x["cu"][casa] for _, x in S)
                if TMIN <= o <= TMAX and len({x["mid"] for _, x in S}) == n and len({x["fam"] for _, x in S}) >= min(n, 3):
                    op.append((sum(despierto(x) for _, x in S) / n >= .75, sum(v for v, _ in S) + (.02 if casa == "Winamax" else 0), casa, [x for _, x in S]))
    if not op:
        return None
    _, _, casa, S = max(op, key=lambda z: z[:2])
    tot = {c: round(math.prod(x["cu"][c] for x in S), 2) for c in set.intersection(*(set(x["cu"]) for x in S))}
    mejor = max(tot, key=tot.get)   # para esas mismas selecciones, la casa que más paga (Winamax si se queda a menos de un 2%)
    casa = "Winamax" if tot.get("Winamax", 0) >= .98 * tot[mejor] else mejor
    S = sorted(S, key=lambda x: x["ini"])
    R = {}   # recambios en la misma casa: la mejor opción de cada partido y tipo, primero las de mejor precio
    for x in sorted((x for x in C if casa in x["cu"] and not any(x["mid"] == y["mid"] and x["lab"] == y["lab"] for y in S)), key=lambda x: (not despierto(x), -x["q"] * x["cu"][casa])):
        R.setdefault((x["mid"], x["fam"]), x)
    R = [z for y in S for z in sorted(R.values(), key=lambda x: abs(math.log(x["cu"][casa] / y["cu"][casa])) - .3 * math.log(x["q"] * x["cu"][casa]) + .5 * (not despierto(x)))[:8]]
    R = list({(x["mid"], x["fam"]): x for x in R}.values())
    pata = lambda x: {**{k: v for k, v in x.items() if k not in ("cu", "neg")}, "cuota": x["cu"][casa]}
    return {"alt": [pata(x) for x in R],"casa": casa, "cuota": tot[casa], "otras": dict(sorted(((c, t) for c, t in tot.items() if c != casa), key=lambda z: -z[1])),
            "q": round(math.prod(x["q"] for x in S) * OPT, 4),
            "ini": S[0]["ini"], "legs": [pata(x) for x in S]}


FONDO = RAIZ / "docs" / "datos" / "fun_fondo.json"


def fondo(filas, casas, ficha, movido, ahora=None):
    """Todo lo que puede entrar en «Hazla a tu medida» (docs/mifun.js): las mismas opciones con los números a favor que usa la fun del día, con más margen de
    cuota. {"hecho", "M": {mid: [ini, torneo, circuito, pista, a, b]}, "O": [[mid, fam, k, q, lab, línea, sel, jid, {casa: cuota}, [motivos]]]}"""
    ahora = ahora or datetime.now(timezone.utc)
    G = {}
    for x in candidatos(filas, casas, ficha, movido, ahora, 1.12, 3.2):
        G.setdefault((x["mid"], x["fam"], x["k"]), []).append(x)
    M, O = {}, []
    for L in G.values():   # de cada mercado con muchas líneas, las tres mejores de precio en cuotas distintas
        L.sort(key=lambda x: -x["q"] * max(x["cu"].values()))
        S = []
        for x in L:
            if len(S) < 3 and all(abs(math.log(max(x["cu"].values()) / max(y["cu"].values()))) > .12 for y in S):
                S.append(x)
        for x in S:
            M[x["mid"]] = [x["ini"], x["t"], x["c"], x["s"], x["a"], x["b"], x["hora"]]
            O.append([x["mid"], x["fam"], x["k"], x["q"], x["lab"], x.get("lin"), x.get("sel"), x.get("jid"), x["cu"], x["por"]])
    FONDO.write_text(json.dumps({"hecho": ahora.isoformat(timespec="minutes"), "opt": OPT, "M": M, "O": O}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Fun a medida: {len(O)} opciones de {len(M)} partidos")


def acierta(x, r):
    """1 acierta, 0 falla, -1 nula (no se jugó, hubo retirada o quedó justo en la línea: cada casa tiene su norma)."""
    if r["estado"] != "completo":
        return -1
    q = [tuple(int(z) for z in s.split("(")[0].split("-")) for s in r["resultado"].split()]
    g, yo = sum(a for a, _ in q) - sum(b for _, b in q), 1 if x.get("jid") == r["ganador_id"] else -1
    k = x["k"][0] if x["k"] not in ("to", "tu", "u25") else x["k"]
    d = {"g": lambda: yo, "s": lambda: yo * (q[0][0] - q[0][1]), "h": lambda: yo * g + x["lin"], "u25": lambda: 1 if len(q) == 2 else -1,
         "to": lambda: sum(a + b for a, b in q) - x["lin"], "tu": lambda: x["lin"] - sum(a + b for a, b in q)}[k]()
    return -1 if d == 0 else int(d > 0)


def resolver(L):
    falta = {x["mid"] for d in L if d.get("res") is None for x in d["legs"]}
    if not falta:
        return
    P = {}
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
        with open(p, newline="", encoding="utf-8") as fh:
            P.update({r["match_id"]: r for r in csv.DictReader(fh) if r["match_id"] in falta})
    for d in L:
        if d.get("res") is not None:
            continue
        for x in d["legs"]:
            r = P.get(x["mid"])
            if r and "r" not in x:
                x["r"] = acierta(x, r)
                x["m"] = r["resultado"]
        R = [x.get("r") for x in d["legs"]]
        if d.get("res") is None and (0 in R or None not in R):
            d.pop("alt", None)   # ya no hacen falta los recambios
        if 0 in R:
            d["res"] = -1.0
        elif None not in R:
            o = 1
            for x in d["legs"]:
                o *= x["cuota"] if x["r"] == 1 else 1
            d["res"] = round(o - 1, 2)


def actualizar(filas, casas, ficha, movido, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    loc = ahora.astimezone(MADRID)
    L = [d for d in leer() if d.get("fija") or d["d"] >= loc.date().isoformat()]
    resolver(L)
    C = candidatos(filas, casas, ficha, movido, ahora)
    for dia in (loc.date(), loc.date() + timedelta(days=1)):
        k = dia.isoformat()
        if any(d["d"] == k and d.get("fija") for d in L):
            continue
        L = [d for d in L if d["d"] != k]
        m = monta([x for x in C if datetime.fromisoformat(x["ini"]).astimezone(MADRID).date() == dia])
        if m:
            L.append({"d": k, "hecho": ahora.isoformat(timespec="seconds"), "fija": int(dia == loc.date() or loc.hour >= 22), **m})
    L.sort(key=lambda d: d["d"])
    RUTA.write_text(json.dumps(L[-500:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Fun del día:", "; ".join(f"{d['d']} cuota {d['cuota']} en {d['casa']} ({len(d['legs'])})" for d in L[-2:]) or "sin partidos suficientes")
    return L


def del_dia(dia):
    return next((d for d in leer() if d["d"] == dia and d.get("fija")), None)


PICKS, HIST = RAIZ / "docs" / "datos" / "picks.json", RAIZ / "docs" / "datos" / "picks_hist.json"


def _lee(p, v):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return v


def picks(filas, casas, ficha, movido, ahora=None):
    """«Recomiéndame un pick»: en cada partido, hasta tres opciones de tipos distintos, de la que mejor sale a la que menos.
    A cuotas de 1,60 a 2,50. Ajustado con ene-jun de 2026 y probado con jul-nov (8.563 partidos, uno por partido, cuota media 1,71): acierta el 56% y pierde un 4,2%.
    El primero de cada partido se guarda en picks_hist.json para medir cómo van de verdad."""
    ahora = ahora or datetime.now(timezone.utc)
    mot, G = {}, {}
    for x in candidatos(filas, casas, ficha, movido, ahora, PMIN, PMAX, mot, MODP):
        casa = max(x["cu"], key=lambda c: x["cu"][c])
        if x["cu"].get("Winamax", 0) >= .98 * x["cu"][casa]:
            casa = "Winamax"
        y = {**{k: v for k, v in x.items() if k not in ("cu", "neg")}, "casa": casa, "cuota": x["cu"][casa]}
        y["e"] = round(y["q"] * y["cuota"] - 1, 3)
        g = G.setdefault(x["mid"], {})
        if x["fam"] not in g or y["e"] > g[x["fam"]]["e"]:
            g[x["fam"]] = y
    N = {m: sorted(g.values(), key=lambda y: -y["e"])[:3] for m, g in G.items()}
    N.update({m: v for m, v in mot.items() if m not in N})
    V, H = _lee(PICKS, {}), _lee(HIST, [])
    ya = {x["mid"] for x in H}
    ini = lambda L: datetime.fromisoformat(L[0]["ini"])
    # los que empiezan en menos de 45 minutos conservan su última recomendación, para poder consultarla hasta el final
    N.update({m: L for m, L in V.items() if m not in N and isinstance(L, list) and L and ini(L) > ahora})
    for m, L in V.items():   # los que ya han empezado pasan al marcador
        if isinstance(L, list) and L and m not in N and m not in ya and ini(L) <= ahora:
            H.append({k: L[0][k] for k in ("mid", "ini", "fam", "k", "jid", "lin", "lab", "cuota", "q", "e") if k in L[0]})
    falta = {x["mid"] for x in H if "r" not in x}
    if falta:
        R = {}
        for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
            with open(p, newline="", encoding="utf-8") as fh:
                R.update({r["match_id"]: r for r in csv.DictReader(fh) if r["match_id"] in falta})
        for x in H:
            if "r" not in x and x["mid"] in R:
                x["r"] = acierta(x, R[x["mid"]])
    picks_del_dia(N, ahora)
    import argumento
    argumento.escribir(filas, N, movido)
    PICKS.write_text(json.dumps(N, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    HIST.write_text(json.dumps(H[-6000:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Picks: {sum(isinstance(v, list) for v in N.values())} partidos con recomendación, {len(mot)} descartados, {sum(x.get('r') in (0, 1) for x in H)} terminados")


DIA, PRECIOS = RAIZ / "docs" / "datos" / "picks_dia.json", RAIZ / "docs" / "datos" / "precios.json"


def picks_del_dia(N, ahora):
    """Cinco picks al día (uno por partido, dos como mucho de cada tipo, mejor de 9 a 24 h). Se fijan la noche anterior a partir de las 22.
    Es por comodidad: en la prueba con 2026 (346 días, 1.709 picks) acertaron el 57% y perdieron un 4,3%, lo mismo que cualquier otro pick."""
    loc, L = ahora.astimezone(MADRID), _lee(DIA, [])
    L = [d for d in L if d.get("fija") or d["d"] >= loc.date().isoformat()]
    dia_de = lambda y: datetime.fromisoformat(y["ini"]).astimezone(MADRID)
    for dia in (loc.date(), loc.date() + timedelta(days=1)):
        k = dia.isoformat()
        if any(d["d"] == k and d.get("fija") for d in L):
            continue
        L, S, c = [d for d in L if d["d"] != k], [], {}
        for y in sorted((y for v in N.values() if isinstance(v, list) for y in v if dia_de(y).date() == dia and dia_de(y) > ahora), key=lambda y: (dia_de(y).hour < 9, -y["e"])):
            if len(S) < 5 and c.get(y["fam"], 0) < 2 and all(z["mid"] != y["mid"] for z in S):
                S.append(y)
                c[y["fam"]] = c.get(y["fam"], 0) + 1
        if S:
            L.append({"d": k, "fija": int(dia == loc.date() or loc.hour >= 22), "L": sorted(S, key=lambda y: y["ini"])})
    falta = {y["mid"] for d in L for y in d["L"] if "r" not in y}
    if falta:
        R = {}
        for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
            with open(p, newline="", encoding="utf-8") as fh:
                R.update({r["match_id"]: r for r in csv.DictReader(fh) if r["match_id"] in falta})
        for d in L:
            for y in d["L"]:
                if "r" not in y and y["mid"] in R:
                    y["r"], y["m"] = acierta(y, R[y["mid"]]), R[y["mid"]]["resultado"]
    L.sort(key=lambda d: d["d"])
    DIA.write_text(json.dumps(L[-400:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Picks del día:", "; ".join(f"{d['d']}: {len(d['L'])}" for d in L[-2:]) or "ninguno")


# las casas pagan de menos a los que tienen pocas opciones: (a, b) para pasar de la media de las casas a la frecuencia real (2026)
NEUTRO = {"g": (0, 1.235), "s": (0, 1.171), "h": (0, 1.188), "o25": (.108, 1.288), "u25": (-.108, 1.288), "to": (-.031, 1.132), "tu": (.031, 1.132)}


def prudente(k, q):
    """Probabilidad para comprobar una cuota: la menor entre la de las casas sin margen y la corregida. Mejor quedarse corto que dar por buena una mala."""
    if not q or not 0 < q < 1:
        return None
    a, b = NEUTRO.get(k) or NEUTRO[k[0]]
    return round(min(q, 1 / (1 + math.exp(-(a + b * math.log(q / (1 - q)))))), 4)


def precios(filas, casas, ahora=None):
    """Para «¿Merece la pena esta cuota?»: probabilidad y mejor cuota de tus casas de cada apuesta de cada partido.
    {mid: {ini, t, c, s, a, b, o: [[k, línea, prob, casa, cuota]]}}"""
    ahora, M = ahora or datetime.now(timezone.utc), {}
    par = lambda d: [(1 / v[0]) / (1 / v[0] + 1 / v[1]) for v in (d or {}).values() if v and v[0] and v[1]]
    for f in filas:
        mk, r = f.get("mk") or {}, f["r"]
        if mk.get("justa") is None or not r.get("startTime"):
            continue
        ini = datetime.fromisoformat(r["startTime"].replace("Z", "+00:00"))
        if ini < ahora:
            continue
        largo = r.get("tour") == "atp" and any(k in f["torneo"].lower() for k in ("australian open", "french open", "wimbledon", "us open")) and "qualif" not in (r.get("tournamentStage") or "").lower()
        O = []

        def mete(ks, lins, q, cs):
            for l in (0, 1):
                cu = {casas[c]: v[l] for c, v in (cs or {}).items() if c in casas and v and v[l]}
                m = max(cu, key=cu.get) if cu else None
                O.append([ks[l], lins[l], prudente(ks[l], q if l == 0 else 1 - q), m, cu.get(m)])
        mete(("g0", "g1"), (None, None), mk["justa"], mk.get("casas"))
        for ks, d in ((("s0", "s1"), mk.get("set1")), (("o25", "u25"), None if largo else mk.get("sets25"))):
            v = par(d)
            if len(v) >= 2:
                mete(ks, (None, None), sum(v) / len(v), d)
        for ln, q, cs in (mk.get("alt") or {}).get("h", []):
            mete(("h0", "h1"), (ln, -ln), q, cs)
        for ln, q, cs in (mk.get("alt") or {}).get("t", []):
            mete(("to", "tu"), (ln, ln), q, cs)
        M[r["matchId"]] = {"ini": ini.isoformat(), "hora": f["hora"], "t": f["torneo"], "c": f["circ"], "s": f.get("sup_txt") or f["sup"],
                           "a": [(r.get("player1") or {}).get("playerId"), f["A"]["nombre"]], "b": [(r.get("player2") or {}).get("playerId"), f["B"]["nombre"]], "o": O}
    PRECIOS.write_text(json.dumps({"hecho": ahora.isoformat(timespec="minutes"), "M": M}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Precios para comprobar cuotas: {len(M)} partidos")


def cuenta_telegram():
    """Un mensaje cuando se decide cada fun (se llama en cada cálculo diario, fuera de las horas de silencio)."""
    import silencio
    from telegram import manda_seguro
    L, hoy = leer(), datetime.now(MADRID).date()
    if silencio.callado():
        return
    for d in L:
        if d.get("res") is None or d.get("av") or not d.get("fija"):
            continue
        if (hoy - datetime.fromisoformat(d["d"]).date()).days <= 3:
            fin = f"✅ Ganada: con 1 € se llevaba {nf(d['res'] + 1, 2)} €" if d["res"] > 0 else "❌ No ha salido" if d["res"] < 0 else "➖ Nula: se devuelve lo apostado"
            if not manda_seguro(f"🎉 Fun del {int(d['d'][8:])}/{int(d['d'][5:7])}, a {nf(d['cuota'], 2)}\n{fin}\n\n" + "\n".join(
                    {1: "✅", 0: "❌", -1: "➖", None: "⏳"}[x.get("r")] + f" {x['lab']}" + (f" ({x['a'][1]} vs {x['b'][1]}" + (f", {x['m']}" if x.get("m") else "") + ")") for x in d["legs"])
                    + ("\n\nEs la que propuso la app. Si cambiaste alguna, mira la tuya en Apuestas." if d["res"] else "") + f"\n{WEB}fun.html"):
                continue
            print("Fun del día: resultado enviado", d["d"])
        d["av"] = 1
    RUTA.write_text(json.dumps(L, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    cuenta_telegram()
