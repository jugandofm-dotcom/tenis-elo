"""Análisis automático de un partido con reglas fijas (los mismos criterios del prompt de la IA).

Parte de la probabilidad según la valoración de mercado en la superficie y aplica ajustes en puntos:
forma, estilo (saque/resto + velocidad), estado físico y cara a cara. Ajuste total limitado a ±10 puntos.
Devuelve también rango de juegos, confianza (1-5) y un resumen en frases.
OJO: los ajustes son un criterio razonable, no una ventaja demostrada frente al mercado.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MADRID = timezone(timedelta(hours=1))
SUPN = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}
_F = {}


def ficha(pid):
    if pid not in _F:
        ruta = RAIZ / "docs" / "jugadores" / f"{pid}.json"
        _F[pid] = json.load(open(ruta, encoding="utf-8")) if pid and ruta.exists() else None
    return _F[pid]


def cl(x, a):
    return max(-a, min(a, x))


def dr(st):
    return st[1] / (100 - st[0]) if st and st[0] is not None and st[1] is not None and st[0] < 100 else None


def media(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def perfil(f, sup):
    """Indicadores de un jugador a partir de su ficha."""
    hoy = datetime.now(MADRID).date()
    dias = lambda x: (hoy - datetime.fromisoformat(x).date()).days
    ps = [p for p in f["partidos"] if p[12] != "walkover"]
    ult10 = ps[:10]
    esp = [p for p in ult10 if p[14] is not None]
    o = {"nombre": f["nombre"], "val": f["val"], "val_sup": f.get(f"val_{sup}", f["val"]), "prov": f["provisional"],
         "n": f["partidos_elo"], "t30": None,
         "vs10": sum(p[10] - p[14] / 100 for p in esp) if len(esp) >= 5 else None,
         "dr_sem": media([dr(p[16]) for p in ps if dias(p[0]) <= 7 and p[16]]),
         "n_sem": sum(1 for p in ps if dias(p[0]) <= 7),
         "dr_hist": media([dr(p[16]) for p in ps if p[16]]),
         "pen": 0.0, "motivos": []}
    h = f.get("elo_hist") or []
    if h:
        lim = (hoy - timedelta(days=30)).isoformat()
        antes = [x for x in h if x[0] < lim]
        o["t30"] = h[-1][1] - (antes[-1][1] if antes else h[0][1])
    sr = f.get("saque_resto") or {}
    o["saque"], o["resto"] = sr.get(f"saque_{sup}"), sr.get(f"resto_{sup}")
    # Estado físico y actividad
    for p in f["partidos"]:
        d = dias(p[0])
        if d > 30:
            break
        if not p[10] and p[12] == "retirada":
            pen = 6 if d <= 14 else 3
            o["pen"] += pen; o["motivos"].append(f"se retiró hace {d} días ({p[1]})")
        if not p[10] and p[12] == "walkover":
            o["pen"] += 4; o["motivos"].append(f"no se presentó (walkover) hace {d} días")
    if ps:
        d0 = dias(ps[0][0])
        if d0 > 60:
            o["pen"] += 3; o["motivos"].append(f"{d0} días sin jugar")
        elif d0 > 28:
            o["pen"] += 2; o["motivos"].append(f"{d0} días sin jugar")
        sem = [p for p in ps if dias(p[0]) <= 7]
        mins = sum(p[13] or 0 for p in sem)
        if len(sem) >= 4 or mins >= 480:
            o["pen"] += 2; o["motivos"].append(f"carga alta: {len(sem)} partidos y {mins / 60:.1f} h en 7 días")
        if d0 <= 1 and (ps[0][13] or 0) >= 150:
            o["pen"] += 1.5; o["motivos"].append(f"partido largo ayer ({int(ps[0][13])} min)")
        st = ps[0][16]
        año = [p[16] for p in ps if dias(p[0]) <= 365 and p[16]]
        if st and len(año) >= 5 and not ps[0][10]:
            tot = (st[0] - media([x[0] for x in año])) + (st[1] - media([x[1] for x in año]))
            if tot <= -8:
                o["pen"] += 1; o["motivos"].append(f"jugó muy por debajo de su nivel en su último partido ({tot:+.0f})")
    # MTO recientes (The Tennis Trader). Si los pide a menudo (≥15 en la temporada), pesan la mitad.
    for m in f.get("mto") or []:
        d = dias(m[0])
        if d > 14:
            break
        frec = (m[4] or 0) >= 15
        pen = (3 if d <= 7 else 1.5) * (0.5 if frec else 1)
        o["pen"] += pen
        o["motivos"].append(f"MTO hace {d} días en {m[1]}" + (f" ({m[2]}, {m[3]} min)" if m[2] else "")
                            + (f", pide muchos ({m[4]} esta temporada)" if frec else ""))
        break
    o["pen"] = min(o["pen"], 8)
    return o


def prob(a, b):
    return 1 / (1 + 10 ** ((b - a) / 400))


def analizar(id1, id2, sup, vel, r_modelo=None):
    f1, f2 = ficha(id1), ficha(id2)
    if not f1 or not f2:
        return None
    A, B = perfil(f1, sup), perfil(f2, sup)
    base = prob(A["val_sup"], B["val_sup"])
    aj = []  # (puntos para A, texto)
    # 1. Forma (máx ±4)
    fa = fb = 0.0
    for o, signo in ((A, 1), (B, -1)):
        x = 0.0
        if o["vs10"] is not None:
            x += cl(o["vs10"] * 1.0, 3)
        if o["dr_sem"] is not None and o["dr_hist"] and o["n_sem"] >= 2:
            x += cl((o["dr_sem"] - o["dr_hist"]) * 4, 2)
        if signo == 1: fa = x
        else: fb = x
    forma = cl(fa - fb, 4)
    if abs(forma) >= 0.5:
        mejor = A if forma > 0 else B
        det = []
        if mejor["vs10"] is not None: det.append(f"{mejor['vs10']:+.1f} victorias vs. lo esperado en los últimos 10")
        if mejor["dr_sem"] is not None and mejor["n_sem"] >= 2: det.append(f"DR semana {mejor['dr_sem']:.2f} vs. histórico {mejor['dr_hist']:.2f}")
        aj.append((forma, f"forma de {mejor['nombre']} ({'; '.join(det)})"))
    # 2. Estilo: lo que dice el saque/resto frente a la valoración (máx ±3)
    if r_modelo and r_modelo.get("p_stats") is not None:
        est = cl((r_modelo["p_stats"] - base) * 100 * 0.25, 3)
        if abs(est) >= 0.5:
            mejor = A if est > 0 else B
            aj.append((est, f"saque/resto en {sup} favorece a {mejor['nombre']}"))
    # 3. Físico (máx ±8)
    fis = cl(B["pen"] - A["pen"], 8)
    if abs(fis) >= 0.5:
        peor = B if fis > 0 else A
        aj.append((fis, f"estado de {peor['nombre']}: {'; '.join(peor['motivos'])}"))
    # 4. Cara a cara (≥2 partidos, máx ±2)
    h2h = [p for p in f1["partidos"] if p[6] == id2 and p[12] != "walkover"]
    if len(h2h) >= 2:
        neto = sum(1 if p[10] else -1 for p in h2h)
        x = cl(neto * 1.0, 2)
        if x:
            aj.append((x, f"cara a cara {sum(p[10] for p in h2h)}-{len(h2h) - sum(p[10] for p in h2h)}"))
    total = cl(sum(x for x, _ in aj), 10)
    final = max(0.03, min(0.97, base + total / 100))
    # Juegos (del modelo)
    rango = None
    if r_modelo and r_modelo.get("tot"):
        acc, q = 0.0, {}
        for k in sorted(r_modelo["tot"]):
            acc += r_modelo["tot"][k]
            for nivel in (0.25, 0.5, 0.75):
                if nivel not in q and acc >= nivel:
                    q[nivel] = k
        rango = (q.get(0.25), q.get(0.5), q.get(0.75))
    # Confianza
    conf = 4
    if A["prov"] or B["prov"] or min(A["n"], B["n"]) < 20: conf -= 1
    if A["pen"] >= 3 or B["pen"] >= 3: conf -= 1
    if abs(total) >= 6: conf -= 1
    if abs(final - 0.5) < 0.05: conf -= 1
    conf = max(1, conf)
    # Resumen
    fav, nofav = (A, B) if final >= 0.5 else (B, A)
    pf = final if final >= 0.5 else 1 - final
    frases = [f"{fav['nombre']} parte {'claramente ' if pf >= 0.7 else 'ligeramente ' if pf < 0.57 else ''}por delante ({pf:.0%})."]
    for x, t in sorted(aj, key=lambda z: -abs(z[0]))[:2]:
        frases.append(t[0].upper() + t[1:] + f" ({x:+.1f} pts para {A['nombre']}).")
    if not aj:
        frases.append("Sin ajustes relevantes: la valoración de mercado manda.")
    if vel is not None and abs(vel) >= 1.5:
        frases.append(f"Pista {'rápida' if vel > 0 else 'lenta'} ({vel:+.1f}): {'más juegos de saque ganados y tie-breaks' if vel > 0 else 'más breaks y peloteos'}.")
    return {"base": base, "ajustes": aj, "total": total, "final": final, "conf": conf, "rango": rango,
            "A": A, "B": B, "resumen": " ".join(frases)}
