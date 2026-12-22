"""Genera las fichas de jugador para la web (docs/jugadores/).

- docs/jugadores/indice.json: lista para el buscador [id, nombre, país, sexo, Elo, ranking, último partido, partidos].
- docs/jugadores/<id>.json: ficha completa (perfil, evolución del Elo, todos sus partidos de 2025-2026 con
  estadísticas, saque/resto corregido por rival y retiradas).
Solo se reescriben los archivos que cambian.
"""
import csv, json, sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import elo

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "docs" / "jugadores"
SEXO = {"atp": "hombres", "challenger-men": "hombres", "wta": "mujeres", "challenger-women": "mujeres"}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def mercado_jugador(rec, gana):
    """[línea de hándicap del jugador, su cuota, línea de total, cuota más, cuota menos] o None."""
    if not rec:
        return None
    soy1 = rec["g1"] == gana  # el jugador es el "player1" de las cuotas
    h = rec.get("hcp"); t = rec.get("tot")
    hl = ho = None
    if h:
        hl, ho = (h[0], h[1]) if soy1 else (-h[0], h[2])
    return [hl, ho, t[0] if t else None, t[1] if t else None, t[2] if t else None]


def minutos(x):
    m = num(x)
    return m if m is not None and 15 <= m <= 420 else None


def girar(res):
    """Marcador del ganador -> del perdedor ('6-4 7-6(5)' -> '4-6 6-7(5)')."""
    if res in ("W/O", ""):
        return res
    out = []
    for t in res.split():
        if t == "RET":
            out.append(t); continue
        tb = ""
        if "(" in t:
            t, tb = t[:t.index("(")], t[t.index("("):]
        a, _, b = t.partition("-")
        out.append(f"{b}-{a}{tb}")
    return " ".join(out)


def stats(f, lado):
    """Estadísticas del jugador (lado 'w' o 'l') en el partido."""
    o = "l" if lado == "w" else "w"
    g = lambda k: num(f.get(f"{lado}_{k}"))
    r = lambda k: num(f.get(f"{o}_{k}"))
    sv, rsv = g("svpt"), r("svpt")
    if not sv or not rsv:
        return None
    spw = (g("1stWon") + g("2ndWon")) / sv
    rpw = 1 - (r("1stWon") + r("2ndWon")) / rsv
    p1 = g("1stIn") / sv if g("1stIn") is not None else None
    w1 = g("1stWon") / g("1stIn") if g("1stIn") else None
    w2 = g("2ndWon") / (sv - g("1stIn")) if g("1stIn") is not None and sv - g("1stIn") > 0 else None
    return [round(spw * 100, 1), round(rpw * 100, 1), int(g("ace") or 0), int(g("df") or 0),
            None if p1 is None else round(p1 * 100), None if w1 is None else round(w1 * 100),
            None if w2 is None else round(w2 * 100),
            int(g("bpSaved") or 0), int(g("bpFaced") or 0),
            int((r("bpFaced") or 0) - (r("bpSaved") or 0)), int(r("bpFaced") or 0),
            int(g("SvGms") or 0), int(r("SvGms") or 0)]


def prob_mercado(f, gana):
    a, b = num(f.get("cuota_cierre_ganador")), num(f.get("cuota_cierre_perdedor"))
    if not a or not b or a <= 1 or b <= 1:
        return None
    q = (1 / a) / (1 / a + 1 / b)
    return round((q if gana else 1 - q) * 100)


