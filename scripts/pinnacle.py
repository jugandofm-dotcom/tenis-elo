"""Pinnacle dentro del vigía. En diciembre de 2026, cuando Pinnacle se separó 1,5+ pts del resto, el cierre fue hacia ella
21 de 23 veces (55 partidos: muestra pequeña). Es la casa que antes marca hacia dónde va el mercado.

Reparte las consultas gratis de OddsPapi (240 al mes) entre los días que quedan, guardando 6 al día para la foto de las 21:37 y para confirmar avisos (confirma.py).
Cada mirada gasta 1 (los 5 torneos con más partidos cerca) y una más al día para saber qué partidos hay."""
import calendar, json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import oddspapi as OP

RUTA = Path(__file__).resolve().parent.parent / "datos" / "pinnacle_cache.json"
MADRID = timezone(timedelta(hours=1))
RESERVA_DIA, SEPARACION_MIN, HORAS = 6, 75, 5


def _leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except Exception:
        return {}


def presupuesto(hoy, usadas):
    quedan = calendar.monthrange(hoy.year, hoy.month)[1] - hoy.day + 1
    return max(0, (OP.LIMITE - usadas - RESERVA_DIA * quedan) // quedan)


def mirar(cerca, ahora):
    """cerca: {matchId: (inicio, nombre1, nombre2, ...)}. Devuelve {matchId: [cuota1, cuota2]} de Pinnacle, o {} si no toca."""
    if not os.environ.get("ODDSPAPI_KEY"):
        return {}
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    prox = {m: v for m, v in cerca.items() if t(v[0]) <= ahora + timedelta(hours=HORAS)}
    loc = ahora.astimezone(MADRID); dia = loc.date().isoformat()
    c = _leer()
    if c.get("dia") != dia:
        c = {"dia": dia, "gastadas": 0, "ult": c.get("ult"), "fx": {}, "bajado": 0}
        c["tope"] = presupuesto(loc.date(), OP._uso()["n"])
    if len(prox) < 3 or c["gastadas"] >= c["tope"]:
        return {}
    if c.get("ult") and ahora - t(c["ult"]) < timedelta(minutes=SEPARACION_MIN):
        return {}
    try:
        if not any(m in c["fx"] for m in prox) and c["bajado"] < 2:
            fx = OP._get("fixtures", sportId=12, **{"from": (ahora - timedelta(hours=1)).date().isoformat(), "to": (loc.date() + timedelta(days=2)).isoformat()})
            c["gastadas"] += 1; c["bajado"] += 1
            for f in fx if isinstance(fx, list) else []:
                fs = (f.get("externalProviders") or {}).get("flashscoreId")
                if fs in cerca and f.get("hasOdds"):
                    o = OP._orden(f, cerca[fs][1], cerca[fs][2])
                    if o is not None:
                        c["fx"][fs] = [f["fixtureId"], f["tournamentId"], o]
        n = {}
        for m in prox:
            if m in c["fx"]:
                n[c["fx"][m][1]] = n.get(c["fx"][m][1], 0) + 1
        out = {}
        if n:
            top = sorted(n, key=lambda k: -n[k])[:5]
            res = OP._get("odds-by-tournaments", bookmaker="pinnacle", tournamentIds=",".join(map(str, top)))
            c["gastadas"] += 1; c["ult"] = ahora.isoformat()
            por = {v[0]: (m, v[2]) for m, v in c["fx"].items()}
            for f in res if isinstance(res, list) else []:
                m, orden = por.get(f.get("fixtureId"), (None, None))
                g = OP._leer((f.get("bookmakerOdds") or {}).get("pinnacle") or {}).get("g")
                if m in cerca and g and g[0] > 1 and g[1] > 1:
                    out[m] = g if orden else [g[1], g[0]]
        print(f"Pinnacle: {len(out)} partidos · hoy {c['gastadas']} de {c['tope']} consultas")
        return out
    finally:
        RUTA.write_text(json.dumps(c, separators=(",", ":")), encoding="utf-8")
