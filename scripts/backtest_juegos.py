"""Prueba del modelo en total de juegos y hándicap de juegos (y ganador) con las cuotas reales de 2026.

Todo se calcula "como si fuera el día del partido":
- Elo: el que tenía cada jugador antes del partido.
- Saque/resto: calculado con los datos anteriores al mes del partido (52 semanas).
- Velocidad del torneo: la medida en la edición del año anterior (si no hay, media de la superficie).

Para cada partido y mercado se toma la línea principal (la más igualada) y se guarda:
prob. del modelo, prob. del mercado (apertura y cierre, sin margen), cuotas media y máxima, y si salió.
Salida: datos/backtest/juegos.csv   (luego se analiza con scripts/analizar_backtest.py)
"""
import csv, glob, gzip, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import elo, modelo, saque_resto as SR

RAIZ = Path(__file__).resolve().parent.parent
SEXO = {"atp": "hombres", "challenger-men": "hombres", "wta": "mujeres", "challenger-women": "mujeres"}
CIRC = {"atp": "ATP", "challenger-men": "CH", "wta": "WTA", "challenger-women": "WTA"}
SUPC = {"hard": "hard", "clay": "clay", "grass": "grass", "carpet": "hard"}
SUPN = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}
SLAMS = ("australian open", "french open", "roland garros", "wimbledon", "us open")


def f(x):
    try:
        v = float(x); return v if v > 1 else None
    except (TypeError, ValueError):
        return None


def cargar_cuotas():
    C = defaultdict(list)
    for p in sorted(glob.glob(str(RAIZ / "datos" / "cuotas" / "2026-*_GB.csv.gz"))):
        with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["ambito"] == "FULL_TIME" and (r["mercado"] == "HOME_AWAY" or r["tipo_linea"] == "GAMES"):
                    C[r["match_id"]].append(r)
    return C


def pares(rows):
    """Devuelve {mercado: [(linea, fila_a, fila_b)]} emparejando los dos lados de cada línea."""
    idx = {(r["mercado"], r["linea"], r["seleccion"]): r for r in rows}
    out = defaultdict(list)
    for (m, ln, s), r in idx.items():
        if m == "HOME_AWAY" and s == "player1" and (m, ln, "player2") in idx:
            out[m].append((0.0, r, idx[(m, ln, "player2")]))
        if m == "OVER_UNDER" and s == "over" and (m, ln, "under") in idx:
            out[m].append((float(ln), r, idx[(m, ln, "under")]))
        if m == "ASIAN_HANDICAP" and s == "player1":
            otro = str(-float(ln)) if ln else ln
            for cand in (otro, otro.rstrip("0").rstrip("."), str(int(-float(ln))) if float(ln).is_integer() else otro):
                if (m, cand, "player2") in idx:
                    out[m].append((float(ln), r, idx[(m, cand, "player2")])); break
    return out


def tres(r, momento):
    """Mejor cuota entre Betfair, Betway y William Hill (casas que también operan en España)."""
    v = [f(r.get(f"{momento}_{c}")) for c in ("Betfair", "Betway", "William_Hill")]
    v = [x for x in v if x]
    return max(v) if v else ""


def justa(a, b):
    if not a or not b:
        return None
    return (1 / a) / (1 / a + 1 / b)


