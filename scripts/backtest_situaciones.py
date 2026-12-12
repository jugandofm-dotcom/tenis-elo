"""Busca situaciones en las que el mercado se equivoca de forma repetida (sin mirar el futuro).

Para cada partido de 2026 con cuotas calcula, con lo que se sabía antes del partido, rasgos de cada jugador
(descanso, carga, viene de qualy, juega en casa, cambio de superficie, racha, tendencia de valoración, Elo de resultados...)
y compara lo que pasó con lo que decía el mercado (cierre medio sin margen). Mide el yield a la mejor cuota y a la media.
Uso: python3 scripts/backtest_situaciones.py
"""
import json, sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import elo
from backtest_ajustes import cargar_fichas


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def dias(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def rasgos(f, fecha, torneo, pais_t, sup, indoor, ronda, pais_j):
    ps = [p for p in f["partidos"] if p[0] < fecha]
    out = {}
    if len(ps) < 5:
        return None
    ult = ps[0]
    d0 = dias(ult[0], fecha)
    out["descanso_largo_29+"] = d0 >= 29
    out["descanso_10-28"] = 10 <= d0 <= 28
    sem = [p for p in ps if dias(p[0], fecha) <= 7 and p[12] != "walkover"]
    out["3+_partidos_7d"] = len(sem) >= 3
    out["4+_partidos_7d"] = len(sem) >= 4
    out["ayer_150+min"] = d0 <= 1 and (ult[13] or 0) >= 150
    out["ayer_3_sets"] = d0 <= 1 and len((ult[11] or "").split()) >= 3
    out["viene_de_qualy"] = any(p[1] == torneo and (p[5] or "").startswith("Q") for p in sem) and not (ronda or "").startswith("Q")
    out["en_casa"] = bool(pais_j) and pais_j == pais_t
    out["cambio_superficie"] = ult[3] != sup and d0 <= 21
    out["ultimo_retirado"] = (not ult[10]) and ult[12] == "retirada" and d0 <= 30
    out["racha_4+_victorias"] = len(ps) >= 4 and all(p[10] for p in ps[:4])
    out["racha_4+_derrotas"] = len(ps) >= 4 and not any(p[10] for p in ps[:4])
    h = [x for x in (f.get("elo_hist") or []) if x[0] < fecha]
    if len(h) >= 2:
        base30 = [x for x in h if dias(x[0], fecha) > 30]
        t30 = h[-1][1] - (base30[-1][1] if base30 else h[0][1])
        out["valoracion_sube_40+_30d"] = t30 >= 40
        out["valoracion_baja_40+_30d"] = t30 <= -40
    esp = [p for p in ps[:10] if p[14] is not None]
    if len(esp) >= 6:
        vs = sum(p[10] - p[14] / 100 for p in esp)
        out["10ult_supera_mercado_1.5+"] = vs >= 1.5
        out["10ult_por_debajo_1.5+"] = vs <= -1.5
    out["primer_partido_torneo"] = not any(p[1] == torneo and dias(p[0], fecha) <= 10 for p in ps)
    out["indoor_y_viene_de_aire_libre"] = indoor and ult[4] != "True" and d0 <= 21
    return out


def main():
    F = cargar_fichas()
    filas = elo.leer_partidos()
    _, pred = elo.calcular(filas)
    meta = {r["match_id"]: r for r in filas}
    obs = []  # (fecha, rasgo, gana, q_mercado, cuota_media, mejor_cuota, prob_elo_resultados_vs_mercado)
    for r in pred:
        if r["fecha"] < "2026-01-15" or r["estado"] != "completo":
            continue
        og, op = num(r["cuota_cierre_ganador"]), num(r["cuota_cierre_perdedor"])
        bg, bp = num(r["mejor_cuota_ganador"]), num(r["mejor_cuota_perdedor"])
        if not og or not op:
            continue
        m = meta.get(r["match_id"], {})
        qg = (1 / og) / (1 / og + 1 / op)
        for jid, pais, gana, q, o, b, pe in ((r["ganador_id"], m.get("ganador_pais"), 1, qg, og, bg, r["prob_ganador"]),
                                             (r["perdedor_id"], m.get("perdedor_pais"), 0, 1 - qg, op, bp, 1 - r["prob_ganador"])):
            f = F.get(jid)
            if not f:
                continue
            ra = rasgos(f, r["fecha"], m.get("torneo"), m.get("pais_torneo"), r["superficie"], m.get("indoor") == "True",
                        m.get("ronda"), pais)
            if ra is None:
                continue
            # rasgos del mercado y del Elo de resultados
            ra["cuota_1.01-1.30"] = o < 1.30
            ra["cuota_1.30-1.70"] = 1.30 <= o < 1.70
            ra["cuota_1.70-2.30"] = 1.70 <= o < 2.30
            ra["cuota_2.30-3.50"] = 2.30 <= o < 3.50
            ra["cuota_3.50+"] = o >= 3.50
            ra["elo_resultados_+8pp_sobre_mercado"] = pe - q >= 0.08
            ra["elo_resultados_-8pp_bajo_mercado"] = pe - q <= -0.08
            ra["_circ_" + r["tour"]] = True
            for k, v in ra.items():
                if v:
                    obs.append((r["fecha"], k, gana, q, o, b or o))
    corte = sorted(x[0] for x in obs)[len(obs) // 2]
    agg = defaultdict(lambda: [[0, 0, 0.0, 0.0, 0.0], [0, 0, 0.0, 0.0, 0.0]])
    for fecha, k, g, q, o, b in obs:
        a = agg[k][0 if fecha < corte else 1]
        a[0] += 1; a[1] += g; a[2] += q; a[3] += (o - 1) * g - (1 - g); a[4] += (b - 1) * g - (1 - g)
    print(f"Corte entre mitades: {corte}\n")
    print(f"{'situación':42s} {'n':>6s} {'real-mercado':>12s} {'yield media':>11s} {'yield mejor':>11s} | 1ª mitad / 2ª mitad (real-mercado, yield mejor)")
    filas_out = []
    for k, (a, b) in agg.items():
        n = a[0] + b[0]
        if n < 150:
            continue
        tot = [a[i] + b[i] for i in range(5)]
        filas_out.append((tot[1] / n - tot[2] / n, k, n, tot, a, b))
    for d, k, n, tot, a, b in sorted(filas_out, reverse=True):
        h = lambda x: f"{(x[1] - x[2]) / x[0] * 100:+.1f}pp {x[4] / x[0]:+.1%}" if x[0] else "–"
        print(f"{k:42s} {n:6d} {d * 100:+11.1f}pp {tot[3] / n:+11.1%} {tot[4] / n:+11.1%} | {h(a)} / {h(b)}")


if __name__ == "__main__":
    main()
