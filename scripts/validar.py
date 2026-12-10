"""Valida el Elo con los partidos pasados: acierto, calibración, log-loss y Brier, comparado con la cuota de cierre.

Solo cuenta partidos desde DESDE (por defecto 2025-07-01), para que el Elo haya tenido tiempo de asentarse.
Uso: python scripts/validar.py            -> informe
     python scripts/validar.py --buscar   -> prueba combinaciones de parámetros del Elo
"""
import math, os, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import elo

DESDE = os.environ.get("DESDE", "2025-07-01")


def prob_mercado(p):
    try:
        a, b = float(p["cuota_cierre_ganador"]), float(p["cuota_cierre_perdedor"])
        return (1 / a) / (1 / a + 1 / b)
    except (ValueError, ZeroDivisionError, KeyError):
        return None


def metricas(pares):
    """pares = [(prob asignada al ganador real)]"""
    n = len(pares)
    if not n:
        return {}
    acierto = sum(p > 0.5 for p in pares) / n
    ll = -sum(math.log(max(1e-6, p)) for p in pares) / n
    brier = sum((1 - p) ** 2 for p in pares) / n
    return {"n": n, "acierto": acierto, "logloss": ll, "brier": brier}


def informe(pred, filtro=lambda p: True):
    sel = [p for p in pred if p["fecha"] >= DESDE and p["estado"] == "completo" and filtro(p)]
    m_elo = metricas([float(p["prob_ganador"]) for p in sel])
    con_m = [(float(p["prob_ganador"]), prob_mercado(p)) for p in sel if prob_mercado(p) is not None]
    m_e2 = metricas([a for a, _ in con_m])
    m_mk = metricas([b for _, b in con_m])
    return m_elo, m_e2, m_mk, sel


def calibracion(sel):
    cubos = defaultdict(lambda: [0, 0.0, 0])
    for p in sel:
        pg = float(p["prob_ganador"])
        # cada partido aporta las dos caras (el favorito del Elo y el otro)
        fav = max(pg, 1 - pg); gano_fav = pg >= 0.5
        c = min(9, int(fav * 10))
        cubos[c][0] += 1; cubos[c][1] += fav; cubos[c][2] += gano_fav
    return [(c / 10, (c + 1) / 10, n, s / n, g / n) for c, (n, s, g) in sorted(cubos.items()) if n]


def main():
    if "--buscar" in sys.argv:
        filas = elo.leer_partidos()
        res = []
        for kb in (200, 250, 300):
            for mov in (0.0, 0.2, 0.35, 0.5):
                elo.P["K_BASE"], elo.P["PESO_MOV"] = kb, mov
                _, pred = elo.calcular(filas)
                m, _, _, _ = informe(pred)
                res.append((m["logloss"], kb, mov, m["acierto"], m["brier"]))
                print(f"K={kb} MOV={mov}: logloss {m['logloss']:.4f}  acierto {m['acierto']:.3f}  brier {m['brier']:.4f}", flush=True)
        print("Mejor:", min(res))
        return
    filas = elo.leer_partidos()
    _, pred = elo.calcular(filas)
    print(f"Validación desde {DESDE}\n")
    for nombre, filtro in [("Todos", lambda p: True),
                           ("ATP", lambda p: p["tour"] == "atp"), ("Challenger", lambda p: p["tour"] == "challenger-men"),
                           ("WTA", lambda p: p["tour"] == "wta"), ("WTA 125", lambda p: p["tour"] == "challenger-women"),
                           ("Elo asentado (≥15 partidos ambos)", lambda p: p["n_ganador"] >= 15 and p["n_perdedor"] >= 15)]:
        m, e2, mk, _ = informe(pred, filtro)
        if not m:
            continue
        print(f"{nombre}: {m['n']} partidos | acierto Elo {m['acierto']:.1%} | logloss {m['logloss']:.4f} | brier {m['brier']:.4f}")
        if mk:
            print(f"   con cuota de cierre ({mk['n']}): Elo acierta {e2['acierto']:.1%} (brier {e2['brier']:.4f}) "
                  f"| casas aciertan {mk['acierto']:.1%} (brier {mk['brier']:.4f})")
    _, _, _, sel = informe(pred)
    print("\nCalibración (¿cuando el Elo dice X%, gana el favorito un X%?)")
    for a, b, n, pm, g in calibracion(sel):
        print(f"  {a:.0%}-{b:.0%}: {n:5d} partidos | prob. media {pm:.1%} | ganó el favorito {g:.1%}")


if __name__ == "__main__":
    main()