def lineas_mercado():
    """Línea principal (la más igualada al cierre) de hándicap y total de juegos de cada partido, con cuotas medias.
    Fuente: datos/cuotas/*_GB.csv.gz. Devuelve {match_id: {"p1": nombre jugador1, "g1": jugador1 ganó,
    "hcp": (línea jugador1, cuota jugador1, cuota jugador2), "tot": (línea, cuota más, cuota menos)}}"""
    import glob, gzip
    out = {}
    pares = defaultdict(dict)
    for ruta in sorted(glob.glob(str(RAIZ / "datos" / "cuotas" / "*_GB.csv.gz"))):
        with gzip.open(ruta, "rt", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["ambito"] != "FULL_TIME" or r["tipo_linea"] != "GAMES" or r["mercado"] not in ("OVER_UNDER", "ASIAN_HANDICAP"):
                    continue
                o = num(r["media_cierre"])
                if not o or o <= 1 or int(r["n_casas"] or 0) < 2:
                    continue
                d = pares[r["match_id"]]
                d.setdefault("_g1", r["ganador"] == "player1")
                d[(r["mercado"], float(r["linea"]), r["seleccion"])] = o
    for mid, d in pares.items():
        rec = {"g1": d.pop("_g1")}
        cand = [(abs(o - d[("OVER_UNDER", L, "under")]), L, o, d[("OVER_UNDER", L, "under")])
                for (m, L, sel), o in d.items() if m == "OVER_UNDER" and sel == "over" and ("OVER_UNDER", L, "under") in d]
        if cand:
            rec["tot"] = min(cand)[1:]
        cand = [(abs(o - d[("ASIAN_HANDICAP", -L, "player2")]), L, o, d[("ASIAN_HANDICAP", -L, "player2")])
                for (m, L, sel), o in d.items() if m == "ASIAN_HANDICAP" and sel == "player1" and ("ASIAN_HANDICAP", -L, "player2") in d]
        if cand:
            rec["hcp"] = min(cand)[1:]
        out[mid] = rec
    return out


def main():
    filas = elo.leer_partidos()
    _, pred = elo.calcular(filas)
    LM = lineas_mercado()
    pre = {p["match_id"]: p for p in pred}
    tabla = json.load(open(RAIZ / "datos" / "elo" / "elo.json", encoding="utf-8"))
    sr = json.load(open(RAIZ / "datos" / "saque_resto" / "saque_resto.json", encoding="utf-8"))
    vel = sr.get("torneos", {})
    actual = {j["id"]: (sx, j) for sx, lista in tabla.items() for j in lista}
    hoy = max(f["fecha"] for f in filas)
    limite = (date.fromisoformat(hoy) - timedelta(days=540)).isoformat()

    partidos = defaultdict(list)
    hist = defaultdict(list)
    for f in filas:
        p = pre.get(f["match_id"])
        sx = SEXO[f["tour"]]
        for lado, gana in (("ganador", True), ("perdedor", False)):
            pid = f[f"{lado}_id"]; rival = "perdedor" if gana else "ganador"
            res = f["resultado"] if gana else girar(f["resultado"])
            elo_rival = (p["vmp_pre"] if gana else p["vmg_pre"]) if p else None
            elo_prob = (p["prob_vm_ganador"] if gana else round(1 - p["prob_vm_ganador"], 4)) if p else None
            v = vel.get(f"{sx}|{f['torneo']}")
            partidos[pid].append([f["fecha"], f["torneo"], f["tour"], f.get("superficie", ""), f.get("indoor", ""),
                                  f.get("ronda", ""), f[f"{rival}_id"], f[rival], elo_rival, f[f"{rival}_rank"],
                                  1 if gana else 0, res, f.get("estado", ""), minutos(f.get("minutos")),
                                  prob_mercado(f, gana), None if elo_prob is None else round(elo_prob * 100),
                                  stats(f, "w" if gana else "l"), v,
                                  num(f.get("cuota_cierre_ganador" if gana else "cuota_cierre_perdedor")),
                                  mercado_jugador(LM.get(f["match_id"]), gana),
                                  [int(f["juegos_ganador"] or 0), int(f["juegos_perdedor"] or 0)] if gana else
                                  [int(f["juegos_perdedor"] or 0), int(f["juegos_ganador"] or 0)],
                                  num(f.get("cuota_apertura_ganador" if gana else "cuota_apertura_perdedor")),
                                  f["match_id"], f.get("pais_torneo", "")])
            if p:
                hist[pid].append([f["fecha"], p["vmg_post"] if gana else p["vmp_post"], p["eg_post"] if gana else p["ep_post"]])
    mtos = defaultdict(list)
    ruta_mto = RAIZ / "datos" / "mto" / "mto.csv"
    if ruta_mto.exists():
        with open(ruta_mto, newline="", encoding="utf-8") as fh:
            for x in csv.DictReader(fh):
                if x["jugador_id"]:
                    mtos[x["jugador_id"]].append([x["fecha"], x["torneo"] or x["evento"], x["marcador"],
                                                  int(x["minutos"]) if x["minutos"] else None,
                                                  int(x["mtos_temporada"]) if x["mtos_temporada"].isdigit() else None])
    # Partidos ITF (datos/itf/): solo para ver la actividad real; no entran en Elo, valoración ni modelos.
    itf = defaultdict(list)
    for ruta in sorted((RAIZ / "datos" / "itf").glob("*.csv")):
        with open(ruta, newline="", encoding="utf-8") as fh:
            for f in csv.DictReader(fh):
                if f["fecha"] < limite:
                    continue
                for lado, gana in (("ganador", True), ("perdedor", False)):
                    pid = f[f"{lado}_id"]; rival = "perdedor" if gana else "ganador"
                    res = f["resultado"] if gana else girar(f["resultado"])
                    itf[pid].append([f["fecha"], f["torneo"], f["tour"], f.get("superficie", ""), f.get("indoor", ""),
                                     f.get("ronda", ""), f[f"{rival}_id"], f[rival], None, f[f"{rival}_rank"],
                                     1 if gana else 0, res, f.get("estado", ""), minutos(f.get("minutos")),
                                     prob_mercado(f, gana), None, None, None,
                                     num(f.get("cuota_cierre_ganador" if gana else "cuota_cierre_perdedor")), None,
                                     [int(f["juegos_ganador"] or 0), int(f["juegos_perdedor"] or 0)] if gana else
                                     [int(f["juegos_perdedor"] or 0), int(f["juegos_ganador"] or 0)],
                                     num(f.get("cuota_apertura_ganador" if gana else "cuota_apertura_perdedor")),
                                     f["match_id"], f.get("pais_torneo", "")])
    SALIDA.mkdir(parents=True, exist_ok=True)
    import nombres
    import saber as SB
    ENL = nombres.enlaces()
    try:
        TB = SB.tabla(max(date.today(), date.fromisoformat(hoy)))
    except Exception as ex:
        print("Aviso ranking en vivo:", type(ex).__name__, ex)
        TB = {}
    OF = SB._j("oficial.json", {}).get("j", {})
    indice, escritos = [], 0
    for pid, (sx, j) in actual.items():
        ps = partidos.get(pid, [])
        if pid in OF:
            j = dict(j, ranking=str(OF[pid]))   # el de Flashscore es el del día de su último partido
        if not ps or ps[-1][0] < limite:
            continue
        sr_j = sr.get(sx, {}).get("jugadores", {}).get(pid)
        cols = sr.get(sx, {}).get("columnas", [])
        ficha = {
            "id": pid, "enl": ENL.get(pid), "nombre": j["nombre"], "pais": j["pais"], "sexo": sx, "ranking": j["ranking"],
            "val": j["valoracion"], "val_dura": j["val_dura"], "val_tierra": j["val_tierra"], "val_hierba": j["val_hierba"],
            "partidos_con_cuota": j["partidos_con_cuota"],
            "elo": j["elo"], "elo_dura": j["elo_dura"], "elo_tierra": j["elo_tierra"], "elo_hierba": j["elo_hierba"],
            "partidos_elo": j["partidos"], "partidos_sup": [j["partidos_dura"], j["partidos_tierra"], j["partidos_hierba"]],
            "provisional": j["provisional"] == "sí", "retiradas": j["retiradas_recientes"],
            "saque_resto": dict(zip(cols, sr_j)) if sr_j else None,
            "media_saque": sr.get(sx, {}).get("media_superficie"),
            "elo_hist": hist.get(pid, []),
            "mto": sorted(mtos.get(pid, []), reverse=True),
            "partidos": ps[::-1],
            "itf": sorted(itf.get(pid, []), key=lambda x: x[0], reverse=True),
        }
        try:
            ficha["rk"] = TB.get(pid)
            ficha["mas"] = SB.todo(pid, ficha["partidos"], ficha["itf"], date.fromisoformat(hoy) if date.today() < date.fromisoformat(hoy) else date.today())
        except Exception as ex:
            print("Aviso saber:", pid, type(ex).__name__, ex)
        ruta = SALIDA / f"{pid}.json"
        txt = json.dumps(ficha, ensure_ascii=False, separators=(",", ":"))
        if not ruta.exists() or ruta.read_text(encoding="utf-8") != txt:
            ruta.write_text(txt, encoding="utf-8"); escritos += 1
        h = hist.get(pid, [])
        def cambio(d):
            if not h:
                return None
            lim = (date.fromisoformat(hoy) - timedelta(days=d)).isoformat()
            antes = [x for x in h if x[0] < lim]
            return h[-1][1] - (antes[-1][1] if antes else h[0][1])
        indice.append([pid, j["nombre"], j["pais"], sx, j["valoracion"], j["ranking"], ps[-1][0], j["partidos"], j["elo"], ps[-1][1],
                       j["val_dura"], j["val_tierra"], j["val_hierba"], cambio(30), cambio(90), 1 if j["provisional"] == "sí" else 0,
                       ps[-1][2]])
    indice.sort(key=lambda x: -x[4])
    (SALIDA / "indice.json").write_text(json.dumps({"actualizado": hoy, "jugadores": indice}, ensure_ascii=False,
                                                   separators=(",", ":")), encoding="utf-8")
    if TB:
        (RAIZ / "docs" / "datos" / "ranking.json").write_text(json.dumps({"hoy": hoy, "j": TB}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(indice)} fichas ({escritos} actualizadas)")


if __name__ == "__main__":
    main()
