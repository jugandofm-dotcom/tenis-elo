"""Backtest de la información nueva (2026, solo datos anteriores a cada partido):
 1. Proyección saque/resto: calibración (juegos, 3 sets, tie-break) y si discrepa con el mercado en ganador y total de juegos.
 2. Cansancio acumulado (índice) frente a lo que esperaba el mercado.
 3. Rivales comunes (diferencia de % de juegos ganados) frente al mercado.
 4. Calidad de la forma: ganar contra rivales flojos vs fuertes.
Escribe datos/backtest/info.json y datos/calibracion_proyeccion.json (la usa la chuleta)."""
import json, glob, gzip, csv, math, sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import info as I  # noqa: E402

F = {}
for r in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
    d = json.load(open(r, encoding="utf-8"))
    if isinstance(d, dict) and d.get("partidos"):
        F[d["id"]] = d

GRUPO = {"atp": "h", "challenger-men": "h", "wta": "m", "challenger-women": "m", "wta-125": "m"}
# medias del circuito por (sexo, superficie)
acc = defaultdict(lambda: [0.0, 0])
for f in F.values():
    for p in f["partidos"]:
        if p[16] and p[16][0] is not None:
            k = (GRUPO.get(p[2], "h"), p[3]); acc[k][0] += p[16][0]; acc[k][1] += 1
MED = {k: v[0] / v[1] for k, v in acc.items() if v[1]}
# resto medio de cada jugador (para corregir por rival; usa toda su ficha: aproximación)
RESTO = {pid: sum(p[16][1] for p in f["partidos"] if p[16] and p[16][1] is not None) /
              max(1, sum(1 for p in f["partidos"] if p[16] and p[16][1] is not None)) for pid, f in F.items()}
SAQUE = {pid: sum(p[16][0] for p in f["partidos"] if p[16] and p[16][0] is not None) /
              max(1, sum(1 for p in f["partidos"] if p[16] and p[16][0] is not None)) for pid, f in F.items()}


def sr_hist(f, d, sup, g):
    """Saque y resto de un jugador antes de la fecha d, corregidos por rival, mezclando superficie con general."""
    hoy = date.fromisoformat(d)
    ps = [p for p in I.previos(f, hoy, 365) if p[16] and p[16][0] is not None and p[16][1] is not None]
    if len(ps) < 6:
        return None
    med = MED.get((g, sup), 62.0)
    def media(l):
        sw = sr = w = 0.0
        for p in l:
            peso = 0.5 ** ((hoy - date.fromisoformat(p[0])).days / 182)
            rr = RESTO.get(p[6]); rs = SAQUE.get(p[6])
            ajs = (rr - (100 - med)) if rr else 0  # rival que resta bien: su saque vale más
            ajr = (rs - med) if rs else 0
            sw += peso * (p[16][0] + ajs); sr += peso * (p[16][1] + ajr); w += peso
        return sw / w, sr / w, len(l)
    s_all, r_all, n = media(ps)
    l_sup = [p for p in ps if p[3] == sup]
    if l_sup:
        s_s, r_s, ns = media(l_sup)
        k = ns / (ns + 8)
        s_all, r_all = k * s_s + (1 - k) * s_all, k * r_s + (1 - k) * r_all
    return {"saque": s_all, "resto": r_all, "_media_sup": med, "n": n}


# líneas de total de juegos (cierre, línea principal = la que más casas tiene)
TOT = {}
for fn in sorted(glob.glob(str(RAIZ / "datos" / "cuotas" / "*_GB.csv.gz"))):
    if fn.split("/")[-1][:7] < "2026-01":
        continue
    tmp = defaultdict(dict)
    with gzip.open(fn, "rt", encoding="utf-8") as fh:
        for x in csv.DictReader(fh):
            if x["mercado"] == "OVER_UNDER" and x["ambito"] == "FULL_TIME" and x["tipo_linea"] == "GAMES" and x["media_cierre"]:
                tmp[(x["match_id"], x["linea"])][x["seleccion"]] = (float(x["media_cierre"]), int(x["n_casas"] or 0))
    for (mid, ln), v in tmp.items():
        if "over" in v and "under" in v:
            n = min(v["over"][1], v["under"][1])
            if mid not in TOT or n > TOT[mid][3]:
                TOT[mid] = (float(ln), v["over"][0], v["under"][0], n)

