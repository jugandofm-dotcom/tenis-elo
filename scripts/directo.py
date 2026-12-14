"""Probabilidad real de ganar según cómo vaya el partido (tras ganar/perder el 1.er set, en el set decisivo),
a partir de la probabilidad previa del mercado. Ajuste logístico sobre todos los partidos de las fichas.

python scripts/directo.py  ->  datos/directo.json  {situación: [a, b]}  con  logit(P) = a + b·logit(p_previa)"""
import json, glob, re, math
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "directo.json"
lg = lambda p: math.log(p / (1 - p))
sg = lambda x: 1 / (1 + math.exp(-x))


def situaciones(p):
    s = [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)", p[11] or "")]
    if p[12] != "completo" or len(s) < 2 or p[14] is None or not 2 <= p[14] <= 98:
        return []
    out = [("gana_s1" if s[0][0] > s[0][1] else "pierde_s1", p[10])]
    if len(s) >= 2:
        g2 = sum(a > b for a, b in s[:2])
        if g2 == 1 and len(s) == 3:
            out.append(("decisivo", p[10]))
        if g2 == 1 and len(s) == 2:  # imposible en completo a 3 sets; protección
            pass
    return out


def ajustar(datos, it=300, lr=0.5):
    a, b = 0.0, 1.0
    n = len(datos)
    for _ in range(it):
        ga = gb = 0.0
        for x, y in datos:
            e = sg(a + b * x) - y
            ga += e; gb += e * x
        a -= lr * ga / n; b -= lr * gb / n
    return round(a, 4), round(b, 4)


def main():
    D = {"gana_s1": [], "pierde_s1": [], "decisivo": []}
    for r in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
        f = json.load(open(r, encoding="utf-8"))
        if not isinstance(f, dict):
            continue
        for p in f.get("partidos", []):
            for k, w in situaciones(p):
                D[k].append((lg(p[14] / 100), w))
    out = {k: ajustar(v) for k, v in D.items()}
    out["_n"] = {k: len(v) for k, v in D.items()}
    json.dump(out, open(RUTA, "w"), indent=1)
    print(out)


_C = None


def prob(situacion, p):
    """Probabilidad de ganar en esa situación para un jugador con probabilidad previa p (0-1)."""
    global _C
    if _C is None:
        _C = json.load(open(RUTA)) if RUTA.exists() else {}
    c = _C.get(situacion)
    if not c or p is None or not 0.01 < p < 0.99:
        return None
    return sg(c[0] + c[1] * lg(p))


if __name__ == "__main__":
    main()
