"""Backtest de la chuleta: ¿los ajustes (forma, físico, H2H) añaden algo al mercado?

Reconstruye, para cada partido de 2026 con cuotas, la ficha de cada jugador tal como estaba el día anterior
(solo partidos previos), aplica analisis.analizar con la valoración de mercado previa al partido como base,
y compara contra la probabilidad del mercado (cuotas medias de cierre sin margen).
Uso: python3 scripts/backtest_ajustes.py
"""
import glob, json, math, sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import analisis as AN
import elo

RAIZ = Path(__file__).resolve().parent.parent


def cargar_fichas():
    F = {}
    for fn in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
        if fn.endswith("indice.json"):
            continue
        f = json.load(open(fn, encoding="utf-8"))
        F[f["id"]] = f
    return F


def recorte(f, fecha):
    """Ficha como estaba antes de `fecha`."""
    g = dict(f)
    g["partidos"] = [p for p in f["partidos"] if p[0] < fecha]
    g["mto"] = [m for m in (f.get("mto") or []) if m[0] < fecha]
    g["elo_hist"] = [h for h in (f.get("elo_hist") or []) if h[0] < fecha]
    g["partidos_elo"] = len(g["partidos"])
    g["provisional"] = len(g["partidos"]) < 15
    return g


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    F = cargar_fichas()
    filas = elo.leer_partidos()
    _, pred = elo.calcular(filas)
    sup_de = {r["match_id"]: r["superficie"] for r in filas}
    out = []
    for r in pred:
        if r["fecha"] < "2026-01-15" or r["estado"] != "completo":
            continue
        og, op = num(r["cuota_cierre_ganador"]), num(r["cuota_cierre_perdedor"])
        if not og or not op:
            continue
        fg, fp = F.get(r["ganador_id"]), F.get(r["perdedor_id"])
        if not fg or not fp:
            continue
        hoy = date.fromisoformat(r["fecha"])
        a, b = recorte(fg, r["fecha"]), recorte(fp, r["fecha"])
        if len(a["partidos"]) < 5 or len(b["partidos"]) < 5:
            continue
        sup = r["superficie"]
        an = AN.analizar(r["ganador_id"], r["perdedor_id"], sup, None, None, hoy=hoy, base=r["prob_vm_ganador"], f1=a, f2=b)
        if not an:
            continue
        comp = defaultdict(float)
        for x, t in an["ajustes"]:
            k = "forma" if t.startswith("forma") else "fisico" if t.startswith("estado") else "h2h" if t.startswith("cara") else "otro"
            comp[k] += x
        qm = (1 / og) / (1 / og + 1 / op)
        out.append(dict(mid=r["match_id"], fecha=r["fecha"], tour=r["tour"], base=r["prob_vm_ganador"], final=an["final"], total=an["total"],
                        mk=qm, og=og, op=op, ao=num(r["cuota_apertura_ganador"]), ap=num(r["cuota_apertura_perdedor"]),
                        bo=num(r["mejor_cuota_ganador"]), bp=num(r["mejor_cuota_perdedor"]), **{f"c_{k}": v for k, v in comp.items()}))
    json.dump(out, open("/tmp/bt.json", "w"))
    print("partidos:", len(out))


if __name__ == "__main__":
    main()