reg = []  # una fila por partido
vistos = set()
for pid, f in F.items():
    for p in f["partidos"]:
        rid = p[6]
        if p[0] < "2026-01-15" or p[12] != "completo" or rid not in F or p[14] is None:
            continue
        clave = (p[0], tuple(sorted((pid, rid))))
        if clave in vistos:
            continue
        vistos.add(clave)
        q = next((x for x in F[rid]["partidos"] if x[0] == p[0] and x[6] == pid), None)
        if not q:
            continue
        g = GRUPO.get(p[2], "h")
        a, b = sr_hist(f, p[0], p[3], g), sr_hist(F[rid], p[0], p[3], g)
        if not a or not b:
            continue
        pr = I.proyeccion(a, b, p[3], p[17])
        s = I._sets(p[11])
        hoy = date.fromisoformat(p[0])
        ca, cb = I.cansancio(f, hoy), I.cansancio(F[rid], hoy)
        rc = I.rivales_comunes(f, F[rid], hoy)
        fa, fb = I.calidad_forma(f, hoy), I.calidad_forma(F[rid], hoy)
        reg.append({"mid": p[22] if len(p) > 22 else None, "gana": p[10], "pm": p[14] / 100, "cu": p[18], "cu_r": q[18],
                    "juegos": sum(x + y for x, y in s), "tres": len(s) == 3, "tb": any(x + y == 13 for x, y in s),
                    "m_gana": pr["gana_a"], "m_juegos": pr["juegos"], "m_tres": pr["tres_sets"], "m_tb": pr["tiebreak"], "dist": pr["dist"],
                    "can_a": ca["indice"], "can_b": cb["indice"], "rc": rc["dif_juegos"], "rc_n": rc["n"],
                    "fa": fa, "fb": fb, "va": f.get("val"), "vb": F[rid].get("val")})
print("partidos:", len(reg))


