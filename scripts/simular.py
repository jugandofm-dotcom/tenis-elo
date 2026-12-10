"""Simula apuestas al ganador con las cuotas reales (media y mejor; apertura y cierre) de los partidos pasados.

Para cada partido y cada jugador: prob. del modelo p, prob. del mercado q (cuota de cierre media sin margen).
Se mezclan: pm = a·p + (1−a)·q   (a = peso del modelo; filtro de mercado).
Se apuesta 1 unidad si pm·cuota − 1 ≥ valor mínimo y |p − q| ≤ 0,15.
Uso: python scripts/simular.py
"""
import csv, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import elo

DESDE = os.environ.get("DESDE", "2026-01-01")
VMIN = {"atp": .03, "challenger-men": .05, "wta": .04, "challenger-women": .05}


def f(x):
    try:
        v = float(x); return v if v > 1 else None
    except (TypeError, ValueError):
        return None


def simular(pred, a, cuota="cierre", maxdif=.15, tours=None):
    res = {"n": 0, "gan": 0.0, "acier": 0}
    for p in pred:
        if p["fecha"] < DESDE or p["estado"] != "completo" or (tours and p["tour"] not in tours):
            continue
        cg, cp = f(p["cuota_cierre_ganador"]), f(p["cuota_cierre_perdedor"])
        if not cg or not cp:
            continue
        q = (1 / cg) / (1 / cg + 1 / cp)       # mercado (sin margen) para el ganador real
        pg = float(p["prob_ganador"])
        if cuota == "cierre":
            og, op = cg, cp
        elif cuota == "mejor":
            og, op = f(p["mejor_cuota_ganador"]), f(p["mejor_cuota_perdedor"])
        else:
            og, op = f(p["cuota_apertura_ganador"]), f(p["cuota_apertura_perdedor"])
        if not og or not op:
            continue
        for prob_m, prob_q, o, gana in ((pg, q, og, True), (1 - pg, 1 - q, op, False)):
            if abs(prob_m - prob_q) > maxdif:
                continue
            pm = a * prob_m + (1 - a) * prob_q
            if pm * o - 1 >= VMIN[p["tour"]]:
                res["n"] += 1
                res["gan"] += (o - 1) if gana else -1
                res["acier"] += gana
    res["roi"] = res["gan"] / res["n"] if res["n"] else 0
    return res


def main():
    _, pred = elo.calcular(elo.leer_partidos())
    print(f"Apuestas simuladas desde {DESDE} (1 unidad por apuesta, solo mercado de ganador)\n")
    for cuota in ("apertura", "cierre", "mejor"):
        for a in (1.0, 0.5, 0.3):
            r = simular(pred, a, cuota)
            print(f"cuota {cuota:8s} peso modelo {a:.0%}: {r['n']:5d} apuestas, aciertos {r['acier'] / max(1, r['n']):.1%}, "
                  f"beneficio {r['gan']:+.1f} u, rentabilidad {r['roi']:+.1%}")
        print()
    for nombre, t in (("ATP", {"atp"}), ("Challenger", {"challenger-men"}), ("WTA", {"wta"}), ("WTA 125", {"challenger-women"})):
        for cuota in ("apertura", "mejor"):
            r = simular(pred, 0.5, cuota, tours=t)
            print(f"{nombre:10s} {cuota:8s} 50%: {r['n']:5d} apuestas, rentabilidad {r['roi']:+.1%}")


if __name__ == "__main__":
    main()
