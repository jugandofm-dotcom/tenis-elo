"""Guarda las cuotas de apertura y cierre de todos los mercados principales (para comprobar el modelo).

Mercados: ganador, hándicap de juegos, hándicap de sets, total de juegos, total de sets (partido completo)
y ganador y total de juegos del primer set. Por cada línea guarda: número de casas, media y máximo de apertura,
media y máximo de cierre, y la cuota de Betfair, Betway y William Hill (que también operan en España).

Diario:    APIFY_TOKEN=... python scripts/cuotas.py diario          (partidos terminados de los últimos 2 días, casas GB y ES; una vez al día)
Histórico: APIFY_TOKEN=... python scripts/cuotas.py historico 2026  (torneo a torneo, casas GB)
Salida: datos/cuotas/AAAA-MM_<pais>.csv.gz
"""
import csv, gzip, io, json, os, sys, time, urllib.error, urllib.request
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "datos" / "cuotas"
TOURS = ["atp", "wta", "challenger-men", "challenger-women"]
GUARDAR = {("HOME_AWAY", "FULL_TIME"), ("ASIAN_HANDICAP", "FULL_TIME"), ("OVER_UNDER", "FULL_TIME"),
           ("HOME_AWAY", "FIRST_SET"), ("OVER_UNDER", "FIRST_SET")}
CASAS = ["Betfair", "Betway", "William Hill"]
COLS = ["match_id", "fecha", "tour", "torneo", "jugador1", "jugador2", "ganador", "mercado", "ambito", "tipo_linea",
        "linea", "seleccion", "n_casas", "media_apertura", "max_apertura", "media_cierre", "max_cierre"] + \
       [f"cierre_{c.replace(' ', '_')}" for c in CASAS] + [f"apertura_{c.replace(' ', '_')}" for c in CASAS]


def compactar(r):
    om = r.get("oddsMarkets") or []
    g = defaultdict(list)
    for x in om:
        if (x.get("market"), x.get("scope")) not in GUARDAR:
            continue
        g[(x["market"], x["scope"], x.get("lineType") or "", x.get("line"), x["selection"])].append(x)
    filas = []
    for (m, sc, lt, ln, sel), xs in g.items():
        ap = [x["opening"] for x in xs if x.get("opening")]
        ci = [x["odds"] for x in xs if x.get("odds")]
        if not ci:
            continue
        por = {x["bookmaker"]: x for x in xs}
        filas.append([r["matchId"], r.get("date"), r.get("tour"), r.get("tournament"), r.get("player1Name"),
                      r.get("player2Name"), r.get("winner") or "", m, sc, lt, "" if ln is None else ln, sel, len(xs),
                      round(sum(ap) / len(ap), 3) if ap else "", max(ap) if ap else "",
                      round(sum(ci) / len(ci), 3), max(ci)]
                     + [por[c]["odds"] if c in por else "" for c in CASAS]
                     + [por[c].get("opening", "") if c in por else "" for c in CASAS])
    return filas


def guardar(registros, pais):
    CARPETA.mkdir(parents=True, exist_ok=True)
    por_mes = defaultdict(list)
    for r in registros:
        if r.get("tour") not in TOURS or r.get("status") not in ("finished", "retired", "walkover"):
            continue
        for f in compactar(r):
            por_mes[str(f[1])[:7]].append(f)
    total = 0
    for mes, filas in por_mes.items():
        ruta = CARPETA / f"{mes}_{pais}.csv.gz"
        previas = {}
        if ruta.exists():
            with gzip.open(ruta, "rt", encoding="utf-8", newline="") as fh:
                rd = csv.reader(fh); next(rd, None)
                for x in rd:
                    previas[tuple(x[i] for i in (0, 7, 8, 9, 10, 11))] = x
        for x in filas:
            x = ["" if v is None else str(v) for v in x]
            previas[tuple(x[i] for i in (0, 7, 8, 9, 10, 11))] = x
        orden = sorted(previas.values(), key=lambda x: (x[1], x[0], x[7], x[8], x[10], x[11]))
        with gzip.open(ruta, "wt", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh); w.writerow(COLS); w.writerows(orden)
        total += len(filas)
    return total


def apify(entrada, tope=0.3):
    url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
           f"?token={os.environ['APIFY_TOKEN']}&format=json&clean=1&timeout=900&maxTotalChargeUsd={tope}")
    req = urllib.request.Request(url, data=json.dumps(entrada).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=960) as r:
        return json.load(r)


def diario():
    for pais in ("GB", "ES"):
        datos = apify({"mode": "matches", "dateFrom": "-2", "dateTo": "today", "tours": TOURS, "matchType": "singles",
                       "status": "finished", "includeStatistics": False, "includeH2H": False, "includeRankings": False,
                       "includeOdds": True, "oddsCountry": pais, "oddsMarkets": "all", "maxItems": 5000})
        print(f"Cuotas {pais}: {len(datos)} partidos -> {guardar(datos, pais)} líneas")


def historico(años):
    import historico as h
    urls = h.candidatas()
    lotes = [urls[i:i + 40] for i in range(0, len(urls), 40)]
    desde = int(os.environ.get("DESDE", "0"))
    activos, pend = {}, list(enumerate(lotes))[desde:]
    entrada = lambda u: {"mode": "tournaments", "tournamentUrls": u, "years": años, "matchType": "singles",
                         "includeStatistics": False, "includeH2H": False, "includeRankings": False,
                         "includeOdds": True, "oddsCountry": "GB", "oddsMarkets": "all", "maxItems": 100000}
    while pend or activos:
        while pend and len(activos) < 5:
            i, lote = pend[0]
            try:
                run = h.api("POST", f"/acts/crawlplant~flashscore-tennis/runs?maxTotalChargeUsd=0.1&timeout=3600&memory=1024", entrada(lote))["data"]
                activos[run["id"]] = i; pend.pop(0)
            except urllib.error.HTTPError as e:
                if e.code in (402, 429):
                    break
                raise
        time.sleep(20)
        for rid, i in list(activos.items()):
            run = h.api("GET", f"/actor-runs/{rid}")["data"]
            if run["status"] in ("READY", "RUNNING"):
                continue
            try:
                items = h.api("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
            except Exception as e:
                print(f"Lote {i + 1}: error leyendo ({e}), reintento", flush=True); continue
            del activos[rid]
            n = guardar(items, "GB")
            print(f"Lote {i + 1}/{len(lotes)}: {len(items)} partidos, {n} líneas, {run.get('usageTotalUsd', 0):.4f} $", flush=True)
    print("Terminado.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["historico"]:
        historico([int(a) for a in sys.argv[2:]] or [2026])
    else:
        diario()
