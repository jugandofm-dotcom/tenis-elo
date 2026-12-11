"""Calibra el total de juegos: prueba desplazamientos del % de puntos ganados al saque de ambos jugadores
(en puntos) y mide, en la línea principal del mercado de 2026, la P(más) media del modelo frente a la real.
Uso: MUESTRA=5 OFFSETS="0,-1,-2,-3" python scripts/calibrar_juegos.py
"""
import math, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest_juegos as BT, elo, modelo, saque_resto as SR

MUESTRA = int(os.environ.get("MUESTRA", "5"))
OFFS = [float(x) for x in os.environ.get("OFFSETS", "0,-1,-2,-3").split(",")]


def main():
    filas = elo.leer_partidos(); _, pred = elo.calcular(filas)
    pre = {p["match_id"]: p for p in pred}; info = {f["match_id"]: f for f in filas}
    todos = SR.leer(); snaps = {}
    for mes in range(1, 13):
        snaps[mes], _ = SR.calcular([p for p in todos if p["fecha"] < f"2026-{mes:02d}-01"])
    _, tor25 = SR.calcular([p for p in todos if p["fecha"] < "2026-01-01"])
    vel = {(t["torneo"], t["sexo"]): t["velocidad_puntos"] for t in tor25 if t["año"] == "2025"}
    C = BT.cargar_cuotas()
    casos = []
    for i, (mid, rows) in enumerate(C.items()):
        if i % MUESTRA:
            continue
        fi, pr = info.get(mid), pre.get(mid)
        if not fi or not pr or fi["estado"] != "completo" or fi["fecha"] < "2026-01-01":
            continue
        lista = BT.pares(rows).get("OVER_UNDER")
        if not lista:
            continue
        cand = [(abs(BT.f(a["media_cierre"]) - BT.f(b["media_cierre"])), ln, BT.justa(BT.f(a["media_apertura"]), BT.f(b["media_apertura"])))
                for ln, a, b in lista if BT.f(a["media_cierre"]) and BT.f(b["media_cierre"])]
        if not cand:
            continue
        _, ln, qap = min(cand)
        if not qap:
            continue
        p1 = rows[0]["ganador"] == "player1"
        id1, id2 = (fi["ganador_id"], fi["perdedor_id"]) if p1 else (fi["perdedor_id"], fi["ganador_id"])
        e1, e2 = (pr["vm_ganador"], pr["vm_perdedor"]) if p1 else (pr["vm_perdedor"], pr["vm_ganador"])
        tour, sx = fi["tour"], BT.SEXO[fi["tour"]]
        circ, supc = BT.CIRC[tour], BT.SUPC.get(fi["superficie"], "hard")
        if fi.get("indoor") == "True" and supc == "hard":
            supc = "indoor"
        supn = BT.SUPN.get(fi["superficie"], "dura")
        A, B = {"elo": e1, "elo_sup": e1}, {"elo": e2, "elo_sup": e2}
        snap = snaps[int(fi["fecha"][5:7])].get(sx)
        if snap:
            ms = snap["media_sup"].get(supn, snap["media"]) * 100; base = modelo.AVG[circ][supc] * 100
            for d, pid in ((A, id1), (B, id2)):
                v = snap["jugadores"].get(pid)
                if v:
                    d["spw"] = base + (v[f"saque_{supn}"] * 100 - ms); d["rpw"] = (100 - base) + (v[f"resto_{supn}"] * 100 - (100 - ms))
        total = int(fi["juegos_ganador"]) + int(fi["juegos_perdedor"])
        if total == ln:
            continue
        m = {"circuito": circ, "superficie": {"hard": "dura", "clay": "tierra", "grass": "hierba", "indoor": "cubierta"}[supc],
             "grand_slam": any(s in fi["torneo"].lower() for s in BT.SLAMS), "next_gen": "next gen" in fi["torneo"].lower(),
             "A": A, "B": B, "peso_elo": 85, "peso_elo_sup": 100}
        casos.append((m, vel.get((fi["torneo"], sx)), ln, total > ln, tour, qap))
    print(len(casos), "partidos de muestra", flush=True)
    for off in OFFS:
        s = n = ll = 0.0; real = 0; por = {}
        mez = {w: 0.0 for w in (0, .1, .2, .3, .5, 1)}
        for m, v, ln, over, tour, qap in casos:
            m2 = dict(m, velocidad_torneo=(v or 0.0)); m2["sigma_dia"] = off
            try:
                r = modelo.modelo(m2)
            except Exception:
                continue
            p = sum(x for k, x in r["tot"].items() if k > ln)
            s += p; n += 1; real += over; ll += -math.log(max(1e-6, p if over else 1 - p))
            for w in mez:
                pb = w * p + (1 - w) * qap
                mez[w] += -math.log(max(1e-6, pb if over else 1 - pb))
            t = por.setdefault(tour, [0, 0.0, 0]); t[0] += 1; t[1] += p; t[2] += over
        print(f"sigma {off:.3f}: P(más) modelo {s / n:.1%} | real {real / n:.1%} | logloss {ll / n:.4f} | "
              + " ".join(f"{k}: {v[1] / v[0]:.0%} vs {v[2] / v[0]:.0%}" for k, v in por.items()), flush=True)
        print("  logloss mezcla (peso del modelo -> logloss; mercado = apertura):", {w: round(x / n, 4) for w, x in mez.items()}, flush=True)


if __name__ == "__main__":
    main()