def ols(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sum((a - mx) ** 2 for a in x)
    return my - b * mx, b


def corr(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((c - my) ** 2 for c in y))
    return sum((a - mx) * (c - my) for a, c in zip(x, y)) / (sx * sy)


out = {"n": len(reg)}
# --- calibración
aj, bj = ols([r["m_juegos"] for r in reg], [r["juegos"] for r in reg])
at, bt = ols([r["m_tres"] for r in reg], [r["tres"] for r in reg])
ab, bb = ols([r["m_tb"] for r in reg], [r["tb"] for r in reg])
cal = {"juegos": [round(aj, 3), round(bj, 3)], "tres": [round(at, 3), round(bt, 3)], "tb": [round(ab, 3), round(bb, 3)]}
real_media = sum(r["juegos"] for r in reg) / len(reg)
print("media real de juegos", round(real_media, 2), "modelo", round(sum(r["m_juegos"] for r in reg) / len(reg), 2), "calib", cal)
# --- ganador: ¿el modelo añade algo al mercado? (regresión del resultado sobre mercado + (modelo - mercado))
x = [r["m_gana"] - r["pm"] for r in reg]
y = [r["gana"] - r["pm"] for r in reg]
out["ganador_corr_discrepancia"] = round(corr(x, y), 3)
sel = [r for r in reg if r["m_gana"] - r["pm"] >= 0.10 and r["cu"]]
out["ganador_modelo_10pts_mas"] = {"n": len(sel), "real": round(sum(r["gana"] for r in sel) / max(1, len(sel)), 3),
                                    "mercado": round(sum(r["pm"] for r in sel) / max(1, len(sel)), 3),
                                    "roi": round(sum((r["cu"] - 1) if r["gana"] else -1 for r in sel) / max(1, len(sel)) * 100, 1)}
# --- total de juegos frente a la línea de cierre
def p_over_cal(r, linea):
    # desplaza la distribución del modelo para que su media sea la calibrada
    media_c = aj + bj * r["m_juegos"]; sh = media_c - r["m_juegos"]
    return sum(v for k, v in r["dist"].items() if k + sh > linea)
tt = [(r, TOT[r["mid"]]) for r in reg if r["mid"] in TOT]
filas = []
for r, (ln, oo, ou, n) in tt:
    qo = (1 / oo) / (1 / oo + 1 / ou)
    pm = p_over_cal(r, ln)
    filas.append((pm - qo, r["juegos"] > ln, r["juegos"] < ln, oo, ou, qo))
out["total_corr"] = round(corr([f[0] for f in filas], [(1 if f[1] else 0) - f[5] for f in filas]), 3) if filas else None
for u in (0.05, 0.10, 0.15):
    so = [f for f in filas if f[0] >= u]; su = [f for f in filas if f[0] <= -u]
    out[f"total_mas_{u}"] = {"n": len(so), "roi": round(sum((f[3] - 1) if f[1] else (-1 if f[2] else 0) for f in so) / max(1, len(so)) * 100, 1),
                             "acierto": round(sum(f[1] for f in so) / max(1, len(so)), 3), "esperado": round(sum(f[5] for f in so) / max(1, len(so)), 3)}
    out[f"total_menos_{u}"] = {"n": len(su), "roi": round(sum((f[4] - 1) if f[2] else (-1 if f[1] else 0) for f in su) / max(1, len(su)) * 100, 1),
                               "acierto": round(sum(f[2] for f in su) / max(1, len(su)), 3), "esperado": round(sum(1 - f[5] for f in su) / max(1, len(su)), 3)}
# --- cansancio: el más cansado frente al mercado
def exceso(l):
    if not l:
        return None
    w = sum(g for g, _ in l); e = sum(p for _, p in l); v = sum(p * (1 - p) for _, p in l)
    return {"n": len(l), "dif_pts": round((w - e) / len(l) * 100, 1), "z": round((w - e) / math.sqrt(v), 2) if v else 0}
mc = []
for r in reg:
    if abs(r["can_a"] - r["can_b"]) >= 25:
        if r["can_a"] > r["can_b"]:
            mc.append((r["gana"], r["pm"]))
        else:
            mc.append((1 - r["gana"], 1 - r["pm"]))
out["cansancio_25_mas_que_rival"] = exceso(mc)
out["cansancio_indice_50_o_mas"] = exceso([(r["gana"], r["pm"]) for r in reg if r["can_a"] >= 50] + [(1 - r["gana"], 1 - r["pm"]) for r in reg if r["can_b"] >= 50])
# --- rivales comunes
rc = []
for r in reg:
    if r["rc"] is not None and r["rc_n"] >= 2 and abs(r["rc"]) >= 0.06:
        rc.append((r["gana"], r["pm"]) if r["rc"] > 0 else (1 - r["gana"], 1 - r["pm"]))
out["rivales_comunes_6pts_juegos"] = exceso(rc)
# --- calidad de la forma: muchas victorias recientes pero contra rivales claramente peores que el de hoy
cf = []
for r in reg:
    for fx, vx, vy, lado in ((r["fa"], r["va"], r["vb"], 0), (r["fb"], r["vb"], r["va"], 1)):
        if fx and fx["n"] >= 4 and fx["g"] / fx["n"] >= 0.7 and fx["media_rival"] and vy and fx["media_rival"] <= vy - 120:
            cf.append((r["gana"], r["pm"]) if lado == 0 else (1 - r["gana"], 1 - r["pm"]))
out["racha_contra_rivales_flojos"] = exceso(cf)
(RAIZ / "datos" / "backtest").mkdir(parents=True, exist_ok=True)
json.dump(out, open(RAIZ / "datos" / "backtest" / "info.json", "w"), ensure_ascii=False, indent=1)
json.dump(cal, open(RAIZ / "datos" / "calibracion_proyeccion.json", "w"), indent=1)
for k, v in out.items():
    print(k, v)
