"""Elo propio de tenis a partir de datos/partidos/*.csv.

- Hombres (ATP + Challenger) y mujeres (WTA + WTA 125) por separado.
- Un Elo general y uno por superficie (dura, tierra, hierba). La pista cubierta cuenta como dura.
- K variable (como FiveThirtyEight): baja a medida que el jugador acumula partidos.
- Margen de victoria opcional: el resultado no es solo 1/0, también cuenta la proporción de juegos.
- Arranque: los jugadores nuevos empiezan según su ranking en su primer partido (si lo hay).
- Walkovers y retiradas no cuentan para el Elo.

Genera:
  datos/elo/elo_hombres.csv, datos/elo/elo_mujeres.csv  (tabla actual)
  datos/elo/elo.json                                    (lo mismo, para la calculadora)
  datos/elo/predicciones.csv                            (probabilidad antes de cada partido, para la validación)
"""
import csv, json, math, os, sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "datos" / "elo"
SEXO = {"atp": "hombres", "challenger-men": "hombres", "wta": "mujeres", "challenger-women": "mujeres"}
SUPERFICIES = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}

# Parámetros (se ajustan con la validación)
P = dict(
    K_BASE=float(os.environ.get("K_BASE", 200)), K_DESPL=5, K_EXP=0.4,
    PESO_MOV=float(os.environ.get("PESO_MOV", 0.8)),    # 0 = solo gana/pierde; 0.8 = 20% victoria + 80% juegos (lo mejor en la validación)
    ESCALA_MOV=float(os.environ.get("ESCALA_MOV", 4.0)),  # sensibilidad a la proporción de juegos
    K_SUP=1.0,                                            # K del Elo de superficie respecto al general
    PROVISIONAL=15,
    # Valoración de mercado: se ajusta a lo que daban las casas (cuota de cierre), 90% mercado + 10% resultado
    VM_K=250 * 0.7, VM_KN=8, VM_KSUP=60, VM_RES=0.1, VM_K_SIN_CUOTA=100 * 0.7,
)


def elo_inicial(rank):
    """Elo de arranque según el ranking del primer partido (ajustado con los datos)."""
    try:
        r = float(rank)
    except (TypeError, ValueError):
        return 1450.0
    if r <= 0:
        return 1450.0
    return max(1300.0, min(2100.0, 1850.0 - 150.0 * math.log10(r)))


def prob(a, b):
    return 1.0 / (1.0 + 10 ** ((b - a) / 400.0))


def k(n):
    return P["K_BASE"] / (n + P["K_DESPL"]) ** P["K_EXP"]


def resultado(f):
    """Puntuación del ganador entre 0,5 y 1 (1 = paliza, cerca de 0,5 = muy ajustado)."""
    try:
        jg, jp = int(f["juegos_ganador"]), int(f["juegos_perdedor"])
    except (ValueError, KeyError):
        return 1.0
    if jg + jp == 0:
        return 1.0
    cuota = jg / (jg + jp)                      # ~0,52 en un partido igualado, ~0,75 en un 6-2 6-2
    mov = 1.0 / (1.0 + math.exp(-P["ESCALA_MOV"] * (cuota - 0.5) * 4))
    return (1 - P["PESO_MOV"]) * 1.0 + P["PESO_MOV"] * mov


def leer_partidos():
    filas = []
    for ruta in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        with open(ruta, newline="", encoding="utf-8") as fh:
            filas += list(csv.DictReader(fh))
    filas = [f for f in filas if f.get("tour") in SEXO and f.get("ganador_id") and f.get("perdedor_id")]
    orden_ronda = {"Q1": 0, "Q2": 1, "Q3": 2, "1/64-finals": 3, "1/32-finals": 4, "1/16-finals": 5,
                   "1/8-finals": 6, "Quarter-finals": 7, "Semi-finals": 8, "Final": 9}
    filas.sort(key=lambda f: (f["fecha"], orden_ronda.get(f.get("ronda", ""), 5), f["match_id"]))
    return filas


