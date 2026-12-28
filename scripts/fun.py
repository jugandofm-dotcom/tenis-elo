"""Fun del día: una combinada pequeña (cuota total de 3 a 4,6) para seguir los partidos con emoción. NO es una apuesta de valor.

Cómo elige: 3 a 5 favoritos a 1,15-1,55 en una de tus casas que rinden por encima de lo que esperaban las casas en sus últimos 10 partidos,
a los que la cuota no les está subiendo y sin problemas físicos recientes; de todas las combinaciones, la de mejor precio y forma. Probada con
2025 y 2026 a la cuota media de cierre (647 días, cuota 3,6): acierta el 26%, lo mismo que predice, y pierde un 6-7% de lo apostado. Peor racha, 18 días.
Una por día. Se fija la noche anterior a partir de las 22 (o en cuanto haya partidos ese día) y ya no cambia.
Salida: docs/datos/fun.json, con todas las que ha propuesto y cómo acabaron."""
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "docs" / "datos" / "fun.json"
MADRID = ZoneInfo("Europe/Madrid")
CMIN, CMAX, TMIN, TMAX, PATAS = 1.15, 1.55, 3.0, 4.6, 5
CAL = 1.17   # los favoritos ganan algo más de lo que dice la cuota sin margen (se ajusta con el histórico)


def real(q):
    """Probabilidad de verdad de un favorito: la de las casas sin margen, corregida con 2025 y 2026."""
    return 1 / (1 + ((1 - q) / q) ** CAL)


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def candidatos(filas, casas, ficha, movido, ahora):
    """Un favorito por partido, con sus cuotas y los datos que lo respaldan."""
    out = []
    for f in filas:
        mk, r = f.get("mk") or {}, f["r"]
        q, ini = mk.get("justa"), r.get("startTime")
        if q is None or not ini:
            continue
        ini = datetime.fromisoformat(ini.replace("Z", "+00:00"))
        if ini < ahora + timedelta(minutes=45):
            continue
        l = 0 if q >= .5 else 1
        q = q if l == 0 else 1 - q
        P = [((r.get(k) or {}).get("playerId"), f[z]["nombre"]) for k, z in (("player1", "A"), ("player2", "B"))]
        yo, riv = P[l], P[1 - l]
        F = ficha(yo[0]) if yo[0] else None
        if not F or not riv[0]:
            continue
        mv = movido(mk) * (1 if l == 0 else -1)
        ps = [p for p in F["partidos"] if p[12] != "walkover"]
        u = [p for p in ps if p[14] is not None][:10]
        if len(u) < 6 or mv < -1:
            continue
        g, esp = sum(p[10] for p in u), sum(p[14] for p in u) / 100
        hace = lambda x: (ahora.date() - datetime.fromisoformat(x).date()).days
        if g <= esp or any(hace(m[0]) <= 14 for m in F.get("mto") or []) or any(p[12] == "retirada" and not p[10] and hace(p[0]) <= 21 for p in ps[:3]):
            continue
        sup = f.get("sup_txt") or f["sup"]
        cru = {"dura": "hard", "cubierta": "hard", "tierra": "clay", "hierba": "grass"}.get(sup, "")
        S = [p for p in ps if hace(p[0]) <= 365 and cru and cru in str(p[3]).lower()]
        cu = {casas[k]: v[l] for k, v in (mk.get("casas") or {}).items() if k in casas and v and v[0] and v[1]}
        por = [f"Ha ganado {g} de sus últimos {len(u)}; las casas esperaban " + f"{esp:.1f}".replace(".", ",")]
        if len(S) >= 5:
            por.append(f"{sum(p[10] for p in S)}-{sum(not p[10] for p in S)} en {'dura' if sup == 'cubierta' else sup} en el último año")
        if mv >= 1:
            por.append("Está entrando dinero a su favor")
        out.append({"mid": r.get("matchId"), "ini": ini.isoformat(), "hora": f["hora"], "t": f["torneo"], "c": f["circ"], "s": sup, "a": list(yo), "b": list(riv),
                    "jid": yo[0], "q": round(real(q), 4), "v": (g - esp) / len(u), "cu": cu, "por": por})
    return out


def monta(C):
    """La combinada: primero los que se juegan de 9 a 24 h (para poder verlos), por forma; todas en la misma casa."""
    despierto = lambda x: 9 <= datetime.fromisoformat(x["ini"]).astimezone(MADRID).hour
    op = []
    for casa in sorted({c for x in C for c in x["cu"]}):
        nota = lambda x: math.log(x["q"] * x["cu"][casa]) + .15 * x["v"]   # precio y forma
        L = sorted((x for x in C if CMIN <= x["cu"].get(casa, 0) <= CMAX), key=lambda x: (not despierto(x), -nota(x)))[:12]
        for n in range(3, PATAS + 1):
            for S in combinations(L, n):
                o = math.prod(x["cu"][casa] for x in S)
                if TMIN <= o <= TMAX and len({x["jid"] for x in S}) == n:
                    op.append((sum(map(despierto, S)) / n >= .75, sum(map(nota, S)) + (.02 if casa == "Winamax" else 0), casa, S))
    if not op:
        return None
    _, _, casa, S = max(op, key=lambda z: z[:2])
    tot = {}
    for c in set.intersection(*(set(x["cu"]) for x in S)):
        t = 1
        for x in S:
            t *= x["cu"][c]
        tot[c] = round(t, 2)
    mejor = max(tot, key=tot.get)   # para esas mismas selecciones, la casa que más paga (Winamax si se queda a menos de un 2%)
    casa = "Winamax" if tot.get("Winamax", 0) >= .98 * tot[mejor] else mejor
    q = 1
    for x in S:
        q *= x["q"]
    S = sorted(S, key=lambda x: x["ini"])
    return {"casa": casa, "cuota": tot[casa], "otras": dict(sorted(((c, t) for c, t in tot.items() if c != casa), key=lambda z: -z[1])), "q": round(q, 4),
            "ini": S[0]["ini"], "legs": [{**{k: v for k, v in x.items() if k not in ("cu", "v")}, "cuota": x["cu"][casa]} for x in S]}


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
            if r and "r" not in x:   # 1 acierta, 0 falla, -1 nula (no se jugó o hubo retirada: cada casa tiene su norma)
                x["r"] = (int(r["ganador_id"] == x["jid"]) if r["estado"] == "completo" else -1)
                x["m"] = r["resultado"]
        R = [x.get("r") for x in d["legs"]]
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
