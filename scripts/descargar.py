"""Descarga diaria de resultados (ATP, Challenger, WTA, WTA 125) desde Apify
(actor crawlplant/flashscore-tennis) y los guarda en datos/partidos/AAAA-MM.csv.

- Pide los últimos DIAS_ATRAS días (por defecto 3) para cubrir días fallidos.
- No duplica: cada partido se identifica por su match_id y se actualiza si cambia.
- Solo guarda partidos terminados (incluidas retiradas y walkovers).
Uso: APIFY_TOKEN=... python scripts/descargar.py   |   python scripts/descargar.py --archivo datos.json
"""
import csv, json, os, sys, urllib.request
from pathlib import Path

ACTOR = "crawlplant~flashscore-tennis"
TOURS = ["atp", "wta", "challenger-men", "challenger-women"]
DIAS_ATRAS = int(os.environ.get("DIAS_ATRAS", "3"))
TOPE_USD = float(os.environ.get("TOPE_USD", "0.25"))
CARPETA = Path(__file__).resolve().parent.parent / "datos" / "partidos"

COLUMNAS = [
    "match_id", "fecha", "tour", "torneo", "pais_torneo", "superficie", "indoor", "estado", "ronda",
    "ganador_id", "ganador", "ganador_pais", "ganador_rank",
    "perdedor_id", "perdedor", "perdedor_pais", "perdedor_rank",
    "resultado", "sets_jugados", "juegos_ganador", "juegos_perdedor", "minutos",
    "w_ace", "w_df", "w_svpt", "w_1stIn", "w_1stWon", "w_2ndWon", "w_SvGms", "w_bpSaved", "w_bpFaced",
    "l_ace", "l_df", "l_svpt", "l_1stIn", "l_1stWon", "l_2ndWon", "l_SvGms", "l_bpSaved", "l_bpFaced",
    "cuota_cierre_ganador", "cuota_cierre_perdedor", "cuota_apertura_ganador", "cuota_apertura_perdedor",
    "mejor_cuota_ganador", "mejor_cuota_perdedor", "n_casas", "nota",
]
ESTADOS = {"finished": "completo", "retired": "retirada", "walkover": "walkover"}


def descargar():
    token = os.environ["APIFY_TOKEN"]
    entrada = {
        "mode": "matches", "dateFrom": f"-{DIAS_ATRAS}", "dateTo": "today",
        "tours": TOURS, "matchType": "singles", "status": "finished",
        "includeStatistics": True, "maxItems": 5000,
    }
    url = (f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items"
           f"?token={token}&format=json&clean=1&timeout=900&maxTotalChargeUsd={TOPE_USD}")
    req = urllib.request.Request(url, data=json.dumps(entrada).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=960) as r:
        return json.load(r)


def _n(x):
    return "" if x is None else x


