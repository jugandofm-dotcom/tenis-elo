"""Saque y resto de cada jugador, corregidos por la calidad del rival, por superficie y con más peso a lo reciente.
También calcula la velocidad propia de cada torneo (cuántos puntos de saque se ganan allí de más o de menos).

- Ventana: últimas 52 semanas desde el último partido de los datos. Peso que se reduce a la mitad cada 6 meses.
- Corrección por rival: a cada partido se le suma lo bueno o malo que es el rival restando (o sacando)
  respecto a la media del circuito; se repite varias veces hasta que se estabiliza.
- Superficie: los valores de cada superficie se mezclan con los generales cuando hay pocos partidos en ella.

Genera datos/saque_resto/jugadores_hombres.csv, jugadores_mujeres.csv, torneos.csv y saque_resto.json
"""
import csv, json, math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "datos" / "saque_resto"
SEXO = {"atp": "hombres", "challenger-men": "hombres", "wta": "mujeres", "challenger-women": "mujeres"}
SUP = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}
VIDA_MEDIA_DIAS = 182
PRIOR_PUNTOS_SUP = 400      # puntos de saque "ficticios" de la media general al mezclar por superficie
PRIOR_PUNTOS = 300          # encoge a la media del circuito a los jugadores con pocos datos
ITERACIONES = 6


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def leer():
    filas = []
    for ruta in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        with open(ruta, newline="", encoding="utf-8") as fh:
            filas += list(csv.DictReader(fh))
    out = []
    for f in filas:
        if f.get("tour") not in SEXO or f.get("estado") != "completo":
            continue
        v = {k: num(f.get(k)) for k in ("w_svpt", "w_1stWon", "w_2ndWon", "l_svpt", "l_1stWon", "l_2ndWon")}
        if not v["w_svpt"] or not v["l_svpt"] or v["w_svpt"] < 20 or v["l_svpt"] < 20:
            continue
        sw = (v["w_1stWon"] + v["w_2ndWon"]) / v["w_svpt"]
        sl = (v["l_1stWon"] + v["l_2ndWon"]) / v["l_svpt"]
        if not (0.2 < sw < 0.98 and 0.2 < sl < 0.98):
            continue
        out.append(dict(f, _sw=sw, _sl=sl, _nw=v["w_svpt"], _nl=v["l_svpt"]))
    return out