def main():
    filas = elo.leer_partidos()
    _, pred = elo.calcular(filas)
    pre = {p["match_id"]: p for p in pred}
    info = {f["match_id"]: f for f in filas}
    # Saque/resto por meses (solo con datos anteriores) y velocidad 2025
    todos = SR.leer()
    snaps = {}
    for mes in range(1, 13):
        ini = f"2026-{mes:02d}-01"
        res, _ = SR.calcular([p for p in todos if p["fecha"] < ini])
        snaps[mes] = res
        print("saque/resto hasta", ini, flush=True)
    _, tor25 = SR.calcular([p for p in todos if p["fecha"] < "2026-01-01"])
    vel = {(t["torneo"], t["sexo"]): t["velocidad_puntos"] for t in tor25 if t["año"] == "2025"}
    C = cargar_cuotas()
    salida = []
    for mid, rows in C.items():
        fi, pr = info.get(mid), pre.get(mid)
        if not fi or not pr or fi["estado"] != "completo" or fi["fecha"] < "2026-01-01":
            continue
        j1 = rows[0]["jugador1"]
        p1_gana = rows[0]["ganador"] == "player1"
        id1, id2 = (fi["ganador_id"], fi["perdedor_id"]) if p1_gana else (fi["perdedor_id"], fi["ganador_id"])
        e1, e2 = (pr["elo_ganador"], pr["elo_perdedor"]) if p1_gana else (pr["elo_perdedor"], pr["elo_ganador"])
        n1, n2 = (pr["n_ganador"], pr["n_perdedor"]) if p1_gana else (pr["n_perdedor"], pr["n_ganador"])
        g1, g2 = (int(fi["juegos_ganador"]), int(fi["juegos_perdedor"])) if p1_gana else (int(fi["juegos_perdedor"]), int(fi["juegos_ganador"]))
        tour, sx = fi["tour"], SEXO[fi["tour"]]
        circ, supc = CIRC[tour], SUPC.get(fi["superficie"], "hard")
        if fi.get("indoor") == "True" and supc == "hard":
            supc = "indoor"
        supn = SUPN.get(fi["superficie"], "dura")
        snap = snaps[int(fi["fecha"][5:7])].get(sx)
        A, B = {"nombre": "A", "elo": e1, "elo_sup": e1}, {"nombre": "B", "elo": e2, "elo_sup": e2}
        stats = 0
        if snap:
            ms = snap["media_sup"].get(supn, snap["media"]) * 100
            base = modelo.AVG[circ][supc] * 100
            for d, pid in ((A, id1), (B, id2)):
                v = snap["jugadores"].get(pid)
                if v:
                    d["spw"] = base + (v[f"saque_{supn}"] * 100 - ms)
                    d["rpw"] = (100 - base) + (v[f"resto_{supn}"] * 100 - (100 - ms))
                    stats += 1
        v25 = vel.get((fi["torneo"], sx))
        m = {"circuito": circ, "superficie": {"hard": "dura", "clay": "tierra", "grass": "hierba", "indoor": "cubierta"}[supc],
             "grand_slam": any(s in fi["torneo"].lower() for s in SLAMS), "next_gen": "next gen" in fi["torneo"].lower(),
             "A": A, "B": B, "peso_elo": 85, "peso_elo_sup": 100}
        if v25 is not None:
            m["velocidad_torneo"] = v25
        try:
            r = modelo.modelo(m)
        except Exception:
            continue
        tot, dif = r["tot"], r["diff"]
        base_row = {"match_id": mid, "fecha": fi["fecha"], "tour": tour, "torneo": fi["torneo"], "superficie": supn,
                    "vel_2025": "" if v25 is None else v25, "n1": n1, "n2": n2, "stats": stats,
                    "p_elo": round(r["p_elo"], 4) if r.get("p_elo") is not None else "", "total_real": g1 + g2, "dif_real": g1 - g2}
        for mk, lista in pares(rows).items():
            # línea principal = la más igualada al cierre con al menos 2 casas
            cand = [(abs(f(a["media_cierre"]) - f(b["media_cierre"])), ln, a, b) for ln, a, b in lista
                    if f(a["media_cierre"]) and f(b["media_cierre"]) and int(a["n_casas"]) >= 2 and int(b["n_casas"]) >= 2]
            if not cand:
                continue
            _, ln, a, b = min(cand, key=lambda x: x[0])
            if mk == "HOME_AWAY":
                pa, push = r["win"], 0.0; sale = 1 if g1 > g2 else 0; empate = 0
            elif mk == "OVER_UNDER":
                pa = sum(v for k, v in tot.items() if k > ln); push = sum(v for k, v in tot.items() if k == ln)
                sale = 1 if g1 + g2 > ln else 0; empate = 1 if g1 + g2 == ln else 0
            else:
                pa = sum(v for k, v in dif.items() if k + ln > 0); push = sum(v for k, v in dif.items() if k + ln == 0)
                sale = 1 if g1 - g2 + ln > 0 else 0; empate = 1 if g1 - g2 + ln == 0 else 0
            salida.append(dict(base_row, mercado=mk, linea=ln, p_modelo_a=round(pa, 4), p_push=round(push, 4),
                               q_cierre_a=round(justa(f(a["media_cierre"]), f(b["media_cierre"])) or 0, 4),
                               q_apertura_a=round(justa(f(a["media_apertura"]), f(b["media_apertura"])) or 0, 4),
                               media_cierre_a=a["media_cierre"], media_cierre_b=b["media_cierre"],
                               max_cierre_a=a["max_cierre"], max_cierre_b=b["max_cierre"],
                               media_apertura_a=a["media_apertura"], media_apertura_b=b["media_apertura"],
                               max_apertura_a=a["max_apertura"], max_apertura_b=b["max_apertura"],
                               tres_apertura_a=tres(a, "apertura"), tres_apertura_b=tres(b, "apertura"),
                               tres_cierre_a=tres(a, "cierre"), tres_cierre_b=tres(b, "cierre"),
                               casas=min(int(a["n_casas"]), int(b["n_casas"])), sale_a=sale, push=empate))
    (RAIZ / "datos" / "backtest").mkdir(parents=True, exist_ok=True)
    with open(RAIZ / "datos" / "backtest" / "juegos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(salida[0].keys())); w.writeheader(); w.writerows(salida)
    print(len(salida), "filas")


if __name__ == "__main__":
    main()
