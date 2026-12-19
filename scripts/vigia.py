"""Vigía de cuotas: cada hora mira el ganador del partido en las casas españolas, solo de los partidos que
empiezan en las próximas 8 horas, y avisa en la app en cuanto el dinero EMPIEZA a entrar.

- Si no hay partidos cerca (parón, madrugada) no llama a Apify: no gasta nada.
- Una llamada ligera (solo mercado de ganador, solo España): unos 0,002 $.
- Se para solo si el gasto de Apify del mes pasa de TOPE_VIGIA (4,5 $ por defecto), para no salir del plan gratis.

Avisa (⏱️) si la probabilidad media de tus casas se ha movido 2,5 puntos o más desde la última mirada del vigía,
en la misma dirección que desde la primera vez que lo vio, y aún menos de 7 puntos en total. Cada aviso se apunta
en datos/papel/anticipo.csv (tipo "vigia") para comprobarlo en enero.
Uso: APIFY_TOKEN=... python scripts/vigia.py
"""
import csv, json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "datos" / "vigia.json"
ALERTAS = RAIZ / "docs" / "alertas.json"
ANTICIPO = RAIZ / "datos" / "papel" / "anticipo.csv"
ANT_COLS = ["visto", "match_id", "inicio", "tipo", "jugador", "lado", "casa", "cuota", "justa_pin", "apertura", "pts"]
MADRID = timezone(timedelta(hours=1))
MIS_CASAS = {"Sportium.es": "Sportium", "Versus.es": "Versus", "Betway": "Betway", "Codere": "Codere",
             "bet365": "bet365", "Betfair": "Betfair", "Winamax": "Winamax"}
TOURS = ["atp", "wta", "challenger-men", "challenger-women"]


def gasto_mes():
    try:
        tk = os.environ["APIFY_TOKEN"]
        with urllib.request.urlopen(f"https://api.apify.com/v2/users/me/limits?token={tk}", timeout=60) as r:
            return json.load(r)["data"]["current"]["monthlyUsageUsd"]
    except Exception:
        return 0


def proximos(ahora):
    """matchId -> (inicio, nombre1, nombre2) de los partidos que empiezan entre 10 min y 8 h desde ahora."""
    try:
        vistos = json.loads((RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for r in vistos.values():
        ini = r.get("startTime")
        if not ini or not r.get("matchId"):
            continue
        t = datetime.fromisoformat(ini.replace("Z", "+00:00"))
        if ahora + timedelta(minutes=10) <= t <= ahora + timedelta(hours=8):
            n1 = r.get("player1Name") or (r.get("player1") or {}).get("name") or ""
            n2 = r.get("player2Name") or (r.get("player2") or {}).get("name") or ""
            out[r["matchId"]] = (ini, n1, n2)
    return out


def descargar(dias):
    tk = os.environ["APIFY_TOKEN"]
    url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
           f"?token={tk}&format=json&clean=1&timeout=280&maxTotalChargeUsd=0.02")
    datos = []
    for d in dias:
        ent = {"mode": "matches", "dateFrom": d, "dateTo": d, "tours": TOURS, "matchType": "singles", "status": "scheduled",
               "includeStatistics": False, "includeH2H": False, "includeRankings": False, "includeOdds": True,
               "oddsCountry": "ES", "oddsMarkets": "match-winner", "maxItems": 600}
        req = urllib.request.Request(url, data=json.dumps(ent).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=320) as r:
            x = json.load(r)
        datos += x if isinstance(x, list) else []
    return datos


def leer(x):
    """(prob. media de tus casas para el jugador 1, {casa: [c1, c2]})"""
    casas = {}
    for b in ((x.get("odds") or {}).get("bookmakers") or []):
        nom = MIS_CASAS.get(b.get("bookmaker"))
        if nom and b.get("player1") and b.get("player2"):
            casas[nom] = [b["player1"], b["player2"]]
    if not casas:
        return None, {}
    ps = [(1 / a) / (1 / a + 1 / b) for a, b in casas.values()]
    return sum(ps) / len(ps), casas


def apunta(fila):
    ANTICIPO.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not ANTICIPO.exists()
    with open(ANTICIPO, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=ANT_COLS)
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def main():
    ahora = datetime.now(timezone.utc)
    cerca = proximos(ahora)
    if not cerca:
        print("Vigía: no hay partidos en las próximas 8 horas; no se mira nada")
        return
    if gasto_mes() > float(os.environ.get("TOPE_VIGIA", "4.5")):
        print("Vigía: gasto de Apify del mes por encima del tope; se para")
        return
    hoy = datetime.now(MADRID).date()
    dias = sorted({"today" if datetime.fromisoformat(i.replace("Z", "+00:00")).astimezone(MADRID).date() == hoy else "+1"
                   for i, _, _ in cerca.values()})
    datos = [x for x in descargar(dias) if x.get("matchId") in cerca]
    try:
        est = json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        est = {}
    try:
        al = json.loads(ALERTAS.read_text(encoding="utf-8"))
    except Exception:
        al = {"dinero": []}
    ya = {a["id"] for a in al.get("dinero", [])}
    hora = datetime.now(MADRID).strftime("%H:%M")
    nuevos = 0
    for x in datos:
        mid = x["matchId"]
        p, casas = leer(x)
        if p is None:
            continue
        ini, n1, n2 = cerca[mid]
        e = est.get(mid)
        if not e:
            est[mid] = {"base": p, "ult": p, "hora": hora, "ini": ini}
            continue
        paso, total = (p - e["ult"]) * 100, (p - e["base"]) * 100
        lado = 0 if paso > 0 else 1
        mejor = max(casas.items(), key=lambda kv: kv[1][lado])
        if abs(paso) >= 2.5 and paso * total > 0 and abs(total) < 7 and 1.3 <= mejor[1][lado] <= 4:
            aid = f"v-{mid}-{lado}-{int(abs(total) // 2.5)}"
            if aid not in ya:
                h = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
                cu = f"{mejor[1][lado]:.2f}".replace(".", ",")
                al.setdefault("dinero", []).append({
                    "id": aid, "inicio": ini, "titulo": f"⏱️ Empieza a entrar dinero en {(n1, n2)[lado]}",
                    "texto": f"{abs(paso):.1f}".replace(".", ",") + f" pts desde las {e['hora']} · mejor cuota {cu} en {mejor[0]}"
                             f" · {n1} vs {n2} · {h:%d/%m %H:%M}"})
                apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini, "tipo": "vigia",
                        "jugador": (n1, n2)[lado], "lado": lado, "casa": mejor[0], "cuota": mejor[1][lado], "justa_pin": "",
                        "apertura": "", "pts": round(abs(total), 1)})
                nuevos += 1
        est[mid] = dict(e, ult=p, hora=hora)
    # se olvidan los partidos ya empezados
    est = {k: v for k, v in est.items() if datetime.fromisoformat(v["ini"].replace("Z", "+00:00")) > ahora}
    ESTADO.write_text(json.dumps(est, separators=(",", ":")), encoding="utf-8")
    ALERTAS.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    print(f"Vigía: {len(datos)} partidos mirados, {nuevos} avisos nuevos")


if __name__ == "__main__":
    if "APIFY_TOKEN" not in os.environ:
        sys.exit("Falta APIFY_TOKEN")
    main()