def calcular(partidos):
    if not partidos:
        return {}, []
    fin = max(date.fromisoformat(p["fecha"]) for p in partidos)
    ini = fin - timedelta(days=364)
    resultado, torneos = {}, []
    for sexo in ("hombres", "mujeres"):
        ps = [p for p in partidos if SEXO[p["tour"]] == sexo and date.fromisoformat(p["fecha"]) > ini]
        if not ps:
            continue
        # Observaciones: (jugador al saque, restador, % puntos ganados al saque, puntos, peso, superficie, torneo)
        obs = []
        for p in ps:
            edad = (fin - date.fromisoformat(p["fecha"])).days
            w = 0.5 ** (edad / VIDA_MEDIA_DIAS)
            sup = SUP.get(p.get("superficie", ""), "dura")
            tor = (p["torneo"], p["fecha"][:4], p["tour"])
            obs.append((p["ganador_id"], p["perdedor_id"], p["_sw"], p["_nw"], w, sup, tor))
            obs.append((p["perdedor_id"], p["ganador_id"], p["_sl"], p["_nl"], w, sup, tor))
        media = sum(o[2] * o[3] * o[4] for o in obs) / sum(o[3] * o[4] for o in obs)
        media_sup = {}
        for s in ("dura", "tierra", "hierba"):
            os_ = [o for o in obs if o[5] == s]
            if os_:
                media_sup[s] = sum(o[2] * o[3] * o[4] for o in os_) / sum(o[3] * o[4] for o in os_)
        # Efectos: saque[j] y resto[j] en puntos sobre la media; velocidad[torneo] en puntos
        saque, resto, vel = defaultdict(float), defaultdict(float), defaultdict(float)
        for _ in range(ITERACIONES):
            # saque: residuo frente a media + resto del rival + velocidad
            acc = defaultdict(lambda: [0.0, 0.0])
            for s_, r_, x, n, w, sup, tor in obs:
                base = media_sup.get(sup, media) + vel[tor]
                a = acc[s_]; a[0] += (x - base + resto[r_]) * n * w; a[1] += n * w
            saque = defaultdict(float, {j: a[0] / (a[1] + PRIOR_PUNTOS * 0.3) for j, a in acc.items()})
            acc = defaultdict(lambda: [0.0, 0.0])
            for s_, r_, x, n, w, sup, tor in obs:
                base = media_sup.get(sup, media) + vel[tor]
                a = acc[r_]; a[0] += -(x - base - saque[s_]) * n * w; a[1] += n * w
            resto = defaultdict(float, {j: a[0] / (a[1] + PRIOR_PUNTOS * 0.3) for j, a in acc.items()})
            acc = defaultdict(lambda: [0.0, 0.0])
            for s_, r_, x, n, w, sup, tor in obs:
                base = media_sup.get(sup, media)
                a = acc[tor]; a[0] += (x - base - saque[s_] + resto[r_]) * n; a[1] += n
            vel = defaultdict(float, {t: a[0] / (a[1] + 600) for t, a in acc.items()})
        # Valores por superficie (efecto del jugador en esa superficie, mezclado con el general)
        por_sup = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0, 0.0]))
        npart = defaultdict(set)
        for s_, r_, x, n, w, sup, tor in obs:
            base = media_sup.get(sup, media) + vel[tor]
            a = por_sup[s_][sup]; a[0] += (x - base + resto[r_]) * n * w; a[1] += n * w
            b = por_sup[r_][sup]; b[2] += -(x - base - saque[s_]) * n * w; b[3] += n * w
            npart[s_].add(tor)
        tabla = {}
        for j in set(saque) | set(resto):
            fila = {"saque": media + saque[j], "resto": 1 - media + resto[j], "puntos_saque": 0}
            for s in ("dura", "tierra", "hierba"):
                a = por_sup[j][s]
                ms = media_sup.get(s, media)
                es = (a[0] + saque[j] * PRIOR_PUNTOS_SUP) / (a[1] + PRIOR_PUNTOS_SUP)
                er = (a[2] + resto[j] * PRIOR_PUNTOS_SUP) / (a[3] + PRIOR_PUNTOS_SUP)
                fila[f"saque_{s}"] = ms + es
                fila[f"resto_{s}"] = 1 - ms + er
                fila["puntos_saque"] += a[1]
                fila[f"partidos_{s}"] = round(a[1] / 70)
            tabla[j] = fila
        resultado[sexo] = {"media": media, "media_sup": media_sup, "jugadores": tabla}
        nt = defaultdict(int)
        for o in obs:
            nt[o[6]] += 1
        for t, v in vel.items():
            torneos.append({"sexo": sexo, "torneo": t[0], "año": t[1], "circuito": t[2],
                            "partidos": nt[t] // 2, "velocidad_puntos": round(v * 100, 2)})
    return resultado, torneos


def guardar(res, torneos, nombres):
    SALIDA.mkdir(parents=True, exist_ok=True)
    js = {}
    for sexo, d in res.items():
        cab = ["id", "nombre", "saque", "resto", "saque_dura", "resto_dura", "saque_tierra", "resto_tierra",
               "saque_hierba", "resto_hierba", "partidos_dura", "partidos_tierra", "partidos_hierba"]
        filas = []
        for j, f in d["jugadores"].items():
            filas.append([j, nombres.get(j, "")] + [round(f[c] * 100, 1) if c.startswith(("saque", "resto")) else f[c]
                                                    for c in cab[2:]])
        filas.sort(key=lambda x: -(x[2] + x[3]))
        with open(SALIDA / f"jugadores_{sexo}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(cab); w.writerows(filas)
        js[sexo] = {"media_saque": round(d["media"] * 100, 2),
                    "media_superficie": {k: round(v * 100, 2) for k, v in d["media_sup"].items()},
                    "jugadores": {x[0]: x[2:] for x in filas}, "columnas": cab[2:]}
    torneos.sort(key=lambda t: (t["sexo"], t["torneo"], t["año"]))
    with open(SALIDA / "torneos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(torneos[0].keys())); w.writeheader(); w.writerows(torneos)
    js["torneos"] = {f"{t['sexo']}|{t['torneo']}": t["velocidad_puntos"] for t in torneos}
    with open(SALIDA / "saque_resto.json", "w", encoding="utf-8") as fh:
        json.dump(js, fh, ensure_ascii=False, separators=(",", ":"))


def main():
    ps = leer()
    nombres = {}
    for p in ps:
        nombres[p["ganador_id"]] = p["ganador"]; nombres[p["perdedor_id"]] = p["perdedor"]
    res, tor = calcular(ps)
    guardar(res, tor, nombres)
    for sexo, d in res.items():
        print(f"{sexo}: {len(d['jugadores'])} jugadores, saque medio {d['media']:.1%}, por superficie "
              + ", ".join(f"{k} {v:.1%}" for k, v in d["media_sup"].items()))


if __name__ == "__main__":
    main()
