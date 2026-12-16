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


def perfil(f, sup, hoy=None):
    """Indicadores de un jugador a partir de su ficha. `hoy` permite reconstruir el pasado (backtest)."""
    hoy = hoy or datetime.now(MADRID).date()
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


def analizar(id1, id2, sup, vel, r_modelo=None, hoy=None, base=None, f1=None, f2=None):
    f1, f2 = f1 or ficha(id1), f2 or ficha(id2)
    if not f1 or not f2:
        return None
    A, B = perfil(f1, sup, hoy), perfil(f2, sup, hoy)
    if base is None:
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
            aj.append((est, f"sus números de saque/resto en {sup} dan a {mejor['nombre']} más opciones de las que marca la valoración"))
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
    return {"id1": id1, "id2": id2, "base": base, "ajustes": aj, "total": total, "final": final, "conf": conf, "rango": rango,
            "A": A, "B": B, "resumen": " ".join(frases)}


# ---------------------------------------------------------------------------
# Lectura del partido: texto en lenguaje natural con lo que dicen los datos
# ---------------------------------------------------------------------------
import re as _re
from collections import Counter as _Counter


def _n(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def _rep_metricas(lista, clave):
    """Apartados que se repiten como fortaleza (0) o debilidad (1) en los partidos de la semana."""
    c = _Counter()
    for a in lista:
        for t in a["fd"][clave]:
            c[t.rsplit(" (media", 1)[0].rsplit(" ", 1)[0]] += 1
    return [m for m, k in c.items() if k >= 2]


def _jugador(nombre, perf, rend, ficha_j):
    hoy = datetime.now(MADRID).date()
    frases = []
    sem = (rend or {}).get("sem")
    lista = (rend or {}).get("sem_det") or []
    if sem:
        txt = f"{nombre} llega con {sem['g']}-{sem['p']} esta semana ({_n(sem['min'] / 60)} h en pista)"
        if sem["vs"] is not None and sem["vs"] >= 0.5:
            txt += ", ganando más de lo que esperaban las casas"
        elif sem["vs"] is not None and sem["vs"] <= -0.5:
            txt += ", por debajo de lo que esperaban las casas"
        frases.append(txt + ".")
        dsem, dhis = (rend.get("dr") or {}).get("semana"), (rend.get("dr") or {}).get("historico")
        if dsem is not None and dhis:
            if dsem - dhis >= 0.2:
                frases.append(f"Está dominando más de lo habitual (DR {_n(dsem, 2)} esta semana frente a {_n(dhis, 2)} de media).")
            elif dsem - dhis <= -0.2:
                frases.append(f"Está dominando menos de lo habitual (DR {_n(dsem, 2)} esta semana frente a {_n(dhis, 2)} de media).")
        fo, de = _rep_metricas(lista, 0), _rep_metricas(lista, 1)
        if fo:
            frases.append("Repite como punto fuerte: " + ", ".join(fo) + ".")
        if de:
            frases.append("Repite como punto débil: " + ", ".join(de) + ".")
        ult = lista[0] if lista else None
        if ult and ult["dspw"] is not None and ult["drpw"] is not None:
            tot = ult["dspw"] + ult["drpw"]
            if tot >= 5:
                frases.append(f"En su último partido jugó por encima de su nivel ({tot:+.0f} puntos entre saque y resto).")
            elif tot <= -5:
                frases.append(f"En su último partido jugó por debajo de su nivel ({tot:+.0f} puntos entre saque y resto).")
        if ult and ult["prob"] is not None:
            if ult["gana"] and ult["prob"] < 45:
                frases.append(f"Viene de ganar sin ser favorito (las casas le daban un {ult['prob']}%).")
            elif not ult["gana"] and ult["prob"] > 55:
                frases.append(f"Viene de perder siendo favorito ({ult['prob']}%).")
    else:
        ant = (rend or {}).get("ant")
        if ant:
            d = ant["dias"]
            frases.append(f"{nombre} no ha jugado en los últimos 7 días (último partido hace {d} días, en {ant['torneo']})"
                          + ("; puede faltarle ritmo." if d > 28 else "."))
    # Físico
    fis = []
    for m in (rend or {}).get("mto") or []:
        fis.append(f"🚩 pidió atención médica (MTO) el {m[0][8:10]}/{m[0][5:7]} en {m[1]}" + (f" ({m[4]} en la temporada)" if m[4] else ""))
    for mot in perf.get("motivos", []):
        if "MTO" not in mot and "nivel" not in mot:
            fis.append(mot)
    largos = [a for a in lista if a["min"] and a["min"] >= 150 and a["dias"] <= 2]
    if largos:
        fis.append(f"viene de un partido largo ({int(largos[0]['min'])} min hace {largos[0]['dias']} días)")
    if fis:
        frases.append(_re.sub(r"(\d)\.(\d)", r"\1,\2", "Físico: " + "; ".join(fis) + "."))
    return " ".join(frases)


def forma_num(rend):
    """Puntuación de forma de la semana entre -2 y +2 (0 = en su nivel) y nº de partidos de la semana.
    Cada partido de la semana se compara con su DR habitual en partidos con el mismo resultado (victorias con victorias,
    derrotas con derrotas). Así no sale "en forma" solo por haber ganado: quien sigue vivo en el cuadro siempre ha ganado.
    Una atención médica (MTO) en los últimos 14 días resta 0,7."""
    if (rend or {}).get("itf_n"):  # viene de ITF: la semana de la app está incompleta
        return 0.0, 0
    sem = (rend or {}).get("sem")
    if not sem:
        return 0.0, 0
    d = forma_dr(rend)
    s = max(-2, min(2, d[0] / 0.25)) if d else 0.0
    if (rend or {}).get("mto"):
        s -= 0.7
    return round(max(-2, min(2, s)), 2), sem["g"] + sem["p"]


def forma_dr(rend):
    """(diferencia media de DR frente a lo habitual con el mismo resultado, DR medio semana, DR habitual) o None."""
    drs = (rend or {}).get("dr") or {}
    par = [(a["dr"], drs.get("gana") if a["gana"] else drs.get("pierde")) for a in (rend or {}).get("sem_det") or []
           if a.get("dr") is not None]
    par = [(x, b) for x, b in par if b]
    if not par:
        return None
    return (sum(x - b for x, b in par) / len(par), sum(x for x, _ in par) / len(par), sum(b for _, b in par) / len(par))


def etiqueta_forma(sc, n):
    if not n:
        return "sin partidos esta semana"
    return ("🔥 en gran momento" if sc >= 0.9 else "👍 en buena forma" if sc >= 0.35 else
            "➖ en su nivel" if sc > -0.35 else "📉 en mal momento")


def h2h(id1, id2):
    """(victorias de id1, victorias de id2) desde 2025."""
    f = ficha(id1)
    l = [p for p in (f or {}).get("partidos", []) if p[6] == id2 and p[12] != "walkover"]
    g = sum(p[10] for p in l)
    return g, len(l) - g


def _forma(nombre, perf, rend):
    """Etiqueta clara de cómo llega el jugador esta semana."""
    sem = (rend or {}).get("sem")
    drs = (rend or {}).get("dr") or {}
    fis = []
    for m in (rend or {}).get("mto") or []:
        fis.append(f"🚩 MTO el {m[0][8:10]}/{m[0][5:7]}")
    for mot in perf.get("motivos", []):
        if "MTO" not in mot and "nivel" not in mot:
            fis.append("⚠️ " + mot)
    if not sem:
        ant = (rend or {}).get("ant")
        d = ant["dias"] if ant else None
        txt = "sin partidos esta semana" + (f" (último hace {d} días)" if d is not None else "")
        if d is not None and d > 28:
            txt += " → posible falta de ritmo"
        return _re.sub(r"(\d)\.(\d)", r"\1,\2", txt + (" · " + " · ".join(fis) if fis else ""))
    dsem, dhis = drs.get("semana"), drs.get("historico")
    ddr = (dsem - dhis) if (dsem is not None and dhis) else 0
    vs = sem["vs"] or 0
    g, p = sem["g"], sem["p"]
    etq = etiqueta_forma(*forma_num(rend))
    datos = [f"{g}-{p} ({_n(sem['min'] / 60)} h en pista)"]
    fd = forma_dr(rend)
    if fd:
        datos.append(f"DR {_n(fd[1], 2)} (lo habitual en él con esos resultados: {_n(fd[2], 2)})")
    if sem["vs"] is not None and abs(sem["vs"]) >= 0.3:
        datos.append(f"{sem['vs']:+.1f} victorias sobre lo que esperaban las casas".replace(".", ","))
    return _re.sub(r"(\d)\.(\d)", r"\1,\2", f"{etq} — " + ", ".join(datos) + (" · " + " · ".join(fis) if fis else ""))


def _yield(f, cuota):
    """Rentabilidad histórica apostando al jugador a cuotas parecidas (±20%) a las de este partido."""
    if not f or not cuota:
        return None
    lo, hi = cuota / 1.2, cuota * 1.2
    sel = [p for p in f["partidos"] if p[12] == "completo" and len(p) > 18 and p[18] and lo <= p[18] <= hi]
    if not sel:
        return {"n": 0, "lo": lo, "hi": hi}
    gan = sum((p[18] - 1) if p[10] else -1 for p in sel)
    return {"n": len(sel), "g": sum(p[10] for p in sel), "y": gan / len(sel), "lo": lo, "hi": hi}


def lectura(an, rA, rB, rf, mk, vel, sup):
    """Lectura corta y clara: quién es mejor para el mercado, cómo llegan, cara a cara y yield. Lista de (título, texto)."""
    if not an:
        return []
    A, B = an["A"], an["B"]
    nsup = "pista dura cubierta" if sup == "cubierta" else sup
    out = []
    # 1. Para el mercado, ¿quién es mejor en estas condiciones?
    dif = A["val_sup"] - B["val_sup"]
    if abs(dif) < 25:
        t = f"Igualados en {nsup}: {A['nombre']} {A['val_sup']} y {B['nombre']} {B['val_sup']} (prácticamente 50-50)."
    else:
        mej, peo = (A, B) if dif > 0 else (B, A)
        pb = an["base"] if dif > 0 else 1 - an["base"]
        grado = "ligeramente mejor" if abs(dif) < 75 else "mejor" if abs(dif) < 150 else "claramente mejor"
        t = f"{mej['nombre']} es {grado} en {nsup}: {mej['val_sup']} frente a {peo['val_sup']} → {pb:.0%} - {1 - pb:.0%}."
    tend = [f"{j['nombre']} {'sube' if j['t30'] > 0 else 'baja'} {abs(j['t30'])} puntos en 30 días"
            for j in (A, B) if j["t30"] is not None and abs(j["t30"]) >= 25]
    if tend:
        t += " Tendencia: " + "; ".join(tend) + "."
    if vel is not None and abs(vel) >= 1.5:
        t += f" Pista {'rápida' if vel > 0 else 'lenta'} ({_n(vel)})."
    out.append(("Para el mercado", t))
    # 2. Cómo llegan
    out.append((f"{A['nombre']} esta semana", _forma(A["nombre"], A, rA)))
    out.append((f"{B['nombre']} esta semana", _forma(B["nombre"], B, rB)))
    # 3. Cara a cara
    fA, fB = ficha(an.get("id1")), ficha(an.get("id2"))
    h2h = [p for p in (fA or {}).get("partidos", []) if p[6] == an.get("id2") and p[12] != "walkover"]
    if h2h:
        g = sum(p[10] for p in h2h)
        u = h2h[0]
        lider = f"{A['nombre']} gana {g}-{len(h2h) - g}" if g > len(h2h) - g else \
            f"{B['nombre']} gana {len(h2h) - g}-{g}" if g < len(h2h) - g else f"empate {g}-{g}"
        t = (f"{lider} desde 2025. Último: {u[0][8:10]}/{u[0][5:7]}/{u[0][2:4]} en {u[1]} ({SUPN.get(u[3], u[3])}), "
             f"ganó {A['nombre'] if u[10] else B['nombre']} {u[11] if u[10] else _girar(u[11])}.")
    else:
        t = "Sin enfrentamientos desde 2025."
    out.append(("Cara a cara", t))
    return out


def _y(lista):
    """lista de (resultado 1/0/0.5 push, cuota) -> dict con n, aciertos y yield"""
    lista = [x for x in lista if x[1]]
    if not lista:
        return {"n": 0}
    g = sum((o - 1) if r == 1 else 0 if r == 0.5 else -1 for r, o in lista)
    return {"n": len(lista), "g": sum(1 for r, _ in lista if r == 1), "y": g / len(lista)}


def yields(id_j, cuota, linea_hcp, linea_tot, tol=1.5):
    """Yield histórico del jugador: ganador a cuotas parecidas (±20%), su hándicap con línea parecida (±tol)
    y el más/menos de juegos de sus partidos con línea de total parecida (±tol)."""
    f = ficha(id_j)
    if not f:
        return None
    ps = [p for p in f["partidos"] if p[12] == "completo" and len(p) > 20]
    out = {"gan": _y([(p[10], p[18]) for p in ps if cuota and p[18] and cuota / 1.2 <= p[18] <= cuota * 1.2]) if cuota else {"n": 0}}
    if linea_hcp is not None:
        sel = [p for p in ps if p[19] and p[19][0] is not None and abs(p[19][0] - linea_hcp) <= tol]
        res = lambda p: (lambda d: 1 if d > 0 else 0.5 if d == 0 else 0)(p[20][0] - p[20][1] + p[19][0])
        out["hcp"] = _y([(res(p), p[19][1]) for p in sel])
    if linea_tot is not None:
        sel = [p for p in ps if p[19] and p[19][2] is not None and abs(p[19][2] - linea_tot) <= tol]
        tot = lambda p: sum(p[20])
        out["mas"] = _y([(1 if tot(p) > p[19][2] else 0.5 if tot(p) == p[19][2] else 0, p[19][3]) for p in sel])
        out["menos"] = _y([(1 if tot(p) < p[19][2] else 0.5 if tot(p) == p[19][2] else 0, p[19][4]) for p in sel])
    return out


def _girar(res):
    out = []
    for t in res.split():
        if t in ("RET", "W/O"):
            out.append(t); continue
        tb = t[t.index("("):] if "(" in t else ""
        a, _, b = t.split("(")[0].partition("-")
        out.append(f"{b}-{a}{tb}")
    return " ".join(out)
