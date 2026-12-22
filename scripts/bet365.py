"""bet365 España contra Pinnacle. En 118 partidos de diciembre de 2026 (analisis/seguir.py), cuando Pinnacle se movió 1,5 puntos o más,
Winamax tardó unos 4 minutos en seguirla y bet365 casi 2 horas; 1 de cada 4 veces bet365 aún pagaba más de lo que valía.
Muestra pequeña (14-20 partidos con valor): es una regla a prueba.

foto(): lee bet365.es de los 5 torneos con más partidos cerca (1 consulta de OddsPapi, 4 veces al día como mucho).
busca(): compara esa foto con la Pinnacle de ahora mismo (PinnFeed, gratis). Cada hallazgo se confirma antes de avisar (confirma.py)."""
import calendar
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confirma as CF  # noqa: E402
import oddspapi as OP  # noqa: E402

RUTA = Path(__file__).resolve().parent.parent / "datos" / "bet365.json"
MAX_DIA, SEPARA_H, CADUCA_H, SALTO = 4, 2.5, 4, 1.5


def ritmo(ahora):
    """¿Quedan consultas de OddsPapi para este ritmo del mes? (deja margen para confirmar avisos)"""
    dm = calendar.monthrange(ahora.year, ahora.month)[1]
    return OP._uso()["n"] <= OP.LIMITE * (ahora.day / dm) + 6


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def toca(cerca, ahora):
    """¿Toca leer bet365? (4 veces al día como mucho, separadas 2,5 h y si quedan consultas)"""
    B, C = leer(), CF.leer()
    ult = max(filter(None, (B.get("t"), C.get("bt"))), default=None)
    if len(cerca) < 3 or (ult and ahora - CF.T(ult) < timedelta(hours=SEPARA_H)):
        return False
    return (C.get("b", 0) if C.get("dia") == ahora.date().isoformat() else 0) < MAX_DIA and ritmo(ahora)


def foto(cerca, pins, ahora):
    """Lee bet365 y guarda también cómo está Pinnacle en ese momento."""
    if not toca(cerca, ahora):
        return False
    C = CF.leer()
    dia = ahora.date().isoformat()
    if C.get("dia") != dia:
        C = CF.nuevo(C, ahora)
    try:
        CF._partido(C, next((m for m in cerca if m not in C["fx"]), next(iter(cerca))), None, ahora)
        n = {}
        for m in cerca:
            if m in C["fx"]:
                n[C["fx"][m][3]] = n.get(C["fx"][m][3], 0) + 1
        if not n:
            return False
        res = OP._get("odds-by-tournaments", bookmaker="bet365.es", tournamentIds=",".join(map(str, sorted(n, key=lambda k: -n[k])[:5])))
        C["b"], C["bt"] = C.get("b", 0) + 1, ahora.isoformat()
        por = {v[0]: m for m, v in C["fx"].items()}
        p = {}
        for f in res if isinstance(res, list) else []:
            m, b = por.get(f.get("fixtureId")), (f.get("bookmakerOdds") or {}).get("bet365.es") or {}
            if m not in cerca or b.get("suspended"):
                continue
            g, orden = OP._leer(b).get("g"), OP._orden({"participant1Name": C["fx"][m][1], "participant2Name": C["fx"][m][2]}, *cerca[m][1:3])
            if g and orden is not None and min(g) > 1:
                p[m] = g if orden else [g[1], g[0]]
        q = lambda g: round((1 / g[0]) / (1 / g[0] + 1 / g[1]), 4)
        B = {"t": ahora.isoformat(), "p": p, "pin": {m: q(pins[m]) for m in p if m in pins}}
        RUTA.write_text(json.dumps(B), encoding="utf-8")
        print(f"bet365: {len(p)} partidos de {len(cerca)}")
        return True
    finally:
        CF.RUTA.write_text(json.dumps(C, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def busca(pins, ahora, ya):
    """[{mid, lado, pts, p, cuota}]: Pinnacle se ha movido desde la foto y bet365 paga un 1% más, o paga un 3% más sin movimiento."""
    B = leer()
    if not B.get("t") or ahora - CF.T(B["t"]) > timedelta(hours=CADUCA_H):
        return []
    out = []
    for m, g in pins.items():
        c = (B.get("p") or {}).get(m)
        if not c:
            continue
        p = (1 / g[0]) / (1 / g[0] + 1 / g[1])
        p0 = (B.get("pin") or {}).get(m, p)
        for l in (0, 1):
            pl, d = (p, p - p0) if l == 0 else (1 - p, p0 - p)
            if 1.3 <= c[l] <= 4 and c[l] * pl >= (1.01 if d * 100 >= SALTO else 1.03) and f"{m}-{l}" not in ya:
                ya.append(f"{m}-{l}")
                out.append({"mid": m, "lado": l, "pts": round(max(0, d * 100), 1), "p": round(pl, 4), "min": round((ahora - CF.T(B["t"])).total_seconds() / 60), "c": c, "g": g})
    return out


if __name__ == "__main__":   # lo lanza el vigía cuando el rastreo pide TOCA foto
    from datetime import timezone
    import vigia as V
    try:
        P = json.loads((Path(os.environ.get("RASTREO_TMP", "/tmp")) / "pins.json").read_text(encoding="utf-8"))["p"]
    except (OSError, ValueError):
        P = {}
    t = datetime.now(timezone.utc)
    foto(V.proximos(t, 16), P, t)
