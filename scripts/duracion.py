"""¿Cuánto dura una cuota después del aviso? En cada mirada del vigía se comprueba si la casa del aviso sigue pagando la mínima.
datos/duracion.json guarda cada aviso; docs/datos/duracion.json, el resumen por casa que enseña la página de Avisos.
Como se mira cada cierto tiempo, se sabe entre qué dos momentos bajó, no el minuto exacto."""
import json
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA, RES = RAIZ / "datos" / "duracion.json", RAIZ / "docs" / "datos" / "duracion.json"
T = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def actualizar(crudo, precios, nombres, ahora):
    """crudo: avisos; precios: {matchId: {casa: [c1, c2]}} de esta mirada; nombres: {matchId: (n1, n2)}"""
    D, t = leer(), ahora.isoformat()
    for a in crudo:
        if a["id"] in D or not (a.get("val") and a.get("casa") and a.get("min") and a.get("mid") in nombres and a.get("jug") in nombres[a["mid"]]):
            continue
        l = nombres[a["mid"]].index(a["jug"])
        c = (precios.get(a["mid"]) or {}).get(a["casa"])
        if c and c[l] >= a["min"]:   # empieza a contar cuando la vemos viva
            D[a["id"]] = {"casa": a["casa"], "mid": a["mid"], "l": l, "min": a["min"], "ini": a["inicio"], "t0": t, "ok": t, "fin": None, "c0": c[l]}
    # Winamax se sigue aparte aunque el aviso saliera por otra casa: "-w" = llegó a la mínima en algún momento
    for a in crudo:
        k, w = a["id"] + "-w", (precios.get(a.get("mid")) or {}).get("Winamax")
        if k in D or not w or a.get("casa") == "Winamax" or not (a.get("val") and a.get("min") and a.get("mid") in nombres and a.get("jug") in nombres[a["mid"]]):
            continue
        l = nombres[a["mid"]].index(a["jug"])
        if w[l] >= a["min"]:
            D[k] = {"casa": "Winamax", "mid": a["mid"], "l": l, "min": a["min"], "ini": a["inicio"], "t0": t, "ok": t, "fin": None, "c0": w[l]}
    for d in D.values():
        if d["fin"]:
            continue
        if T(d["ini"]) <= ahora:
            d["fin"] = "inicio"   # aguantó hasta la última vez que la vimos
            continue
        c = (precios.get(d["mid"]) or {}).get(d["casa"])
        if c:
            if c[d["l"]] >= d["min"]:
                d["ok"] = t
            else:
                d["fin"] = t
    D = dict(sorted(D.items(), key=lambda kv: kv[1]["t0"])[-600:])
    RUTA.write_text(json.dumps(D, separators=(",", ":")), encoding="utf-8")
    RES.parent.mkdir(parents=True, exist_ok=True)
    RES.write_text(json.dumps(resumen(D), ensure_ascii=False), encoding="utf-8")


def resumen(D):
    """Por casa: de cuántos avisos seguía la cuota a los 15 min, 1 h y 3 h. Los que no se pueden saber no cuentan."""
    out = {}
    for k, d in D.items():
        vivo = (T(d["ok"]) - T(d["t0"])).total_seconds() / 60
        muere = (T(d["fin"]) - T(d["t0"])).total_seconds() / 60 if d["fin"] and d["fin"] != "inicio" else None
        for casa in (d["casa"],) if k.endswith("-w") else (d["casa"], "Todas"):
            o = out.setdefault(casa, {"casa": casa, "n": 0, "15": [0, 0], "60": [0, 0], "180": [0, 0]})
            o["n"] += 1
            for m in (15, 60, 180):
                if vivo >= m:
                    o[str(m)][0] += 1; o[str(m)][1] += 1
                elif muere is not None and muere <= m:
                    o[str(m)][1] += 1
    return sorted(out.values(), key=lambda o: (o["casa"] != "Todas", -o["n"]))
