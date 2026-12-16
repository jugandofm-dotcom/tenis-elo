"""Partidos ITF (torneos W15-W100 y M15-M25) de los jugadores que nos interesan.

Se guardan APARTE, en datos/itf/AAAA-MM.csv (mismas columnas que datos/partidos/), para que no cambien
ni el Elo ni la valoración ni los cálculos comprobados con 2025-26 (que se hicieron sin ITF).
Solo sirven para ver la actividad real de cada jugador: partidos, forma reciente, parones.

Dos fuentes:
1. diario: resultados ITF de los últimos 3 días (todos).
2. relleno: para cada jugador de los partidos de hoy y mañana que aún no se ha revisado, su página de
   Flashscore (unos 40 partidos recientes); se guardan solo los ITF. Cada jugador se revisa una vez
   (datos/itf/revisados.json); después ya lo cubre la descarga diaria.

Apify cobra ahora solo el tiempo de ejecución (unos 0,003 $ por llamada).
Uso: APIFY_TOKEN=... python scripts/itf.py
"""
import csv, json, os, sys, time, urllib.request
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from descargar import fila, COLUMNAS

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "datos" / "itf"
REVISADOS = CARPETA / "revisados.json"
ACTOR = "crawlplant~flashscore-tennis"
TOURS_ITF = ["itf-men", "itf-women"]
POR_LLAMADA = int(os.environ.get("ITF_POR_LLAMADA", "30"))
MAX_DIA = int(os.environ.get("ITF_MAX_DIA", "240"))


def _get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)


def apify(entrada, tope=0.05, timeout=900):
    """Lanza el actor, espera a que termine (sin pasar de timeout segundos) y devuelve sus registros."""
    tk = os.environ["APIFY_TOKEN"]
    url = (f"https://api.apify.com/v2/acts/{ACTOR}/runs?token={tk}&timeout={timeout}&maxTotalChargeUsd={tope}")
    req = urllib.request.Request(url, data=json.dumps(entrada).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        run = json.load(r)["data"]
    for _ in range(timeout // 15 + 8):
        time.sleep(15)
        run = _get(f"https://api.apify.com/v2/actor-runs/{run['id']}?token={tk}")["data"]
        if run["status"] not in ("READY", "RUNNING"):
            break
    d = _get(f"https://api.apify.com/v2/datasets/{run['defaultDatasetId']}/items?token={tk}&format=json&clean=1")
    return d if isinstance(d, list) else []


def guardar(filas):
    CARPETA.mkdir(parents=True, exist_ok=True)
    por_mes = {}
    for f in filas:
        if f and str(f.get("tour", "")).startswith("itf") and f.get("fecha"):
            por_mes.setdefault(f["fecha"][:7], []).append(f)
    nuevos = 0
    for mes, lista in sorted(por_mes.items()):
        ruta = CARPETA / f"{mes}.csv"
        previos = {}
        if ruta.exists():
            with open(ruta, newline="", encoding="utf-8") as fh:
                previos = {x["match_id"]: x for x in csv.DictReader(fh)}
        for f in lista:
            f = {k: str(v) for k, v in f.items()}
            if f["match_id"] not in previos:
                nuevos += 1
            previos[f["match_id"]] = f
        orden = sorted(previos.values(), key=lambda x: (x["fecha"], x["tour"], x["torneo"], x["match_id"]))
        with open(ruta, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNAS)
            w.writeheader(); w.writerows(orden)
    return nuevos


def diario():
    datos = apify({"mode": "matches", "dateFrom": "-3", "dateTo": "today", "tours": TOURS_ITF, "matchType": "singles",
                   "status": "finished", "includeStatistics": False, "includeH2H": False, "maxItems": 5000})
    n = guardar([fila(r) for r in datos])
    print(f"ITF diario: {len(datos)} registros, {n} nuevos")


def relleno():
    try:
        revisados = json.loads(REVISADOS.read_text(encoding="utf-8"))
    except Exception:
        revisados = {}
    try:
        vistos = json.loads((RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))
    except Exception:
        vistos = {}
    urls = {}
    for r in vistos.values():
        for k in ("player1", "player2"):
            p = r.get(k) or {}
            if p.get("playerId") and p.get("url") and p["playerId"] not in revisados:
                urls[p["playerId"]] = p["url"]
    pend = list(urls.items())[:MAX_DIA]
    if not pend:
        print("ITF relleno: no hay jugadores nuevos que revisar")
        return
    total = 0
    for i in range(0, len(pend), POR_LLAMADA):
        lote = pend[i:i + POR_LLAMADA]
        try:
            datos = apify({"mode": "players", "playerUrls": [u for _, u in lote], "matchType": "singles",
                           "includeStatistics": False, "includeOdds": False, "includeH2H": False,
                           "maxItems": 60 * len(lote)}, tope=0.10, timeout=1500)
        except Exception as ex:
            print("ITF relleno: falló un lote:", ex)
            continue
        terminados = [x for x in datos if x.get("status") in ("finished", "retired", "walkover")]
        total += guardar([fila(r) for r in terminados])
        vistos_lote = {(x.get(k) or {}).get("playerId") for x in datos for k in ("player1", "player2")}
        for pid, _ in lote:
            if pid in vistos_lote:  # solo se marca si su página respondió
                revisados[pid] = date.today().isoformat()
    CARPETA.mkdir(parents=True, exist_ok=True)
    REVISADOS.write_text(json.dumps(revisados, ensure_ascii=False), encoding="utf-8")
    print(f"ITF relleno: {len(pend)} jugadores revisados, {total} partidos ITF nuevos")


if __name__ == "__main__":
    if "APIFY_TOKEN" not in os.environ:
        sys.exit("Falta APIFY_TOKEN")
    diario()
    relleno()
