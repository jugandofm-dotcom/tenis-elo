"""Analiza datos/backtest/juegos.csv: rentabilidad simulada por mercado, momento y exigencia de valor.

Apuesta de 1 unidad cuando: valor esperado >= umbral y |modelo - mercado| <= 15 puntos.
Probabilidad usada: mezcla a·modelo + (1−a)·mercado (a=1: solo modelo).
Periodos: ENE-AGO (ajuste) y SEP-DIC (comprobación a ciegas).
"""
import csv, sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOM = {"OVER_UNDER": "Total juegos", "ASIAN_HANDICAP": "Hándicap juegos", "HOME_AWAY": "Ganador"}


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def cargar():
    return list(csv.DictReader(open(RAIZ / "datos" / "backtest" / "juegos.csv", encoding="utf-8")))


def apuestas(R, mercado, momento, cuota, a, umbral, maxd=.15, filtro=None):
    out = []
    for r in R:
        if r["mercado"] != mercado or (filtro and not filtro(r)):
            continue
        pa, push = fl(r["p_modelo_a"]), fl(r["p_push"])
        q = fl(r[f"q_{momento}_a"])
        if not q:
            continue
        lados = ((pa, q, fl(r[f"{cuota}_{momento}_a"]), r["sale_a"] == "1"),
                 (1 - pa - push, 1 - q, fl(r[f"{cuota}_{momento}_b"]), r["sale_a"] == "0" and r["push"] == "0"))
        for p, qq, o, gana in lados:
            if o <= 1 or abs(p - qq) > maxd:
                continue
            pm = a * p + (1 - a) * qq * (1 - push)
            if pm * o + push - 1 >= umbral:
                res = 0.0 if r["push"] == "1" else (o - 1 if gana else -1.0)
                # CLV: cuota tomada frente a la cuota justa de cierre de ese lado
                qc = fl(r["q_cierre_a"]) if p is lados[0][0] else 1 - fl(r["q_cierre_a"])
                out.append((r["fecha"], res, o * qc - 1 if qc else 0.0, r))
    return out


def resumen(ap):
    n = len(ap)
    if not n:
        return "    0 apuestas"
    g = sum(x[1] for x in ap); clv = sum(x[2] for x in ap) / n
    return f"{n:5d} apuestas | rentab. {g / n:+6.1%} | CLV {clv:+5.1%}"


def main():
    R = cargar()
    print(f"{len(R)} filas\n")
    ini = lambda r: r["fecha"] < "2026-09-01"
    fin = lambda r: r["fecha"] >= "2026-09-01"
    for mercado in ("OVER_UNDER", "ASIAN_HANDICAP", "HOME_AWAY"):
        print(f"=== {NOM[mercado]} ===")
        for momento in ("apertura", "cierre"):
            for cuota in ("media", "tres", "max"):
                for a in (1.0, 0.5, 0.25, 0.0):
                    for u in (0.03, 0.06):
                        a1 = apuestas(R, mercado, momento, cuota, a, u, filtro=ini)
                        a2 = apuestas(R, mercado, momento, cuota, a, u, filtro=fin)
                        print(f" {momento:8s} cuota {cuota:5s} modelo {a:.0%} valor≥{u:.0%} | ENE-AGO {resumen(a1)} || SEP-DIC {resumen(a2)}")
        print()


if __name__ == "__main__":
    main()