class Jugador:
    __slots__ = ("nombre", "pais", "elo", "n", "sup", "nsup", "ultimo", "rank", "tour", "retiradas", "vm", "vsup", "nvm", "ncuota")

    def __init__(self, nombre, pais, elo0):
        self.nombre, self.pais, self.elo, self.n = nombre, pais, elo0, 0
        self.sup = {s: elo0 for s in ("dura", "tierra", "hierba")}
        self.nsup = {s: 0 for s in ("dura", "tierra", "hierba")}
        self.ultimo, self.rank, self.tour, self.retiradas = "", "", "", []
        self.vm, self.vsup, self.nvm, self.ncuota = elo0, {s: 0.0 for s in ("dura", "tierra", "hierba")}, 0, 0


def elo_combinado(j, sup):
    """Mezcla general + superficie: con pocos partidos en la superficie pesa más el general."""
    if sup not in j.sup:
        return j.elo
    w = 0.5 * min(1.0, j.nsup[sup] / 20.0)
    return (1 - w) * j.elo + w * j.sup[sup]


def vm_sup(j, sup):
    return j.vm + (j.vsup.get(sup, 0.0) if sup else 0.0)


def q_mercado(f):
    try:
        a, b = float(f["cuota_cierre_ganador"]), float(f["cuota_cierre_perdedor"])
        if a > 1 and b > 1:
            return (1 / a) / (1 / a + 1 / b)
    except (ValueError, KeyError, TypeError):
        pass
    return None


def actualizar_vm(g, p, sup, f):
    """Valoración de mercado: acerca la diferencia entre los dos a lo que decían las casas."""
    e = prob(vm_sup(g, sup), vm_sup(p, sup))
    q = q_mercado(f)
    completo = f.get("estado") == "completo"
    if q is None:
        if not completo:
            return
        t, k = 1.0, P["VM_K_SIN_CUOTA"]
    else:
        t, k = ((1 - P["VM_RES"]) * q + P["VM_RES"] * 1.0) if completo else q, P["VM_K"]
        g.ncuota += 1; p.ncuota += 1
    err = t - e
    g.vm += k * (1 + P["VM_KN"] / (g.nvm + 1)) * err
    p.vm -= k * (1 + P["VM_KN"] / (p.nvm + 1)) * err
    if sup:
        g.vsup[sup] += P["VM_KSUP"] * err
        p.vsup[sup] -= P["VM_KSUP"] * err
    g.nvm += 1; p.nvm += 1


