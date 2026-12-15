"""¿Sirve el dinero que se mueve a la hora en que miramos (fotos de las 19:43-22:13)?
Compara la cuota media de la última foto con la cuota de cierre sin margen (CLV) para el jugador hacia el que se movía.
Repetirlo cuando haya más días en datos/lineas/ (cada foto guarda su 'hist').  python scripts/backtest_fotos.py"""
import json, glob, statistics as st
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
C = json.load(open(RAIZ / "docs" / "datos" / "cierres.json"))
L = {}
for f in sorted(glob.glob(str(RAIZ / "datos" / "lineas" / "*.json"))):
    L.update(json.load(open(f))["lineas"])
filas = []
for mid, x in L.items():
    h, c = x.get("hist") or [], C.get(mid)
    if len(h) < 2 or not c or not x.get("apertura") or not all(c["c"]):
        continue
    a1, a2 = x["apertura"]; s1, s2 = h[-1][1], h[-1][2]
    pA = 1 / s1 / (1 / s1 + 1 / s2)
    mv = (pA - 1 / a1 / (1 / a1 + 1 / a2)) * 100
    c1, c2 = c["c"]; qg = (1 / c1) / (1 / c1 + 1 / c2)
    A_gana = abs(pA - qg) < abs(pA - (1 - qg))
    qA = qg if A_gana else 1 - qg
    filas.append((mv, s1, s2, qA, A_gana))
print(f"Partidos con fotos y cierre: {len(filas)}")
print(f"Referencia (cualquier jugador, cuota media): CLV {st.mean(s1 * q - 1 for _, s1, _, q, _ in filas) * 100:+.1f}%")
for u in (2, 3, 4, 5):
    sel = [((s1 * q - 1), g) if mv > 0 else ((s2 * (1 - q) - 1), not g) for mv, s1, s2, q, g in filas if abs(mv) >= u]
    if sel:
        print(f"Movimiento ≥{u} pts: n={len(sel)}  CLV {st.mean(c for c, _ in sel) * 100:+.1f}%  aciertos {sum(g for _, g in sel)}/{len(sel)}")
