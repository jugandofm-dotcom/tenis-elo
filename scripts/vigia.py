"""Vigía de cuotas: cada hora mira el ganador del partido en las casas españolas, solo de los partidos que
empiezan en las próximas 8 horas, y avisa en la app en cuanto el dinero EMPIEZA a entrar.

- Si no hay partidos cerca (parón, madrugada) no llama a Apify: no gasta nada.
- Una llamada ligera (solo mercado de ganador, solo España): unos 0,002 $.
- Se para solo si el gasto de Apify del mes pasa de TOPE_VIGIA (4,5 $ por defecto), para no salir del plan gratis.

También avisa (🐢) cuando 3 o más de tus casas ya han bajado la cuota de un jugador y otra aún paga lo de antes.
Avisa (↩️) si, tras un ⏱️, la cuota vuelve 2 puntos o más hacia el otro lado.
Avisa (⏱️) si la probabilidad media de tus casas se ha movido 2,5 puntos (1,5 en la última hora y cuarto) o más desde la última mirada del vigía,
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
LENTAS_RUTA = RAIZ / "docs" / "datos" / "casas_lentas.json"
try:
    LENTAS = json.loads(LENTAS_RUTA.read_text(encoding="utf-8"))
except Exception:
    LENTAS = {}
USO = RAIZ / "datos" / "vigia_uso.json"
# 🔷/🏷️: la cuota tiene que seguir ahí este rato antes de avisar. Diciembre de 2026 (analisis/sost.py): en Winamax 8 de cada 10 duraban menos de 5 min y
# no valían nada al cierre; en bet365, las que aguantaban 10 min valían +3,5% al cierre (todas, +1,7%) y luego duraban más de una hora
# Si VARIAS casas o más pagan la mínima, suena al momento: si baja una, quedan las otras (analisis/varias.py: a los 15 min seguía alguna en el 86% con dos
# casas y en el 72% con una; en las fotos del vigía, 10 de 12 con dos o más y 4 de 8 con una)
AGUANTE, VARIAS = 10, 2
MAX_EXTRA = int(os.environ.get("MAX_EXTRA", "18"))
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


def ritmo_ok(ahora, tope=4.2, margen=.15):
    """¿El gasto de Apify va por debajo de lo que toca a estas alturas del mes de facturación? (por defecto tope 4,2 $, con 0,15 $ de margen)"""
    try:
        with urllib.request.urlopen(f"https://api.apify.com/v2/users/me/limits?token={os.environ['APIFY_TOKEN']}", timeout=60) as r:
            d = json.load(r)["data"]
        t = lambda k: datetime.fromisoformat(d["monthlyUsageCycle"][k].replace("Z", "+00:00"))
        parte = (ahora - t("startAt")) / (t("endAt") - t("startAt"))
        return d["current"]["monthlyUsageUsd"] <= tope * parte + margen
    except Exception as ex:
        print("Vigía: no pude comprobar el ritmo de gasto:", type(ex).__name__)
        return False


def pin_permitida(ahora, fuerte=False):
    """Miradas porque Pinnacle se ha movido: como mucho 40 al día y solo si el gasto del mes va a ritmo.
    Si el movimiento es fuerte (4 puntos o más) se mira siempre: de ahí sale el aviso (queda el tope del mes)."""
    dia = datetime.now(MADRID).strftime("%Y-%m-%d") + "p"
    try:
        u = json.loads(USO.read_text(encoding="utf-8"))
    except Exception:
        u = {}
    if not fuerte and (u.get(dia, 0) >= 40 or not ritmo_ok(ahora)):
        return False
    USO.write_text(json.dumps({**{k: v for k, v in u.items() if k[:10] == dia[:10]}, dia: u.get(dia, 0) + 1}), encoding="utf-8")
    return True


def apunta_rastreo(datos, cerca):
    """Qué pagaban tus casas justo después de moverse Pinnacle: datos/papel/rastreo.csv, para saber si llegamos a tiempo."""
    try:
        mv = json.loads((Path(os.environ.get("RASTREO_TMP", "/tmp")) / "toca_pin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    ruta = RAIZ / "datos" / "papel" / "rastreo.csv"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    por, nuevo = {x["matchId"]: x for x in datos}, not ruta.exists()
    with open(ruta, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(["visto", "match_id", "inicio", "jugador", "lado", "pts_pinnacle", "minutos", "prob_pinnacle", "casa", "cuota", "valor"])
        for m in (x for x in mv if not x.get("rev")):
            _, casas = leer(por.get(m["mid"]) or {})
            if casas and m["mid"] in cerca:
                casa, c = max(casas.items(), key=lambda kv: kv[1][m["lado"]])
                w.writerow([datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), m["mid"], cerca[m["mid"]][0], cerca[m["mid"]][1 + m["lado"]], m["lado"], m["pts"], m["min"],
                            m["p"], casa, c[m["lado"]], round(c[m["lado"]] * m["p"] - 1, 4)])


def extra_permitida(ahora):
    """Miradas extra cada 15 min: solo con algún partido que empiece en 3 h o menos y como mucho MAX_EXTRA al día."""
    dia = datetime.now(MADRID).strftime("%Y-%m-%d")
    try:
        u = json.loads(USO.read_text(encoding="utf-8"))
    except Exception:
        u = {}
    n = u.get(dia, 0)
    if n >= MAX_EXTRA or not proximos(ahora, 3):
        return False
    USO.write_text(json.dumps({**{k: v for k, v in u.items() if k[:10] == dia}, dia: n + 1}), encoding="utf-8")
    return True


def proximos(ahora, horas=8):
    """matchId -> (inicio, nombre1, nombre2) de los partidos que empiezan entre 10 min y `horas` h desde ahora (nunca más allá de mañana)."""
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
        if ahora + timedelta(minutes=10) <= t <= ahora + timedelta(hours=horas) \
                and t.astimezone(MADRID).date() <= (ahora.astimezone(MADRID) + timedelta(days=1)).date():
            n1 = r.get("player1Name") or (r.get("player1") or {}).get("name") or ""
            n2 = r.get("player2Name") or (r.get("player2") or {}).get("name") or ""
            out[r["matchId"]] = (ini, n1, n2, (r.get("player1Rank"), r.get("player2Rank")), r.get("surface"))
    return out


def descargar(dias, winamax=True, siempre=False):
    tk = os.environ["APIFY_TOKEN"]
    url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
           f"?token={tk}&format=json&clean=1&timeout=280&maxTotalChargeUsd=0.02")
    from concurrent.futures import ThreadPoolExecutor

    def pide(d, pais):
        ent = {"mode": "matches", "dateFrom": d, "dateTo": d, "tours": TOURS, "matchType": "singles", "status": "scheduled",
               "includeStatistics": False, "includeH2H": False, "includeRankings": False, "includeOdds": True,
               "oddsCountry": pais, "oddsMarkets": "match-winner", "maxItems": 600}
        req = urllib.request.Request(url, data=json.dumps(ent).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=320) as r:
            x = json.load(r)
        return x if isinstance(x, list) else []

    # todas a la vez: cada una tarda 30 s y de una en una se iban dos minutos, con la cuota bajando
    datos, con_w = [], winamax and (siempre or not datetime.now(MADRID).hour % 2)
    with ThreadPoolExecutor(4) as ex:
        ES = [ex.submit(pide, d, "ES") for d in dias]
        DE = [ex.submit(pide, d, "DE") if con_w else None for d in dias]
    for fe, fd in zip(ES, DE):
        datos += fe.result()
        # Winamax no está en la lista española: se añade la suya de la alemana (Winamax.de), cada 2 horas para ahorrar
        if fd is None:
            continue
        try:
            wm = {x["matchId"]: b for x in fd.result() for b in ((x.get("odds") or {}).get("bookmakers") or [])
                  if b.get("bookmaker") == "Winamax.de" and b.get("player1") and b.get("player2")}
            for x in datos:
                if x.get("matchId") in wm and x.get("odds") is not None:
                    x["odds"].setdefault("bookmakers", []).append(dict(wm[x["matchId"]], bookmaker="Winamax"))
        except Exception as ex:
            print("Vigía: no se pudo leer Winamax:", ex)
    return datos


def winamax(dias):
    """{matchId: [c1, c2]} de Winamax (lista alemana de Flashscore). Una llamada por día."""
    out = {}
    for d in dias:
        ent = {"mode": "matches", "dateFrom": d, "dateTo": d, "tours": TOURS, "matchType": "singles", "status": "scheduled", "includeStatistics": False,
               "includeH2H": False, "includeRankings": False, "includeOdds": True, "oddsCountry": "DE", "oddsMarkets": "match-winner", "maxItems": 600}
        req = urllib.request.Request(f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items?token={os.environ['APIFY_TOKEN']}"
                                     "&format=json&clean=1&timeout=280&maxTotalChargeUsd=0.02", data=json.dumps(ent).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=320) as r:
            for x in json.load(r):
                for b in (x.get("odds") or {}).get("bookmakers") or []:
                    if b.get("bookmaker") == "Winamax.de" and b.get("player1") and b.get("player2"):
                        out[x["matchId"]] = [b["player1"], b["player2"]]
    return out


def pon_winamax(crudo, precios, cerca):
    """Apunta en cada aviso lo que paga ahora Winamax a ese jugador (wmx) y si alguna vez llegó a la mínima (wv)."""
    for a in crudo:
        c, v = (precios.get(a.get("mid")) or {}).get("Winamax"), cerca.get(a.get("mid"))
        if v and a.get("jug") in v[1:3] and precios.get(a["mid"]):
            o = {k: q[v[1:3].index(a["jug"])] for k, q in precios[a["mid"]].items()}
            a["cs"] = {**(a.get("cs") or {}), **{k: q for k, q in o.items() if q > 1}}   # lo que paga cada casa: para ver si una canta
        if c and v and a.get("jug") in v[1:3] and c[v[1:3].index(a["jug"])] > 1:
            a["wmx"] = c[v[1:3].index(a["jug"])]
            if a.get("min") and a["wmx"] >= a["min"]:
                a["wv"] = 1


def repasa(crudo, mid, nombres, casas, pin, ahora, ya, ya0):
    """Avisos 🔷/🏷️ en espera: suenan si la cuota sigue ahí AGUANTE min después o si ya la pagan VARIAS casas; si ya ha bajado, se olvidan (pueden volver a salir)."""
    n = 0
    for a in [a for a in crudo if a.get("mid") == mid and a.get("vt") and not a.get("val") and not a.get("conf") and a.get("jug") in nombres]:
        l = nombres.index(a["jug"])
        if pin:
            a["min"] = int(100 * (1 / pin[0] + 1 / pin[1]) * pin[l] + 1) / 100   # Pinnacle también ha podido moverse
        casa, o = max(((k, c[l]) for k, c in casas.items()), key=lambda x: x[1])
        if o >= a["min"]:
            if sum(c[l] >= a["min"] for c in casas.values()) >= VARIAS or ahora - datetime.fromisoformat(a["vt"]) >= timedelta(minutes=AGUANTE):
                a.update(casa=casa, cuota=o, val=True)
                a.pop("bet", None)   # la paga otra casa que sí acabamos de ver
                ya0.discard(a["id"])   # cuenta como nuevo: se confirma y se pregunta por Winamax
                n += 1
        elif a["casa"] in casas:
            crudo.remove(a)
            ya.discard(a["id"])
    return n


def leer(x):
    """(prob. media de tus casas para el jugador 1, {casa: [c1, c2]})"""
    casas = {}
    for b in ((x.get("odds") or {}).get("bookmakers") or []):
        nom = MIS_CASAS.get(b.get("bookmaker"))
        if nom and b.get("player1") and b.get("player2"):
            casas[nom] = [b["player1"], b["player2"]]
    if not casas:
        return None, {}
    # Winamax solo se mira cada 2 horas: no entra en la media, para que no parezca que el dinero se mueve cuando aparece o desaparece
    ps = [(1 / a) / (1 / a + 1 / b) for k, (a, b) in casas.items() if k != "Winamax"]
    if not ps:
        return None, {}
    return sum(ps) / len(ps), casas


def mueve(casas, antes):
    """Puntos que ha subido el jugador 1 de media en las casas que están en las DOS miradas (así una casa que aparece o
    desaparece no parece dinero). None si no hay ninguna en común."""
    q = lambda c: (1 / c[0]) / (1 / c[0] + 1 / c[1])
    d = [q(v) - q(antes[k]) for k, v in casas.items() if k in antes and k != "Winamax"]
    return 100 * sum(d) / len(d) if d else None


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
    es_extra, es_pin, es_bet = "--extra" in sys.argv, "--pin" in sys.argv, "--bet" in sys.argv
    toca = {}
    if es_pin or es_bet:
        try:
            toca = {x["mid"]: x for x in json.loads((Path(os.environ.get("RASTREO_TMP", "/tmp")) / ("toca_bet.json" if es_bet else "toca_pin.json")).read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            pass
    if es_pin and not pin_permitida(ahora, any(x.get("fuerte") for x in toca.values())):
        print("Vigía: Pinnacle se ha movido, pero el gasto del mes va justo; no se mira")
        return
    if es_extra and not extra_permitida(ahora):
        print("Vigía: mirada extra no necesaria")
        return
    # de 8 a 24 h, cada pasada mira también todos los de mañana: ahí salen los 📉, antes de que la cuota se mueva. De noche o si el gasto va justo, cada 3 horas
    h = datetime.now(MADRID).hour
    lejos = not es_extra and not es_pin and not es_bet and (h % 3 == 0 or h >= 8 and ritmo_ok(ahora))
    cerca = proximos(ahora, 48 if lejos else 24 if es_pin else 16 if es_bet else 8)
    if not cerca:
        print("Vigía: no hay partidos en las próximas 8 horas; no se mira nada")
        return
    if not es_bet and gasto_mes() > float(os.environ.get("TOPE_VIGIA", "4.5")):
        print("Vigía: gasto de Apify del mes por encima del tope; se para")
        return
    hoy = datetime.now(MADRID).date()
    toca = {m: x for m, x in toca.items() if m in cerca}
    if es_pin and toca:   # solo los días de los partidos que se han movido: más rápido y más barato
        cerca = {m: v for m, v in cerca.items() if v[0] and any(datetime.fromisoformat(v[0].replace("Z", "+00:00")).astimezone(MADRID).date()
                 == datetime.fromisoformat(cerca[k][0].replace("Z", "+00:00")).astimezone(MADRID).date() for k in toca)}
    dias = sorted({"today" if datetime.fromisoformat(i.replace("Z", "+00:00")).astimezone(MADRID).date() == hoy else "+1"
                   for i, *_ in cerca.values()})
    # --bet: no se paga a Apify; solo la cuota de bet365 que ha encontrado el rastreo
    bruto = [] if es_bet else descargar(dias, winamax=not es_extra, siempre=es_pin)
    datos = [{"matchId": m, "odds": {"bookmakers": [{"bookmaker": "bet365", "player1": x["c"][0], "player2": x["c"][1]}]}} for m, x in toca.items()] if es_bet else [
        x for x in bruto if x.get("matchId") in cerca]
    try:
        est = json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        est = {}
    try:
        al = json.loads(ALERTAS.read_text(encoding="utf-8"))
    except Exception:
        al = {"dinero": []}
    crudo = al.get("dinero_crudo", al.get("dinero", []))
    for a in crudo:   # un aviso de bet365 que nunca se comprobó no puede estar sonando
        if a["id"][0] in "kq" and a.get("casa") == "bet365" and a.get("val") and not a.get("conf"):
            a["val"], a["bet"] = False, 1
    ya = {a["id"] for a in crudo}
    ya0 = set(ya)
    hora = datetime.now(MADRID).strftime("%H:%M")
    nuevos = 0
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import prevision as PV
    try:
        ap = {}
        for x in datos:
            od = x.get("odds") or {}
            if od.get("player1OpeningAverage") and od.get("player2OpeningAverage"):
                ap[x["matchId"]] = [od["player1OpeningAverage"], od["player2OpeningAverage"]]
        prev = PV.leer()
        if set(ap) - set(prev):
            vistos = json.loads((RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))
            prev = PV.actualizar(list(vistos.values()), ap)
    except Exception as ex:
        prev = PV.leer()
        print("Vigía: aviso previsión:", ex)
    try:
        if bruto:
            import apertura
            nuevos += apertura.busca(bruto, ahora, crudo, leer, apunta)
            ya = {a["id"] for a in crudo}
    except Exception as ex:
        print("Vigía: aviso apertura:", type(ex).__name__, ex)
    pins = {}
    try:
        import pinnfeed
        pins = {m: x["g"] for m, x in toca.items()} if es_bet else pinnfeed.pinnacle({m: v for m, v in cerca.items() if any(x["matchId"] == m for x in datos)}, ahora)
    except Exception as ex:
        print("Vigía: aviso Pinnacle:", ex)
    for x in datos:
        mid = x["matchId"]
        p, casas = leer(x)
        if p is None:
            continue
        ini, n1, n2, rks, sup = cerca[mid]
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from combinar import vale
        # 📉 la cuota debería bajar y tu casa aún paga con valor
        op = None if es_bet else PV.oportunidad(prev.get(mid), p, casas)
        if op and f"m-{mid}-{op[0]}" not in ya:
            lo, casa, o, minima, falta = op
            h = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
            crudo.append({"id": f"m-{mid}-{lo}", "inicio": ini, "min": minima, "mid": mid, "jug": (n1, n2)[lo],
                          "partido": f"{n1} vs {n2} · {h:%d/%m %H:%M}",
                          "casa": casa, "cuota": o, "val": True, "titulo": f"📉 {casa} paga {o:.2f}".replace(".", ",") + " y debería bajar",
                          "texto": f"Faltan unos {falta:.0f} pts por moverse · {n1} vs {n2} · {h:%d/%m %H:%M}"})
            ya.add(f"m-{mid}-{lo}")
            apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini, "tipo": "prevision",
                    "jugador": (n1, n2)[lo], "lado": lo, "casa": casa, "cuota": o, "justa_pin": "", "apertura": "", "pts": round(falta, 1)})
            nuevos += 1
        if es_bet and toca[mid].get("rev"):   # ya ha esperado: se pregunta a bet365 ahora mismo (confirma.py)
            for a in crudo:
                if a.get("mid") == mid and a.get("bet") and not a.get("val") and not a.get("conf") and a.get("jug") in (n1, n2):
                    g, l = toca[mid]["g"], (n1, n2).index(a["jug"])
                    a["min"], a["val"] = int(100 * (1 / g[0] + 1 / g[1]) * g[l] + 1) / 100, True
                    ya0.discard(a["id"])
                    nuevos += 1
            continue
        if not es_bet:
            nuevos += repasa(crudo, mid, (n1, n2), casas, pins.get(mid), ahora, ya, ya0)
        # una de tus casas paga más de lo que marca Pinnacle: 3% o más, o 1% si Pinnacle acaba de moverse 1,5+ pts hacia él
        pin = pins.get(mid)
        ppin = (1 / pin[0]) / (1 / pin[0] + 1 / pin[1]) if pin else None
        if ppin:
            pa = (est.get(mid) or {}).get("pin")
            for lk in (0, 1):
                pl = ppin if lk == 0 else 1 - ppin
                sube = (ppin - pa) * 100 * (1 if lk == 0 else -1) if pa else 0
                if (tm := toca.get(mid)) and tm["lado"] == lk:   # lo que midió el rastreo entre miradas
                    sube = max(sube, tm["pts"])
                se_mueve = sube >= 1.5
                casa, c = max(casas.items(), key=lambda kv: kv[1][lk])
                # 🔷 (q) Pinnacle se está moviendo hacia él · 🏷️ (k) solo paga más que Pinnacle, sin movimiento
                o, aid = c[lk], f"{'q' if se_mueve else 'k'}-{mid}-{lk}"
                if aid not in ya and 1.3 <= o <= 4 and o * pl >= (1.01 if se_mueve else 1.03):
                    # no suena a la primera: la cuota tiene que aguantar AGUANTE min (cuenta desde el primer aviso de ese jugador).
                    # bet365 (--bet) sale de una foto de hace rato: espera igual y luego solo suena si se comprueba en directo
                    vt = min([a["vt"] for a in crudo if a.get("vt") and a.get("mid") == mid and a.get("jug") == (n1, n2)[lk]] + [ahora.isoformat()])
                    varias = sum(q[lk] >= int(100 / pl + 1) / 100 for q in casas.values()) >= VARIAS
                    listo = not es_bet and (varias or ahora - datetime.fromisoformat(vt) >= timedelta(minutes=AGUANTE))
                    h = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
                    pts = f"{sube:.1f}".replace(".", ",")
                    crudo.append({"id": aid, "inicio": ini, "min": int(100 / pl + 1) / 100, "mid": mid, "jug": (n1, n2)[lk],
                                  "partido": f"{n1} vs {n2} · {h:%d/%m %H:%M}", "casa": casa, "cuota": o, "val": listo, "vt": vt, **({"bet": 1} if es_bet else {}),
                                  "por": f"Pinnacle se ha movido {pts} pts hacia ahí" + (" y bet365 sigue igual" if es_bet else "") if se_mueve else "paga más que Pinnacle",
                                  "titulo": f"🔷 Pinnacle se mueve hacia {(n1, n2)[lk]}" if se_mueve else f"🏷️ {casa} paga más que Pinnacle"})
                    ya.add(aid)
                    apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini,
                            "tipo": "pin_mueve" if se_mueve else "pinnacle", "jugador": (n1, n2)[lk], "lado": lk, "casa": casa, "cuota": o,
                            "justa_pin": round(1 / pl, 3), "apertura": "", "pts": round((o * pl - 1) * 100, 1)})
                    nuevos += listo
        if es_bet:
            continue
        e = est.get(mid)
        if not e:
            est[mid] = {"base": p, "ult": p, "hora": hora, "ini": ini, "cb": casas, "uc": casas}
            continue
        # 🐢 casa rezagada: 3 o más de tus casas ya han movido 2 pts o más hacia un jugador y otra sigue pagando lo de antes
        cb = e.get("cb") or {}
        pc = lambda c: (1 / c[0]) / (1 / c[0] + 1 / c[1])
        movs = {k: (pc(v) - pc(cb[k])) * 100 for k, v in casas.items() if k in cb}
        for lado_r, sg in ((0, 1), (1, -1)):
            movidas = [k for k, m in movs.items() if m * sg >= 2]
            quietas = [k for k, m in movs.items() if m * sg < 0.5 and k not in movidas]
            if len(movidas) >= 3 and f"{lado_r}" not in (e.get("contado") or []):
                # ranking de casas lentas: cuántas veces cada casa NO se había movido cuando las demás sí
                for k in movs:
                    c = LENTAS.setdefault(k, {"n": 0, "tarde": 0})
                    c["n"] += 1
                    c["tarde"] += k in quietas
                e["contado"] = (e.get("contado") or []) + [f"{lado_r}"]
            if len(movidas) >= 3 and quietas:
                lenta = max(quietas, key=lambda k: casas[k][lado_r])
                o = casas[lenta][lado_r]
                o_mov = sum(casas[k][lado_r] for k in movidas) / len(movidas)
                aid = f"r-{mid}-{lado_r}"
                if 1.3 <= o <= 4 and o > o_mov + 0.02 and aid not in ya and vale(rks[lado_r], sup):
                    h = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
                    f2 = lambda x: f"{x:.2f}".replace(".", ",")
                    pm = sum(pc(casas[k]) if lado_r == 0 else 1 - pc(casas[k]) for k in movidas) / len(movidas)
                    crudo.append({
                        "id": aid, "inicio": ini, "min": round(1 / pm, 2), "casa": lenta, "cuota": o, "val": o * pm >= 1, "mid": mid, "jug": (n1, n2)[lado_r], "partido": f"{n1} vs {n2} · {h:%d/%m %H:%M}", "titulo": f"🐢 {lenta} aún paga {f2(o)} a {(n1, n2)[lado_r]}",
                        "texto": f"{', '.join(movidas[:4])} ya la han bajado (media {f2(o_mov)}) · {n1} vs {n2} · {h:%d/%m %H:%M}"})
                    ya.add(aid)
                    apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini, "tipo": "rezagada",
                            "jugador": (n1, n2)[lado_r], "lado": lado_r, "casa": lenta, "cuota": o, "justa_pin": "",
                            "apertura": round(o_mov, 3), "pts": len(movidas)})
                    nuevos += 1
        paso, total = mueve(casas, e.get("uc") or cb), mueve(casas, cb)
        if paso is None or total is None:
            est[mid] = dict(e, ult=p, hora=hora, uc=casas, cb={**casas, **cb})
            continue
        lado = 0 if paso > 0 else 1
        mejor = max(casas.items(), key=lambda kv: kv[1][lado])
        h = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
        # ↩️ el dinero se da la vuelta: tras un ⏱️, la cuota vuelve 2 pts o más hacia el otro lado
        ala = e.get("al")
        if ala:
            sg = 1 if ala["lado"] == 0 else -1
            vuelta = (mueve(casas, ala.get("c") or {}) or 0) * sg
            aid = f"x-{mid}-{ala['lado']}"
            if vuelta <= -2 and aid not in ya:
                crudo[:] = [a for a in crudo if not (a.get("mid") == mid and a.get("jug") == (n1, n2)[ala["lado"]])]
                crudo.append({"id": aid, "inicio": ini, "de": f"{mid}|{(n1, n2)[ala['lado']]}", "titulo": f"↩️ El dinero se ha dado la vuelta en {(n1, n2)[ala['lado']]}",
                              "texto": f"La cuota ha vuelto {abs(vuelta):.1f}".replace(".", ",") + f" pts desde el aviso de las {ala['hora']}."
                                       f" Si no has entrado, mejor no entrar · {n1} vs {n2} · {h:%d/%m %H:%M}"})
                ya.add(aid)
                apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini, "tipo": "vuelta",
                        "jugador": (n1, n2)[ala["lado"]], "lado": ala["lado"], "casa": "", "cuota": "", "justa_pin": "",
                        "apertura": "", "pts": round(vuelta, 1)})
                nuevos += 1
        # en la última hora y cuarto el mercado está más afinado: basta un movimiento menor
        umbral = 1.5 if (datetime.fromisoformat(ini.replace("Z", "+00:00")) - ahora) <= timedelta(minutes=75) else 2.5
        if abs(paso) >= umbral and paso * total > 0 and abs(total) < 7 and 1.3 <= mejor[1][lado] <= 4 and vale(rks[lado], sup):
            aid = f"v-{mid}-{lado}-{int(abs(total) // 2.5)}"
            if aid not in ya:
                e["al"] = {"lado": lado, "c": casas, "hora": hora}
                cu = f"{mejor[1][lado]:.2f}".replace(".", ",")
                pl = p if lado == 0 else 1 - p
                crudo.append({
                    "id": aid, "inicio": ini, "min": round(1 / pl, 2), "casa": mejor[0], "cuota": mejor[1][lado], "val": mejor[1][lado] * pl >= 1, "mid": mid, "jug": (n1, n2)[lado], "partido": f"{n1} vs {n2} · {h:%d/%m %H:%M}", "titulo": f"⏱️ Empieza a entrar dinero en {(n1, n2)[lado]}",
                    "texto": f"{abs(paso):.1f}".replace(".", ",") + f" pts desde las {e['hora']} · mejor cuota {cu} en {mejor[0]}"
                             f" · {n1} vs {n2} · {h:%d/%m %H:%M}"})
                apunta({"visto": datetime.now(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": mid, "inicio": ini, "tipo": "vigia",
                        "jugador": (n1, n2)[lado], "lado": lado, "casa": mejor[0], "cuota": mejor[1][lado], "justa_pin": "",
                        "apertura": "", "pts": round(abs(total), 1)})
                nuevos += 1
        est[mid] = dict(e, ult=p, hora=hora, uc=casas, cb={**casas, **(e.get("cb") or {})})
    for mid, pin in ({} if es_bet else pins).items():
        if mid in est:
            est[mid]["pin"] = (1 / pin[0]) / (1 / pin[0] + 1 / pin[1])
    precios = {x["matchId"]: {} if es_bet else leer(x)[1] for x in datos}   # la foto de bet365 no vale como precio de ahora
    try:
        import confirma
        confirma.aplicar(crudo, ahora)   # cuota exacta en las casas españolas antes de avisar
        for m, v in confirma.leer().get("p", {}).items() if es_bet else ():
            if m in precios and v["t"] == ahora.isoformat():
                precios[m] = dict(v["c"])
        for a in crudo:
            if a.get("wes") and a["id"] not in ya0 and a.get("mid") in precios:
                l = (cerca[a["mid"]][1:3]).index(a["jug"])
                precios[a["mid"]].setdefault("Winamax", [a["wmx"], 0] if l == 0 else [0, a["wmx"]])
    except Exception as ex:
        print("Vigía: aviso confirmar:", type(ex).__name__, ex)
    for a in crudo:   # bet365 sin comprobar (sin cupo o fallo): mejor callar que avisar con una cuota vieja
        if a.get("bet") and a.get("val") and not a.get("conf"):
            a["val"] = False
            nuevos -= 1
            print("Vigía: bet365 sin comprobar, no se avisa:", a["jug"])
    try:
        # hay avisos nuevos y en esta mirada no tocaba Winamax: se pregunta solo por los días de esos avisos
        if nuevos and not any("Winamax" in c for c in precios.values()) and any(a.get("val") and a["id"] not in ya0 and not a.get("wes") for a in crudo):
            mids = {a["mid"] for a in crudo if a["id"] not in ya0 and not a.get("wes") and a.get("mid") in cerca}
            dn = sorted({"today" if datetime.fromisoformat(cerca[m][0].replace("Z", "+00:00")).astimezone(MADRID).date() == hoy else "+1" for m in mids})
            for m, c in winamax(dn).items():
                if m in precios:
                    precios[m] = {**precios[m], "Winamax": c}
        pon_winamax(crudo, precios, cerca)
    except Exception as ex:
        print("Vigía: aviso Winamax:", ex)
    try:
        if es_pin:
            apunta_rastreo(datos, cerca)
        import duracion
        duracion.actualizar(crudo, precios, {m: (v[1], v[2]) for m, v in cerca.items()}, ahora)
    except Exception as ex:
        print("Vigía: aviso duración:", ex)
    # se olvidan los partidos ya empezados
    est = {k: v for k, v in est.items() if datetime.fromisoformat(v["ini"].replace("Z", "+00:00")) > ahora}
    ESTADO.write_text(json.dumps(est, separators=(",", ":")), encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from combinar import combinar
    LENTAS_RUTA.parent.mkdir(parents=True, exist_ok=True)
    if datos and not es_bet:  # una respuesta vacía no cuenta como mirada: así salta la alarma ⚠️
        (LENTAS_RUTA.parent / "vigia_ult.json").write_text(json.dumps({"t": ahora.isoformat()}), encoding="utf-8")
    LENTAS_RUTA.write_text(json.dumps(LENTAS, ensure_ascii=False), encoding="utf-8")
    try:
        from combinar import info, torneo
        vis = {r.get("matchId"): r for r in json.loads((RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8")).values()}
        for a in crudo:
            if a.get("mid") and not a.get("tor") and torneo(vis.get(a["mid"])):
                a["tor"] = torneo(vis[a["mid"]])
            if a.get("mid") and not a.get("i") and info(vis.get(a["mid"])):
                a["i"] = info(vis[a["mid"]])
    except Exception as ex:
        print("Vigía: aviso torneo:", ex)
    al["dinero_crudo"] = crudo
    al["dinero"] = combinar(crudo)
    import historial
    historial.registrar(al["dinero"])
    try:
        if not es_bet:   # la foto de bet365 no es un precio de ahora
            historial.cogible({x["matchId"]: leer(x)[1] for x in datos}, {m: [v[1], v[2]] for m, v in cerca.items()}, ahora)
    except Exception as ex:
        print("Vigía: aviso cuota cogible:", type(ex).__name__, ex)
    ALERTAS.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    print(f"Vigía: {len(datos)} partidos mirados, {nuevos} avisos nuevos")


if __name__ == "__main__":
    if "APIFY_TOKEN" not in os.environ:
        sys.exit("Falta APIFY_TOKEN")
    main()
