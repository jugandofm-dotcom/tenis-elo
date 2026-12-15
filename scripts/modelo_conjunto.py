"""Modelo conjunto: parte de la probabilidad del mercado y la corrige con las señales probadas a la vez
(forma de cada uno, dinero que entra, rivales comunes y racha contra rivales flojos).
  logit(P) = logit(p_mercado) + b1·dif_forma + b2·movimiento + b3·rivales_comunes + b4·racha_floja
Se entrena con partidos hasta junio de 2026 y se comprueba con los de julio en adelante (datos que no ha visto).
Si mejora al mercado en esa prueba, se reentrena con todo y se guarda en datos/modelo_conjunto.json.
python scripts/modelo_conjunto.py"""
import json, glob, math, sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import info as I  # noqa: E402

F = {}
for r in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
    d = json.load(open(r, encoding="utf-8"))
    if isinstance(d, dict) and d.get("partidos"):
        F[d["id"]] = d


def forma(f, d):
    """Igual que la chuleta: DR de los 7 días anteriores frente a su DR habitual con el mismo resultado (-2..+2)."""
    hoy = date.fromisoformat(d)
    ps = [p for p in f["partidos"] if p[0] < d and p[12] != "walkover"]
    dias = lambda x: (hoy - date.fromisoformat(x)).days
    sem = [p for p in ps if dias(p[0]) <= 7]
    if not sem:
        return 0.0
    m = lambda v: (sum(v) / len(v)) if v else None
    hg = m([I._dr(p[16]) for p in ps if dias(p[0]) > 7 and p[10] and p[16] and I._dr(p[16])])
    hp = m([I._dr(p[16]) for p in ps if dias(p[0]) > 7 and not p[10] and p[16] and I._dr(p[16])])
    par = [(I._dr(p[16]), hg if p[10] else hp) for p in sem if p[16] and I._dr(p[16]) is not None]
    par = [(x, b) for x, b in par if b]
    if not par:
        return 0.0
    return max(-2, min(2, sum(x - b for x, b in par) / len(par) / 0.25))


def racha_floja(f, hoy, v_rival):
    q = I.calidad_forma(f, hoy, v_rival)
    return 1.0 if q and q["n"] >= 4 and q["g"] / q["n"] >= 0.7 and q["media_rival"] and v_rival and q["media_rival"] <= v_rival - 120 else 0.0


def rasgos(fa, fb, d, p_ap=None, p_ahora=None):
    """Vector de señales del lado A. p_ap/p_ahora: prob. de A en la apertura y ahora (para el movimiento)."""
    hoy = date.fromisoformat(d)
    rc = I.rivales_comunes(fa, fb, hoy)
    rcd = rc["dif_juegos"] if rc["dif_juegos"] is not None and rc["n"] >= 2 else 0.0
    mv = (p_ahora - p_ap) if (p_ap is not None and p_ahora is not None) else 0.0
    return [forma(fa, d) - forma(fb, d), mv * 10, rcd * 10,
            racha_floja(fa, hoy, fb.get("val")) - racha_floja(fb, hoy, fa.get("val"))]


NOMBRES = ["dif_forma", "movimiento_x10", "rivales_comunes_x10", "racha_floja"]
lg = lambda p: math.log(p / (1 - p))
sg = lambda x: 1 / (1 + math.exp(-x))


def predecir(b, off, x):
    return sg(off + sum(bi * xi for bi, xi in zip(b, x)))


def ajustar(datos, l2=2.0, it=400, lr=0.3):
    b = [0.0] * len(NOMBRES)
    n = len(datos)
    for _ in range(it):
        g = [0.0] * len(b)
        for off, x, y in datos:
            e = predecir(b, off, x) - y
            for i, xi in enumerate(x):
                g[i] += e * xi
        b = [bi - lr * (gi / n + l2 * bi / n) for bi, gi in zip(b, g)]
    return b


def logloss(datos, b):
    s = 0.0
    for off, x, y in datos:
        p = min(max(predecir(b, off, x), 1e-6), 1 - 1e-6)
        s -= y * math.log(p) + (1 - y) * math.log(1 - p)
    return s / len(datos)


def main():
    filas, vistos = [], set()
    for pid, f in F.items():
        for p in f["partidos"]:
            rid = p[6]
            if p[0] < "2025-09-01" or p[12] != "completo" or rid not in F or not p[18]:
                continue
            k = (p[0], tuple(sorted((pid, rid))))
            if k in vistos:
                continue
            vistos.add(k)
            q = next((x for x in F[rid]["partidos"] if x[0] == p[0] and x[6] == pid), None)
            if not q or not q[18]:
                continue
            pc = (1 / p[18]) / (1 / p[18] + 1 / q[18])
            if not 0.03 < pc < 0.97:
                continue
            pa = None
            if len(p) > 21 and p[21] and len(q) > 21 and q[21]:
                pa = (1 / p[21]) / (1 / p[21] + 1 / q[21])
            x = rasgos(f, F[rid], p[0], pa, pc if pa is not None else None)
            filas.append((p[0], lg(pc), x, p[10], p[18]))
    print("partidos:", len(filas))
    tr = [(o, x, y) for d, o, x, y, _ in filas if d < "2026-07-01"]
    te = [(o, x, y) for d, o, x, y, _ in filas if d >= "2026-07-01"]
    b = ajustar(tr)
    base = [0.0] * len(NOMBRES)
    ll_m, ll_c = logloss(te, base), logloss(te, b)
    print("coeficientes (entreno):", dict(zip(NOMBRES, [round(x, 3) for x in b])))
    print(f"prueba (jul-dic 2026, {len(te)} partidos): log-loss mercado {ll_m:.5f} · modelo {ll_c:.5f} · mejora {(ll_m - ll_c) * 1000:.2f} milésimas")
    # apostar cuando el modelo ve 3+ pts más que el mercado, a la cuota media de cierre (con margen)
    te_full = [r for r in filas if r[0] >= "2026-07-01"]
    for u in (0.02, 0.03, 0.05):
        sel = [(r, predecir(b, r[1], r[2]) - sg(r[1])) for r in te_full]
        sel = [(r, dlt) for r, dlt in sel if dlt >= u]
        roi = sum((r[4] - 1) if r[3] else -1 for r, _ in sel) / max(1, len(sel)) * 100
        real = sum(r[3] for r, _ in sel) / max(1, len(sel)); esp = sum(sg(r[1]) for r, _ in sel) / max(1, len(sel))
        print(f"  modelo ve +{u * 100:.0f} pts: n={len(sel)}  gana {real:.1%} (mercado {esp:.1%})  ROI a cuota media {roi:+.1f}%")
    mejora = ll_c < ll_m
    bf = ajustar([(o, x, y) for d, o, x, y, _ in filas])
    out = {"nombres": NOMBRES, "coef": [round(x, 4) for x in bf], "mejora_prueba": mejora,
           "logloss": {"mercado": round(ll_m, 5), "modelo": round(ll_c, 5), "n_prueba": len(te)}, "n": len(filas)}
    json.dump(out, open(RAIZ / "datos" / "modelo_conjunto.json", "w"), indent=1)
    print("final:", out)


if __name__ == "__main__":
    main()
