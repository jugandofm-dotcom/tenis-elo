"""Descarga el historial completo de una o varias temporadas, torneo a torneo, desde Flashscore (Apify).

Flashscore solo da los partidos en directo de los últimos 7 días; para temporadas pasadas hay que pedir
cada torneo por su dirección. Como no hay una lista oficial de direcciones, se generan candidatas a partir
de las ciudades de los calendarios (calendarios/ciudades_2026.txt): "ciudad", "ciudad-2", ..., "ciudad-6".
Las que no existen se descartan en un instante y apenas cuestan.

Uso: APIFY_TOKEN=... python scripts/historico.py 2025 2026
"""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from descargar import fila, guardar, TOURS

ACTOR = "crawlplant~flashscore-tennis"
API = "https://api.apify.com/v2"
RAIZ = Path(__file__).resolve().parent.parent
LOTE = int(os.environ.get("LOTE", "60"))
EN_PARALELO = int(os.environ.get("EN_PARALELO", "4"))  # el plan gratis permite 5 a la vez
TOPE_LOTE = float(os.environ.get("TOPE_LOTE", "0.10"))


def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def candidatas():
    urls = []
    for linea in (RAIZ / "calendarios" / "ciudades_2026.txt").read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.startswith("#"):
            continue
        cat, ciudades = linea.split(":", 1)
        base = f"https://www.flashscore.com/tennis/{cat.strip()}-singles/" if cat.strip() in ("challenger-men", "challenger-women") \
            else f"https://www.flashscore.com/tennis/{cat.strip()}/"
        vistos = set()
        for c in ciudades.split(","):
            s = slug(c)
            if not s or s in vistos:
                continue
            vistos.add(s)
            urls.append(base + s + "/")
            if "challenger" not in base:
                continue
            for n in range(2, 7):
                urls.append(f"{base}{s}-{n}/")
    return list(dict.fromkeys(urls))


def api(metodo, ruta, datos=None):
    token = os.environ["APIFY_TOKEN"]
    sep = "&" if "?" in ruta else "?"
    req = urllib.request.Request(f"{API}{ruta}{sep}token={token}", method=metodo,
                                 data=json.dumps(datos).encode() if datos is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def lanzar(urls, años):
    entrada = {"mode": "tournaments", "tournamentUrls": urls, "years": años, "matchType": "singles",
               "includeStatistics": True, "includeH2H": False, "includeRankings": True, "maxItems": 100000}
    return api("POST", f"/acts/{ACTOR}/runs?maxTotalChargeUsd={TOPE_LOTE}&timeout=3600&memory=1024", entrada)["data"]


def main():
    años = [int(a) for a in sys.argv[1:]] or [2026]
    urls = candidatas()
    lotes = [urls[i:i + LOTE] for i in range(0, len(urls), LOTE)]
    print(f"{len(urls)} direcciones candidatas en {len(lotes)} lotes, temporadas {años}")
    pendientes, activos, total_coste, total_partidos = list(enumerate(lotes)), {}, 0.0, 0
    # Para retomar: RETOMAR="idEjecucion:numLote,..." (ejecuciones ya lanzadas) y DESDE=n.º del primer lote por lanzar
    for par in filter(None, os.environ.get("RETOMAR", "").split(",")):
        rid, i = par.split(":"); activos[rid] = int(i)
    pendientes = pendientes[int(os.environ.get("DESDE", "0")):]
    while pendientes or activos:
        while pendientes and len(activos) < EN_PARALELO:
            i, lote = pendientes[0]
            try:
                activos[lanzar(lote, años)["id"]] = i
                pendientes.pop(0)
            except urllib.error.HTTPError as e:
                if e.code in (402, 429):  # límite de ejecuciones simultáneas: esperar
                    break
                raise
        time.sleep(20)
        for rid, i in list(activos.items()):
            run = api("GET", f"/actor-runs/{rid}")["data"]
            if run["status"] in ("READY", "RUNNING"):
                continue
            del activos[rid]
            try:
                items = api("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
            except Exception as e:
                print(f"Lote {i + 1}: no se pudieron leer los datos ({e}); se reintenta luego", flush=True)
                activos[rid] = i
                continue
            filas = [f for f in (fila(r) for r in items if r.get("tour") in TOURS) if f]
            nuevos, act = guardar(filas)
            coste = run.get("usageTotalUsd") or 0
            total_coste += coste; total_partidos += len(filas)
            print(f"Lote {i + 1}/{len(lotes)} {run['status']}: {len(filas)} partidos ({nuevos} nuevos), {coste:.4f} $ "
                  f"| acumulado {total_partidos} partidos, {total_coste:.3f} $", flush=True)
    print("Terminado.")


if __name__ == "__main__":
    main()