def calcular(filas):
    jug = {"hombres": {}, "mujeres": {}}
    pred = []
    for f in filas:
        sexo = SEXO[f["tour"]]
        tabla = jug[sexo]
        for lado in ("ganador", "perdedor"):
            pid = f[f"{lado}_id"]
            if pid not in tabla:
                tabla[pid] = Jugador(f[lado], f[f"{lado}_pais"], elo_inicial(f[f"{lado}_rank"]))
            j = tabla[pid]
            j.nombre = f[lado] or j.nombre
            if f[f"{lado}_rank"]:
                j.rank = f[f"{lado}_rank"]
        g, p = tabla[f["ganador_id"]], tabla[f["perdedor_id"]]
        sup = SUPERFICIES.get(f.get("superficie", ""), "")
        estado = f.get("estado", "completo")
        if estado == "retirada":
            p.retiradas.append(f["fecha"])
        if estado == "walkover":
            p.retiradas.append(f["fecha"] + " W/O")
            continue
        eg, ep = elo_combinado(g, sup), elo_combinado(p, sup)
        vg, vp = vm_sup(g, sup), vm_sup(p, sup)
        pg = prob(eg, ep)
        pred.append({"match_id": f["match_id"], "ganador_id": f["ganador_id"], "perdedor_id": f["perdedor_id"],
                     "eg_pre": round(g.elo), "ep_pre": round(p.elo), "eg_post": round(g.elo), "ep_post": round(p.elo), "fecha": f["fecha"], "tour": f["tour"], "superficie": sup,
                     "ronda": f.get("ronda", ""), "estado": estado,
                     "ganador": g.nombre, "perdedor": p.nombre, "elo_ganador": round(eg), "elo_perdedor": round(ep),
                     "n_ganador": g.n, "n_perdedor": p.n, "prob_ganador": round(pg, 4),
                     "vm_ganador": round(vg), "vm_perdedor": round(vp), "prob_vm_ganador": round(prob(vg, vp), 4),
                     "vmg_pre": round(g.vm), "vmp_pre": round(p.vm), "vmg_post": round(g.vm), "vmp_post": round(p.vm),
                     "cuota_cierre_ganador": f.get("cuota_cierre_ganador", ""),
                     "cuota_cierre_perdedor": f.get("cuota_cierre_perdedor", ""),
                     "cuota_apertura_ganador": f.get("cuota_apertura_ganador", ""),
                     "cuota_apertura_perdedor": f.get("cuota_apertura_perdedor", ""),
                     "mejor_cuota_ganador": f.get("mejor_cuota_ganador", ""),
                     "mejor_cuota_perdedor": f.get("mejor_cuota_perdedor", ""),
                     "juegos_ganador": f.get("juegos_ganador", ""), "juegos_perdedor": f.get("juegos_perdedor", "")})
        actualizar_vm(g, p, sup, f)
        pred[-1]["vmg_post"], pred[-1]["vmp_post"] = round(g.vm), round(p.vm)
        if estado == "retirada":
            for j in (g, p):
                j.ultimo = f["fecha"]
            continue
        s = resultado(f)
        # Elo general
        e = prob(g.elo, p.elo)
        g.elo += k(g.n) * (s - e)
        p.elo -= k(p.n) * (s - e)
        # Elo de superficie
        if sup:
            e2 = prob(g.sup[sup], p.sup[sup])
            g.sup[sup] += P["K_SUP"] * k(g.nsup[sup]) * (s - e2)
            p.sup[sup] -= P["K_SUP"] * k(p.nsup[sup]) * (s - e2)
            g.nsup[sup] += 1; p.nsup[sup] += 1
        pred[-1]["eg_post"], pred[-1]["ep_post"] = round(g.elo), round(p.elo)
        for j in (g, p):
            j.n += 1
            j.ultimo = f["fecha"]
            j.tour = f["tour"]
    return jug, pred


def guardar(jug, pred):
    SALIDA.mkdir(parents=True, exist_ok=True)
    cab = ["id", "nombre", "pais", "valoracion", "val_dura", "val_tierra", "val_hierba", "partidos_con_cuota",
           "elo", "elo_dura", "elo_tierra", "elo_hierba", "partidos",
           "partidos_dura", "partidos_tierra", "partidos_hierba", "provisional", "ultimo_partido",
           "ultimo_circuito", "ranking", "retiradas_recientes"]
    todo = {}
    for sexo, tabla in jug.items():
        filas = []
        for pid, j in tabla.items():
            filas.append([pid, j.nombre, j.pais, round(j.vm), round(vm_sup(j, "dura")), round(vm_sup(j, "tierra")),
                          round(vm_sup(j, "hierba")), j.ncuota, round(j.elo), round(j.sup["dura"]), round(j.sup["tierra"]),
                          round(j.sup["hierba"]), j.n, j.nsup["dura"], j.nsup["tierra"], j.nsup["hierba"],
                          "sí" if j.n < P["PROVISIONAL"] else "no", j.ultimo, j.tour, j.rank,
                          " | ".join(j.retiradas[-3:])])
        filas.sort(key=lambda x: -x[3])  # ordenado por valoración de mercado
        with open(SALIDA / f"elo_{sexo}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(cab); w.writerows(filas)
        todo[sexo] = [dict(zip(cab, x)) for x in filas]
    with open(SALIDA / "elo.json", "w", encoding="utf-8") as fh:
        json.dump(todo, fh, ensure_ascii=False, separators=(",", ":"))
    if pred:
        with open(SALIDA / "predicciones.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(pred[0].keys())); w.writeheader(); w.writerows(pred)


def main():
    filas = leer_partidos()
    jug, pred = calcular(filas)
    if "--sin-guardar" not in sys.argv:
        guardar(jug, pred)
    print(f"{len(filas)} partidos -> hombres {len(jug['hombres'])} jugadores, mujeres {len(jug['mujeres'])} jugadoras")
    return jug, pred


if __name__ == "__main__":
    main()