def fila(r):
    estado = ESTADOS.get(r.get("status"))
    if not estado or r.get("winner") not in ("player1", "player2"):
        return None
    g, p = ("1", "2") if r["winner"] == "player1" else ("2", "1")
    pg, pp = r.get(f"player{g}") or {}, r.get(f"player{p}") or {}
    st = (r.get("statistics") or {}).get("match") or {}

    def s(clave, jug, campo="Won"):
        v = st.get(clave) or {}
        return _n(v.get(f"player{jug}{campo}"))

    def bloque(j):
        bp = st.get("breakPointsSaved") or {}
        return [s("aces", j, ""), s("doubleFaults", j, ""), s("servicePointsWon", j, "Total"),
                s("firstServePointsWon", j, "Total"), s("firstServePointsWon", j),
                s("secondServePointsWon", j), s("serviceGamesWon", j, "Total"),
                _n(bp.get(f"player{j}Won")), _n(bp.get(f"player{j}Total"))]

    sets = r.get("sets") or []
    jg = sum((x.get(f"player{g}") or 0) for x in sets)
    jp = sum((x.get(f"player{p}") or 0) for x in sets)
    o = r.get("odds") or {}
    partes = []
    for x in sets:
        a, b = x.get(f"player{g}"), x.get(f"player{p}")
        if a is None or b is None: continue
        t = ""
        ta, tb = x.get(f"tiebreak{g}"), x.get(f"tiebreak{p}")
        if ta is not None and tb is not None and {a, b} in ({7, 6}, {4, 3}, {1, 0}):
            t = f"({min(ta, tb)})"
        partes.append(f"{a}-{b}{t}")
    res = " ".join(partes)
    if estado == "retirada": res += " RET"
    if estado == "walkover": res = "W/O"
    return dict(zip(COLUMNAS, [
        r["matchId"], r.get("date"), r.get("tour"), r.get("tournament"), _n(r.get("tournamentCountry")),
        _n(r.get("surface")), _n(r.get("indoor")), estado, _n(r.get("round")),
        _n(pg.get("playerId")), _n(pg.get("name")), _n(pg.get("country")), _n(pg.get("rank")),
        _n(pp.get("playerId")), _n(pp.get("name")), _n(pp.get("country")), _n(pp.get("rank")),
        res, len(sets), jg, jp, _n(r.get("durationMinutes")) if isinstance(r.get("durationMinutes"), (int, float)) and 15 <= r["durationMinutes"] <= 420 else "",
        *bloque(g), *bloque(p),
        _n(o.get(f"player{g}Average")), _n(o.get(f"player{p}Average")),
        _n(o.get(f"player{g}OpeningAverage")), _n(o.get(f"player{p}OpeningAverage")),
        _n(o.get(f"player{g}Best")), _n(o.get(f"player{p}Best")), _n(o.get("bookmakerCount")),
        _n(r.get("note")),
    ]))


def guardar(filas):
    CARPETA.mkdir(parents=True, exist_ok=True)
    por_mes = {}
    for f in filas:
        por_mes.setdefault(f["fecha"][:7], []).append(f)
    nuevos = actualizados = 0
    for mes, lista in sorted(por_mes.items()):
        ruta = CARPETA / f"{mes}.csv"
        previos = {}
        if ruta.exists():
            with open(ruta, newline="", encoding="utf-8") as fh:
                previos = {x["match_id"]: x for x in csv.DictReader(fh)}
        for f in lista:
            f = {k: str(v) for k, v in f.items()}
            if f["match_id"] not in previos: nuevos += 1
            elif not f["ronda"]:
                f["ronda"] = previos[f["match_id"]]["ronda"]   # la lista diaria no trae la ronda: no borrar la que ya tenemos
            if f["match_id"] in previos and previos[f["match_id"]] != f: actualizados += 1
            previos[f["match_id"]] = f
        orden = sorted(previos.values(), key=lambda x: (x["fecha"], x["tour"], x["torneo"], x["match_id"]))
        with open(ruta, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNAS)
            w.writeheader(); w.writerows(orden)
    return nuevos, actualizados


def main():
    if "--archivo" in sys.argv:
        datos = json.load(open(sys.argv[sys.argv.index("--archivo") + 1], encoding="utf-8"))
    else:
        datos = descargar()
    if not isinstance(datos, list):
        sys.exit(f"Respuesta inesperada de Apify: {str(datos)[:300]}")
    filas = [f for f in (fila(r) for r in datos) if f]
    nuevos, act = guardar(filas)
    import rondas   # fase de cada partido y ronda deducida
    et = rondas._lee(rondas.ETAPAS, {})
    et.update({r["matchId"]: int("qualif" in (r.get("tournamentStage") or "").lower()) for r in datos if r.get("matchId") and not r.get("round")})
    vistos = {x["match_id"] for p in sorted(CARPETA.glob("*.csv"))[-3:] for x in csv.DictReader(open(p, encoding="utf-8"))}
    rondas.ETAPAS.write_text(json.dumps({k: v for k, v in et.items() if k in vistos}, separators=(",", ":")), encoding="utf-8")
    rondas.main()
    print(f"Recibidos {len(datos)} registros -> {len(filas)} partidos terminados. Nuevos: {nuevos}. Actualizados: {act}.")
    if not filas and os.environ.get("AVISAR_SI_VACIO") == "1":
        sys.exit("AVISO: no ha llegado ningún partido terminado (¿proveedor caído?).")


if __name__ == "__main__":
    main()
