"""📈 Hacia dónde va el mercado, al minuto. Lo llama rastreo.py en cada vuelta con las cuotas de Pinnacle.

En 138 partidos de diciembre de 2026 (analisis/minuto.py): cuando Pinnacle se mueve 4 puntos o más en una hora, después NO sigue moviéndose
de media (-0,4 ±0,4 pts): solo vale coger la cuota vieja. Winamax aún pagaba la justa el 39% de las veces al minuto y el 22% a los cinco.
Aviso directo a Telegram desde AVISA puntos; en la web se ven desde APUNTA."""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from combinar import WEB as SITIO

RAIZ = Path(__file__).resolve().parent.parent
WEB, COPIA = RAIZ / "docs" / "datos" / "mercado.json", RAIZ / "datos" / "pinn_hist.json"
VENTANA, AVISA, APUNTA, MAX_DIA, AVISA2 = 3600, 4.0, 2.0, 25, 6.0
MADRID = timezone(timedelta(hours=1))
nf = lambda x: f"{x:.2f}".replace(".", ",")


def cargar(M):
    """Al empezar una pasada nueva, recupera la última hora de la anterior."""
    if "h" in M:
        return
    try:
        c = json.loads(COPIA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = {}
    M["h"], M["ref"], M["mov"], M["dia"] = c.get("h", {}), c.get("ref", {}), c.get("mov", []), c.get("dia", ["", 0])


def guardar(M, estado):
    """En una carpeta aparte: el vigía la copia al repositorio cuando guarda."""
    a, b = estado / "datos" / COPIA.name, estado / "docs" / "datos" / WEB.name
    a.parent.mkdir(parents=True, exist_ok=True)
    b.parent.mkdir(parents=True, exist_ok=True)
    a.write_text(json.dumps({k: M[k] for k in ("h", "ref", "mov", "dia")}, separators=(",", ":")), encoding="utf-8")
    b.write_text(json.dumps(M["mov"], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _cambio(h, ref, ts, p, g):
    """(lado, puntos, punto de partida) del mayor cambio dentro de la ventana, o None."""
    desde = max(ts - VENTANA, ref)
    ant = [x for x in h if x[0] <= desde][-1:] + [x for x in h if x[0] > desde]
    if not ant:
        return None
    lo, hi = min(ant, key=lambda x: x[1]), max(ant, key=lambda x: x[1])
    l, d, o = (0, p - lo[1], lo) if p - lo[1] >= hi[1] - p else (1, hi[1] - p, hi)
    return l, round(d * 100, 1), o


def mirar(M, pins, cerca, ts, torneos, manda):
    """Apunta la cuota de cada partido y avisa de los que se mueven. Devuelve cuántos movimientos nuevos hay."""
    cargar(M)
    dia = datetime.fromtimestamp(ts, MADRID).strftime("%Y-%m-%d")
    if M["dia"][0] != dia:
        M["dia"] = [dia, 0]
    n = 0
    for m, g in pins.items():
        if m not in cerca:
            continue
        p = (1 / g[0]) / (1 / g[0] + 1 / g[1])
        h = M["h"].setdefault(m, [])
        c = _cambio(h, M["ref"].get(m, 0), ts, p, g)
        if not h or h[-1][1] != round(p, 4):
            h.append([round(ts), round(p, 4), g[0], g[1]])
        h[:] = [x for x in h if x[0] <= ts - VENTANA][-1:] + [x for x in h if x[0] > ts - VENTANA]
        if not c or c[1] < APUNTA:
            continue
        l, pts, o = c
        pj = p if l == 0 else 1 - p
        if not 1.2 <= g[l] <= 5:
            continue
        ini, a, b = cerca[m][:3]
        x = {"mid": m, "l": l, "jug": (a, b)[l], "vs": f"{a} vs {b}", "tor": (torneos.get(m) or {}).get("tor"), "i": (torneos.get(m) or {}).get("i"), "ini": ini, "t": round(ts), "de": o[2 + l], "a": g[l], "pts": pts,
             "min": max(1, round((ts - o[0]) / 60)), "justa": math.ceil(100 / pj) / 100}
        ult = next((y for y in reversed(M["mov"]) if y["mid"] == m), None)
        grande = pts >= (AVISA if M["dia"][1] < MAX_DIA else AVISA2)
        # el mismo movimiento que sigue creciendo actualiza su línea; si ya se avisó, no se repite hasta otros AVISA puntos
        if ult and ult["l"] == l and not ult.get("av") and ts - ult["t"] <= VENTANA:
            if pts <= ult["pts"] and not grande:
                continue
            M["mov"].remove(ult)
        elif not grande and ult and ult["l"] == l and ts - ult["t"] <= VENTANA:
            continue
        if grande:
            x["av"], M["ref"][m] = 1, ts
            M["h"][m] = [[round(ts), round(p, 4), g[0], g[1]]]
            M["dia"][1] += 1
            i = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
            manda(f"📈 MERCADO · va hacia {x['jug']}\n\nPinnacle: {nf(x['de'])} → {nf(x['a'])} en {x['min']} min\nSolo vale a {nf(x['justa'])} o más: míralo ya\n\n"
                  + (f"{x['tor']}\n" if x["tor"] else "") + f"{x['vs']}\n{i:%d/%m %H:%M}\n\nVer el partido: {SITIO}index.html#m{m}")
        M["mov"].append(x)
        n += 1
    M["mov"] = [x for x in M["mov"] if ts - x["t"] < 86400][-150:]
    M["h"] = {m: v for m, v in M["h"].items() if m in cerca}
    M["ref"] = {m: v for m, v in M["ref"].items() if m in cerca}
    return n
