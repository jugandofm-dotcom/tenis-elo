"""Chuleta automática: cuotas mínimas de todos los partidos programados hoy y mañana (ATP, Challenger, WTA, WTA 125).

Usa el Elo propio (datos/elo/elo.json), el saque/resto (datos/saque_resto/saque_resto.json) y la velocidad medida
de cada torneo. No busca cuotas de las casas: da la cuota mínima a partir de la cual hay valor.

Genera docs/index.html (la página que se ve en el móvil) y datos/chuletas/AAAA-MM-DD.csv
Uso: APIFY_TOKEN=... python scripts/chuleta.py      |   python scripts/chuleta.py --archivo programados.json
"""
import functools
import csv, html, json, os, re, sys, urllib.request
from urllib.parse import quote
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import modelo
import analisis as AN
from combinar import combinar, vale
import prevision as PV
import nombres as NB
import combinar as COMB
import dobles as DB

RAIZ = Path(__file__).resolve().parent.parent
TOURS = ["atp", "wta", "challenger-men", "challenger-women"]
SEXO = {"atp": "hombres", "challenger-men": "hombres", "wta": "mujeres", "challenger-women": "mujeres"}
CIRC = {"atp": "ATP", "challenger-men": "CH", "wta": "WTA", "challenger-women": "WTA"}
NOMBRE_CIRC = {"atp": "ATP", "challenger-men": "Challenger", "wta": "WTA", "challenger-women": "WTA 125"}
VALOR_MIN = {"atp": 3, "challenger-men": 5, "wta": 4, "challenger-women": 5}
SUP = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}
SLAMS = ("australian open", "french open", "roland garros", "wimbledon", "us open")
PESO_ELO = int(os.environ.get("PESO_ELO", "85"))
MADRID = timezone(timedelta(hours=1))


def programados():
    entrada = {"mode": "matches", "dateFrom": "today", "dateTo": "+1", "tours": TOURS, "matchType": "singles",
               "status": "scheduled", "includeStatistics": False, "includeOdds": False, "includeH2H": False,
               "includeRankings": True, "maxItems": 3000}
    url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
           f"?token={os.environ['APIFY_TOKEN']}&format=json&clean=1&timeout=900&maxTotalChargeUsd=0.2")
    req = urllib.request.Request(url, data=json.dumps(entrada).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=960) as r:
        return json.load(r)


def vistos(nuevos):
    """Junta los partidos de esta pasada con los ya vistos hoy y mañana: así los que ya han empezado
    (Flashscore deja de darlos como programados) siguen en la chuleta para el directo."""
    ruta = RAIZ / "datos" / "vistos.json"
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    hoy = datetime.now(MADRID).date()
    validos = {hoy.isoformat(), (hoy + timedelta(days=1)).isoformat()}
    todos = {mid: r for mid, r in d.items() if r.get("_dia") in validos}
    for r in nuevos:
        if r.get("matchId") and r.get("startTime"):
            r["_dia"] = datetime.fromisoformat(r["startTime"].replace("Z", "+00:00")).astimezone(MADRID).date().isoformat()
            todos[r["matchId"]] = r
    ruta.write_text(json.dumps(todos, ensure_ascii=False), encoding="utf-8")
    viejos = len(todos) - len(nuevos)
    if viejos > 0:
        print(f"Partidos ya empezados que se mantienen en la chuleta: {viejos}")
    return list(todos.values())


PROXIMOS = {}


def proximos():
    """Partidos ya programados de los próximos días (cuadros de la semana que viene). Se baja una vez al día."""
    ruta = RAIZ / "datos" / "proximos.json"
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if (datetime.now(timezone.utc) - datetime.fromisoformat(d["hora"])).total_seconds() < 20 * 3600 or "APIFY_TOKEN" not in os.environ:
            return d["jugadores"]
    except Exception:
        if "APIFY_TOKEN" not in os.environ:
            return {}
    entrada = {"mode": "matches", "dateFrom": "+2", "dateTo": "+8", "tours": TOURS, "matchType": "singles",
               "status": "scheduled", "includeStatistics": False, "includeOdds": False, "includeH2H": False,
               "includeRankings": False, "maxItems": 3000}
    url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
           f"?token={os.environ['APIFY_TOKEN']}&format=json&clean=1&timeout=600&maxTotalChargeUsd=0.08")
    try:
        req = urllib.request.Request(url, data=json.dumps(entrada).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=660) as r:
            datos = json.load(r)
    except Exception as ex:
        print("Aviso: no se pudieron bajar los próximos partidos:", ex)
        return {}
    jug = {}
    for x in datos:
        for k in ("player1", "player2"):
            pid = (x.get(k) or {}).get("playerId")
            if pid:
                jug.setdefault(pid, []).append([x.get("date"), x.get("tournament"), x.get("tour"), x.get("round") or ""])
    ruta.write_text(json.dumps({"hora": datetime.now(timezone.utc).isoformat(), "jugadores": jug}, ensure_ascii=False), encoding="utf-8")
    print(f"Próximos partidos: {len(datos)} ({len(jug)} jugadores)")
    return jug


def gasto_mes():
    try:
        url = f"https://api.apify.com/v2/users/me/usage/monthly?token={os.environ['APIFY_TOKEN']}"
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)["data"].get("totalUsageCreditsUsdAfterVolumeDiscount", 0)
    except Exception:
        return 0


def compactar_lineas(r):
    """Línea principal del mercado (media de las casas españolas) de ganador, total y hándicap de juegos."""
    om = [x for x in (r.get("oddsMarkets") or []) if x.get("scope") == "FULL_TIME" and x.get("odds")]
    g = {}
    for x in om:
        g.setdefault((x["market"], x.get("lineType") or "", x.get("line"), x["selection"]), []).append(x["odds"])
    med = lambda v: sum(v) / len(v)
    out = {}
    od = r.get("odds") or {}
    if od.get("player1OpeningAverage") and od.get("player2OpeningAverage"):
        out["apertura"] = [od["player1OpeningAverage"], od["player2OpeningAverage"]]
    a, b = g.get(("HOME_AWAY", "", None, "player1")), g.get(("HOME_AWAY", "", None, "player2"))
    if a and b:
        out["ganador"] = [round(med(a), 3), round(med(b), 3), min(len(a), len(b))]
        # cuota de cada casa y precio justo (media de las probabilidades sin margen de cada casa)
        casas = {}
        for x in om:
            if x["market"] == "HOME_AWAY" and x.get("bookmaker"):
                casas.setdefault(x["bookmaker"], {})[x["selection"]] = x["odds"]
        casas = {k: [v["player1"], v["player2"]] for k, v in casas.items() if v.get("player1") and v.get("player2")}
        # 1er set y "gana 2-0" (hándicap de sets -1,5) por casa, para las estrategias 2 y 2b
        s1, h2 = {}, {}
        for x in (r.get("oddsMarkets") or []):
            if not x.get("odds") or not x.get("bookmaker"):
                continue
            if x["market"] == "HOME_AWAY" and x.get("scope") == "FIRST_SET":
                s1.setdefault(x["bookmaker"], {})[x["selection"]] = x["odds"]
            if x["market"] == "OVER_UNDER" and x.get("scope") == "FULL_TIME" and x.get("lineType") == "SETS" and x.get("line") == 2.5:
                h2.setdefault(x["bookmaker"], {})[x["selection"]] = x["odds"]
        s1 = {k: [v["player1"], v["player2"]] for k, v in s1.items() if v.get("player1") and v.get("player2")}
        if s1:
            out["set1"] = s1
        # total de sets 2,5: [más (3 sets), menos (2 sets)]
        h2 = {k: [v.get("over"), v.get("under")] for k, v in h2.items() if v.get("over") and v.get("under")}
        if h2:
            out["sets25"] = h2
        if casas:
            out["casas"] = casas
            qs = [(1 / o1) / (1 / o1 + 1 / o2) for o1, o2 in casas.values()]
            out["justa"] = round(sum(qs) / len(qs), 4)
    try:
        out["alt"] = lineas_alt(om, out.get("justa"))
    except Exception as ex:
        print("Aviso líneas alternativas:", ex)
    cand = []
    for (mk, lt, ln, sel), v in g.items():
        if mk == "OVER_UNDER" and lt == "GAMES" and sel == "over" and ("OVER_UNDER", "GAMES", ln, "under") in g:
            u = g[("OVER_UNDER", "GAMES", ln, "under")]
            if min(len(v), len(u)) >= 2:
                cand.append((abs(med(v) - med(u)), ln, med(v), med(u), min(len(v), len(u))))
    porcasa = lambda mkt, l1, s1_, l2, s2_: {k: [v.get((l1, s1_)), v.get((l2, s2_))] for k, v in _pc(om, mkt).items()
                                             if v.get((l1, s1_)) and v.get((l2, s2_))}
    if cand:
        _, ln, o, u, n = min(cand)
        out["total"] = [ln, round(o, 3), round(u, 3), n]
        tc = porcasa("OVER_UNDER", ln, "over", ln, "under")
        if tc:
            out["total_c"] = tc
    cand = []
    for (mk, lt, ln, sel), v in g.items():
        if mk == "ASIAN_HANDICAP" and lt == "GAMES" and sel == "player1" and ln is not None:
            u = g.get(("ASIAN_HANDICAP", "GAMES", -ln, "player2"))
            if u and min(len(v), len(u)) >= 2:
                cand.append((abs(med(v) - med(u)), ln, med(v), med(u), min(len(v), len(u))))
    if cand:
        _, ln, o, u, n = min(cand)
        out["hcp"] = [ln, round(o, 3), round(u, 3), n]
        hc = porcasa("ASIAN_HANDICAP", ln, "player1", -ln, "player2")
        if hc:
            out["hcp_c"] = hc
    return out


def casas_del_reves(om, p):
    """Casas que mandan el hándicap con los jugadores cambiados: con +juegos no se puede cubrir menos veces que ganar, ni con −juegos más."""
    mal = set()
    for casa, v in _pc(om, "ASIAN_HANDICAP").items():
        for (ln, s), o in v.items():
            o2 = v.get((-ln, "player2")) if s == "player1" and ln else None
            if o and o2:
                q = (1 / o) / (1 / o + 1 / o2)
                if (ln > 0 and q < p - .03) or (ln < 0 and q > p + .03):
                    mal.add(casa)
    return mal


def lineas_alt(om, p=None):
    """Todas las líneas de juegos con dos casas o más, para la fun del día: {"h"|"t": [[línea, prob. justa del jugador 1 / del más, {casa: [cuota, cuota]}]]}."""
    out = {}
    for c, mkt, s1, s2, sg in (("h", "ASIAN_HANDICAP", "player1", "player2", -1), ("t", "OVER_UNDER", "over", "under", 1)):
        d = {}
        if c == "h" and p is None:
            continue
        mal = casas_del_reves(om, p) if c == "h" else ()
        for casa, v in _pc(om, mkt).items():
            if casa in mal:
                continue
            for (ln, s), o in v.items():
                o2 = v.get((sg * ln, s2)) if s == s1 and ln is not None else None
                if o and o2 and min(o, o2) > 1:
                    d.setdefault(ln, {})[casa] = [o, o2]
        L = []
        for ln, cs in sorted(d.items()):
            if len(cs) >= 2 and any(1.12 <= x <= 2.1 for o in cs.values() for x in o):
                q = sum((1 / a) / (1 / a + 1 / b) for a, b in cs.values()) / len(cs)
                L.append([ln, round(q, 4), {k: v for k, v in cs.items() if k in MIS_CASAS}])
        if L:
            out[c] = L
    return out


def _pc(om, mercado):
    """{casa: {(línea, selección): cuota}} de un mercado de juegos."""
    d = {}
    for x in om:
        if x["market"] == mercado and (x.get("lineType") or "") == "GAMES" and x.get("bookmaker"):
            d.setdefault(x["bookmaker"], {})[(x.get("line"), x["selection"])] = x["odds"]
    return d


def vigila_casas(lin, dia):
    """⚠️ Si una de tus casas no aparece en ningún partido de una foto con 8 o más partidos, avisa en la app
    (así no vuelve a pasar lo de Winamax, que estuvo días sin cuotas sin que nadie se diera cuenta)."""
    if len(lin) < 8:
        return
    # bet365 sale solo en algunos partidos y Betfair no tiene fuente gratis ahora: se vigilan las que deben salir siempre
    cuenta = {k: 0 for k in ("Sportium", "Versus", "Betway", "Codere", "Winamax")}
    for v in lin.values():
        for k in (v.get("casas") or {}):
            nom = MIS_CASAS.get(k, k)
            if nom in cuenta:
                cuenta[nom] += 1
    faltan = [k for k, n in cuenta.items() if n == 0]
    for k in faltan:
        print(f"Aviso: {k} no aparece en ningún partido del {dia}")
        DINERO.append({"id": f"casa-{k}-{dia}", "inicio": (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat().replace("+00:00", "Z"),
                       "titulo": f"⚠️ No llegan cuotas de {k}",
                       "texto": f"En la foto de cuotas del {dia[8:10]}/{dia[5:7]} {k} no sale en ninguno de los {len(lin)} partidos. "
                                f"Puede que la fuente haya cambiado: díselo a Claude."})


def _foto(carpeta, dia, desde, con_pinnacle):
    ruta_m = carpeta / f"{dia}.json"
    reciente = ruta_m.exists() and (datetime.now().timestamp() - ruta_m.stat().st_mtime) < 20 * 60 \
        and os.environ.get("GITHUB_ACTIONS") != "true"
    if ruta_m.exists() and os.environ.get("GITHUB_ACTIONS") == "true":
        try:  # en GitHub la fecha del archivo no sirve: se usa la hora guardada dentro
            h = json.loads(ruta_m.read_text(encoding="utf-8"))["hora"]
            t = datetime.strptime(f"{datetime.now(MADRID).year}/{h}", "%Y/%d/%m %H:%M").replace(tzinfo=MADRID)
            reciente = (datetime.now(MADRID) - t).total_seconds() < 20 * 60
        except Exception:
            reciente = False
    if reciente:
        print(f"Líneas del {dia} descargadas hace menos de 20 minutos: se reutilizan.")
    else:
        if gasto_mes() > float(os.environ.get("TOPE_MES", "4")):
            print("Gasto de Apify del mes por encima del tope: no se descargan líneas.")
        else:
            entrada = {"mode": "matches", "dateFrom": desde, "dateTo": desde, "tours": TOURS, "matchType": "singles",
                       "status": "scheduled", "includeStatistics": False, "includeH2H": False, "includeRankings": False,
                       "includeOdds": True, "oddsCountry": "ES",
                       # las fotos de HOY solo necesitan el ganador (para seguir el dinero); la de mañana a las 21:37, todos los mercados
                       "oddsMarkets": "match-winner" if desde == "today" else "all", "maxItems": 1500}
            url = (f"https://api.apify.com/v2/acts/crawlplant~flashscore-tennis/run-sync-get-dataset-items"
                   f"?token={os.environ['APIFY_TOKEN']}&format=json&clean=1&timeout=900&maxTotalChargeUsd=0.15")
            req = urllib.request.Request(url, data=json.dumps(entrada).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=960) as r:
                datos = json.load(r)
            lin = {x["matchId"]: compactar_lineas(x) for x in datos if x.get("matchId")}
            lin = {k: v for k, v in lin.items() if v}
            # Winamax no sale en la lista española de Flashscore: se toma de la alemana (Winamax.de; la francesa ya no da cuotas)
            try:
                ent_fr = dict(entrada, oddsCountry="DE", oddsMarkets="match-winner")
                req = urllib.request.Request(url.replace("maxTotalChargeUsd=0.15", "maxTotalChargeUsd=0.08"),
                                             data=json.dumps(ent_fr).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=960) as r:
                    fr = json.load(r)
                nw = 0
                for x in fr:
                    for b in ((x.get("odds") or {}).get("bookmakers") or []):
                        if b.get("bookmaker") in ("Winamax", "Winamax.de") and b.get("player1") and b.get("player2") and x.get("matchId") in lin \
                                and lin[x["matchId"]].get("casas") is not None:
                            lin[x["matchId"]]["casas"]["Winamax"] = [b["player1"], b["player2"]]
                            nw += 1
                print(f"Winamax (Flashscore Alemania; la lista francesa ya no da cuotas): {nw} partidos")
            except Exception as ex:
                print("Aviso: no se pudo leer Winamax:", ex)
            # bet365 ES, Betfair ES y Pinnacle (OddsPapi, 250 consultas gratis al mes: solo en la foto de la noche)
            if con_pinnacle or os.environ.get("PINNFEED_KEY"):
                try:
                    import oddspapi
                    import pinnfeed
                    nombres = {x["matchId"]: (x.get("player1Name") or (x.get("player1") or {}).get("name") or "",
                                              x.get("player2Name") or (x.get("player2") or {}).get("name") or "") for x in datos if x.get("matchId")}
                    ini_ = {x["matchId"]: x.get("startTime") for x in datos if x.get("matchId")}
                    if pinnfeed.enriquecer(lin, nombres, ini_) is None and con_pinnacle:   # PinnFeed aún a prueba: OddsPapi, solo de noche
                        oddspapi.enriquecer(lin, nombres, dia)
                    for v in lin.values():
                        p = v.get("pinnacle")
                        if p and p[0] and p[1]:
                            v["justa_es"] = v.get("justa")
                            v["justa"] = round((1 / p[0]) / (1 / p[0] + 1 / p[1]), 4)
                except Exception as ex:
                    print("Aviso OddsPapi:", ex)
            # historia de la cuota: se añade la foto anterior (19:43, 21:07...) y cuántas casas se han movido desde entonces
            try:
                ant = json.loads(ruta_m.read_text(encoding="utf-8")) if ruta_m.exists() else None
            except Exception:
                ant = None
            if ant:
                for mid, v in lin.items():
                    pv = ant["lineas"].get(mid)
                    if not pv or not pv.get("ganador"):
                        continue
                    v["hist"] = (pv.get("hist") or []) + [[ant["hora"][-5:], pv["ganador"][0], pv["ganador"][1]]]
                    pc, nc = pv.get("casas") or {}, v.get("casas") or {}
                    comunes = [k for k in nc if k in pc]
                    if comunes:
                        baja = sum(1 for k in comunes if nc[k][0] < pc[k][0] - 0.005)
                        sube = sum(1 for k in comunes if nc[k][0] > pc[k][0] + 0.005)
                        v["mov_casas"] = [baja, sube, len(comunes), ant["hora"][-5:]]
            if ant:  # los partidos que ya han empezado no vuelven en la foto: se conservan sus líneas
                for mid, pv in ant["lineas"].items():
                    if mid not in lin:
                        lin[mid] = pv
                    else:  # la foto de hoy solo trae el ganador: se conservan los demás mercados de la foto anterior
                        for k, v in pv.items():
                            lin[mid].setdefault(k, v)
            (carpeta / f"{dia}.json").write_text(json.dumps({"hora": datetime.now(MADRID).strftime("%d/%m %H:%M"), "lineas": lin},
                                                               separators=(",", ":")), encoding="utf-8")
            print(f"Líneas del mercado del {dia}: {len(lin)} partidos")
            vigila_casas(lin, dia)


def lineas_mercado():
    """Fotos de cuotas (casas españolas). LINEAS=1: las de mañana; LINEAS_HOY=1: las de hoy (los partidos que aún no
    han empezado, para ver el dinero mientras entra). ODDSPAPI=1 añade Pinnacle a la foto que se haga. Si no, usa las guardadas."""
    carpeta = RAIZ / "datos" / "lineas"
    carpeta.mkdir(parents=True, exist_ok=True)
    hoy = datetime.now(MADRID).strftime("%Y-%m-%d")
    manana = (datetime.now(MADRID) + timedelta(days=1)).strftime("%Y-%m-%d")
    pin = os.environ.get("ODDSPAPI") == "1"
    if os.environ.get("LINEAS_HOY") == "1":
        try:
            _foto(carpeta, hoy, "today", pin)
        except Exception as ex:
            print("Aviso: foto de cuotas de hoy:", ex)
    if os.environ.get("LINEAS") == "1":
        _foto(carpeta, manana, "+1", pin and os.environ.get("LINEAS_HOY") != "1")
    todas = {}
    for p in sorted(carpeta.glob("*.json"))[-3:]:
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, v in d["lineas"].items():
            todas[k] = dict(v, hora=d["hora"])
    return de_vigia(todas)


def de_vigia(todas):
    """Partidos que se quedaron fuera de la descarga de cuotas (programados más tarde): el vigía sí las mira cada hora.
    Sin esto la web enseñaba nuestra estimación sola (Friedsam-Siskova, 1 de enero de 2027: 57% contra el 43% de Pinnacle)."""
    try:
        v = json.loads((RAIZ / "datos" / "vigia.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return todas
    largo = {c: k for k, c in MIS_CASAS.items()}
    n = 0
    for mid, x in v.items():
        if (todas.get(mid) or {}).get("justa") is not None:
            continue
        casas = {largo.get(k, k): list(o) for k, o in (x.get("uc") or {}).items() if o and min(o[:2]) > 1}
        q = x.get("pin") or (sum(PV.sin_margen(*o[:2]) for o in casas.values()) / len(casas) if casas else None)
        if not q or not 0 < q < 1:
            continue
        m = dict(todas.get(mid) or {}, justa=round(q, 4), hora=x.get("hora") or "")
        if casas:
            m["casas"] = {**casas, **(m.get("casas") or {})}
            m.setdefault("ganador", [round(sum(o[i] for o in casas.values()) / len(casas), 3) for i in (0, 1)] + [len(casas)])
        todas[mid] = m
        n += 1
    if n:
        print(f"Cuotas del vigía para {n} partidos sin descarga")
    return todas


def cargar_tablas():
    elo = json.load(open(RAIZ / "datos" / "elo" / "elo.json", encoding="utf-8"))
    sr = json.load(open(RAIZ / "datos" / "saque_resto" / "saque_resto.json", encoding="utf-8"))
    idx = {sx: {j["id"]: j for j in lista} for sx, lista in elo.items()}
    return idx, sr


def datos_jugador(pid, nombre, sexo, sup, circ, superficie_calc, idx, sr):
    j = idx[sexo].get(pid)
    d = {"nombre": nombre}
    avisos = []
    if j:
        nsup = int(j.get(f"partidos_{sup}") or 0)
        w = 0.5 * min(1, nsup / 20)
        # Valoración de mercado (general y de la superficie)
        d["elo"] = float(j["valoracion"])
        d["elo_sup"] = float(j[f"val_{sup}"])
        if j["provisional"] == "sí":
            avisos.append(f"{nombre}: valoración provisional ({j['partidos']} partidos)")
        if j.get("retiradas_recientes"):
            ult = j["retiradas_recientes"].split(" | ")[-1]
            try:
                dias = (datetime.now(MADRID).date() - datetime.fromisoformat(ult[:10]).date()).days
                if dias <= 30:
                    avisos.append(f"{nombre}: retirada/walkover hace {dias} días ({ult})")
            except ValueError:
                pass
    else:
        avisos.append(f"{nombre}: sin Elo (no ha jugado ATP/Challenger/WTA/WTA 125 en 2025-2026)")
    t = sr.get(sexo, {})
    v = t.get("jugadores", {}).get(pid)
    if v:
        c = t["columnas"]
        ms = t["media_superficie"].get(sup, t["media_saque"])
        base = modelo.AVG[circ][superficie_calc] * 100
        d["spw"] = base + (v[c.index(f"saque_{sup}")] - ms)
        d["rpw"] = (100 - base) + (v[c.index(f"resto_{sup}")] - (100 - ms))
    return d, avisos


def analizar(partidos, idx, sr):
    filas = []
    for r in partidos:
        if r.get("tour") not in TOURS or r.get("matchType", "singles") != "singles":
            continue
        p1, p2 = r.get("player1") or {}, r.get("player2") or {}
        if not p1.get("playerId") or not p2.get("playerId"):
            continue
        sexo, circ = SEXO[r["tour"]], CIRC[r["tour"]]
        sup = SUP.get(r.get("surface") or "", "dura")
        superficie_calc = "indoor" if (r.get("indoor") and sup == "dura") else {"dura": "hard", "tierra": "clay", "hierba": "grass"}[sup]
        A, avA = datos_jugador(p1["playerId"], r.get("player1Name") or p1.get("name"), sexo, sup, circ, superficie_calc, idx, sr)
        B, avB = datos_jugador(p2["playerId"], r.get("player2Name") or p2.get("name"), sexo, sup, circ, superficie_calc, idx, sr)
        torneo = r.get("tournament") or ""
        vel = sr.get("torneos", {}).get(f"{sexo}|{torneo}")
        slam = any(s in torneo.lower() for s in SLAMS)
        m = {"circuito": circ, "superficie": {"hard": "dura", "clay": "tierra", "grass": "hierba", "indoor": "cubierta"}[superficie_calc],
             "grand_slam": slam, "next_gen": "next gen" in torneo.lower() and r["tour"] == "atp",
             "A": A, "B": B, "peso_elo": PESO_ELO, "peso_elo_sup": 100}
        if vel is not None:
            m["velocidad_torneo"] = vel
        an, vmin = None, VALOR_MIN[r["tour"]]
        try:
            rm = modelo.modelo(m)
            try:
                an = AN.analizar(p1["playerId"], p2["playerId"], sup, vel, rm)
            except Exception:
                an = None
            mkr = LINEAS.get(r.get("matchId"), {})
            if an and mkr.get("justa"):
                # Con mercado: precio justo del mercado + un toque pequeño por forma (lo único que el backtest respalda;
                # el físico y el H2H ya los cuenta de sobra el mercado). Ver scripts/backtest_ajustes.py
                forma = sum(x for x, t in an["ajustes"] if t.startswith("forma"))
                an["final_modelo"] = an["final"]
                an["final"] = max(0.03, min(0.97, mkr["justa"] + PESO_FORMA * forma / 100))
                an["desde_mercado"] = True
            if an:
                # Las cuotas salen de la probabilidad final; con confianza baja se exige +2% de valor
                m["prob_objetivo"] = an["final"]
                if an["conf"] <= 2:
                    vmin += 2
            c = modelo.chuleta(m, valor_min=vmin)
        except Exception as e:  # datos raros: se marca y se sigue
            c = {"prob_A": None, "filas": [], "avisos": [f"Error del modelo: {e}"], "linea_justa_handicap": None, "linea_justa_total": None}
        c["valor_exigido"] = vmin
        hora = ""
        if r.get("startTime"):
            hora = datetime.fromisoformat(r["startTime"].replace("Z", "+00:00")).astimezone(MADRID).strftime("%d/%m %H:%M")
        try:
            rfin = modelo.modelo(m)
        except Exception:
            rfin = None
        sup_txt = "cubierta" if superficie_calc == "indoor" else sup
        filas.append({"sup_txt": sup_txt, "rfin": rfin, "mk": LINEAS.get(r.get("matchId"), {}), "an": an, "r": r, "c": c, "hora": hora, "torneo": torneo, "circ": NOMBRE_CIRC[r["tour"]], "sup": sup,
                      "vel": vel, "A": A, "B": B, "avisos": avA + avB + c.get("avisos", [])})
    filas.sort(key=lambda f: (f["r"].get("startTime") or "", f["circ"], f["torneo"]))
    return filas


FICHAS = {}
LINEAS = {}
PESO_FORMA = 0.25
# Casas del usuario que aparecen en los datos de Flashscore España (bet365, Winamax y Solcasino no salen)
MIS_CASAS = {"Sportium.es": "Sportium", "Versus.es": "Versus", "Betway": "Betway", "Codere": "Codere", "Winamax": "Winamax",
             "bet365": "bet365", "Betfair": "Betfair"}  # bet365 y Betfair: de OddsPapi (bet365.es, betfair.es)


def ficha(pid):
    if pid not in FICHAS:
        ruta = RAIZ / "docs" / "jugadores" / f"{pid}.json"
        FICHAS[pid] = json.load(open(ruta, encoding="utf-8")) if pid and ruta.exists() else None
    return FICHAS[pid]


def dr(st):
    """Dominance Ratio: % puntos ganados al resto / % puntos perdidos al saque."""
    if not st or st[0] is None or st[1] is None or st[0] >= 100:
        return None
    return round(st[1] / (100 - st[0]), 2)


METRICAS = [  # (índice, nombre, mayor es mejor, cómo calcular por partido)
    ("1.er saque dentro", True, lambda x: x[4]),
    ("puntos con 1.er saque", True, lambda x: x[5]),
    ("puntos con 2.º saque", True, lambda x: x[6]),
    ("bolas de break salvadas", True, lambda x: 100 * x[7] / x[8] if x[8] else None),
    ("bolas de break convertidas", True, lambda x: 100 * x[9] / x[10] if x[10] else None),
    ("aces por juego de saque", True, lambda x: x[2] / x[11] if x[11] else None),
    ("dobles faltas por juego de saque", False, lambda x: x[3] / x[11] if x[11] else None),
]


def fortalezas(st, año):
    """Compara el partido con la media del año: devuelve (fortalezas, debilidades) con los 2 mayores desvíos."""
    desv = []
    for nombre, mejor_alto, fn in METRICAS:
        v = fn(st)
        hist = [fn(x) for x in año if fn(x) is not None]
        if v is None or len(hist) < 5:
            continue
        m = sum(hist) / len(hist)
        sd = (sum((h - m) ** 2 for h in hist) / len(hist)) ** 0.5 or 1
        z = (v - m) / sd * (1 if mejor_alto else -1)
        fmt = (lambda y: f"{y:.2f}") if "por juego" in nombre else (lambda y: f"{y:.0f}%")
        desv.append((z, f"{nombre} {fmt(v)} (media {fmt(m)})"))
    desv.sort()
    return [t for z, t in desv[::-1][:2] if z >= 0.75], [t for z, t in desv[:2] if z <= -0.75]


def rendimiento(pid):
    """Rendimiento de la semana y del partido anterior (columnas como en fichas.py)."""
    f = ficha(pid)
    if not f or not f["partidos"]:
        return None
    hoy = datetime.now(MADRID).date()
    dias = lambda x: (hoy - datetime.fromisoformat(x).date()).days
    ps = [p for p in f["partidos"] if p[12] != "walkover"]
    semana = [p for p in ps if dias(p[0]) <= 7]
    sem = None
    if semana:
        g = sum(p[10] for p in semana)
        esp = [p for p in semana if p[14] is not None]
        sem = {"g": g, "p": len(semana) - g, "min": sum(p[13] or 0 for p in semana),
               "vs": round(sum(p[10] - p[14] / 100 for p in esp), 2) if esp else None}
    año = [p[16] for p in ps if dias(p[0]) <= 365 and p[16]]
    mspw = sum(x[0] for x in año) / len(año) if año else None
    mrpw = sum(x[1] for x in año) / len(año) if año else None
    fechas_mto = {m[0] for m in (f.get("mto") or [])}

    def info(pp):
        st = pp[16]
        return {"fecha": pp[0], "torneo": pp[1], "ronda": pp[5], "rival": pp[7], "val_rival": pp[8], "gana": pp[10], "res": pp[11],
                "estado": pp[12], "min": pp[13], "prob": pp[14],
                "spw": st[0] if st else None, "rpw": st[1] if st else None,
                "dspw": round(st[0] - mspw, 1) if st and mspw else None, "drpw": round(st[1] - mrpw, 1) if st and mrpw else None,
                "dias": dias(pp[0]), "dr": dr(st) if st else None, "mto": pp[0] in fechas_mto,
                "cuota": pp[18] if len(pp) > 18 else None,
                "fd": fortalezas(st, año) if st else ([], [])}
    a = info(ps[0]) if ps else None
    sem_det = [info(pp) for pp in semana]
    media = lambda l: round(sum(l) / len(l), 2) if l else None
    drs = lambda cond: media([dr(p[16]) for p in ps if p[16] and dr(p[16]) is not None and cond(p)])
    medias = {"semana": drs(lambda p: dias(p[0]) <= 7), "temporada": drs(lambda p: p[0][:4] == str(hoy.year)),
              "historico": drs(lambda p: True),
              # DR habitual en sus victorias y en sus derrotas (sin contar esta semana), para medir la forma sin el sesgo de ir ganando
              "gana": drs(lambda p: dias(p[0]) > 7 and p[10]), "pierde": drs(lambda p: dias(p[0]) > 7 and not p[10])}
    mto = [m for m in (f.get("mto") or []) if dias(m[0]) <= 14]
    return {"sem": sem, "ant": a, "sem_det": sem_det, "dr": medias, "mto": mto, "mto_temp": (f.get("mto") or [[None] * 5])[0][4] if f.get("mto") else None}


def linea_partido(a):
    """Una línea con el detalle de un partido: resultado frente a lo esperado, nivel, DR, fortalezas y debilidades."""
    e = html.escape
    gp = "G" if a["gana"] else "P"
    rend = ""
    if a["prob"] is not None:
        if a["gana"] and a["prob"] < 45:
            etiqueta, clase = "sobre-rindió (ganó sin ser favorito)", "pos"
        elif not a["gana"] and a["prob"] > 55:
            etiqueta, clase = "infra-rindió (perdió siendo favorito)", "neg"
        else:
            etiqueta, clase = "según lo esperado", ""
        rend = f" · casas {a['prob']}% → <span class='{clase}'>{etiqueta}</span>"
    st = ""
    if a["spw"] is not None:
        f = lambda v, d: f"{v:.0f}%" + ("" if d is None else f" ({d:+.0f})")
        st = f" · saque {f(a['spw'], a['dspw'])}, resto {f(a['rpw'], a['drpw'])}"
        if a["dspw"] is not None and a["drpw"] is not None:
            tot = a["dspw"] + a["drpw"]
            if tot >= 5:
                st += f" → <span class='pos'>por encima de su nivel ({tot:+.0f})</span>"
            elif tot <= -5:
                st += f" → <span class='neg'>por debajo de su nivel ({tot:+.0f})</span>"
            else:
                st += f" → nivel normal ({tot:+.0f})"
    if a["dr"] is not None:
        lect = "derrota" if a["dr"] < 1 else "ajustada" if a["dr"] <= 1.5 else "contundente"
        st += f" · <b class='{'neg' if a['dr'] < 1 else 'pos' if a['dr'] > 1.5 else ''}'>Dominio {a['dr']:.2f}</b> ({lect})"
    fo, de = a["fd"]
    if fo:
        st += " · 🟢 " + "; ".join(e(x) for x in fo)
    if de:
        st += " · 🔴 " + "; ".join(e(x) for x in de)
    ret = " <b class='neg'>RETIRADA</b>" if a["estado"] == "retirada" and not a["gana"] else ""
    mto = " <b class='neg'>🚩 MTO</b>" if a.get("mto") else ""
    mins = f", {int(a['min'])} min" if a["min"] else ""
    val = f" ({a['val_rival']})" if a["val_rival"] else ""
    cuando = "hoy" if a["dias"] == 0 else "ayer" if a["dias"] == 1 else f"hace {a['dias']} d"
    ronda = f" {e(a['ronda'])}" if a.get("ronda") else ""
    st = re.sub(r"(\d)\.(\d)", r"\1,\2", st)  # decimales con coma
    return f"<b>{a['fecha'][8:10]}/{a['fecha'][5:7]}</b> ({cuando}){ronda}: <b class='{'pos' if a['gana'] else 'neg'}'>{gp}</b> vs {e(a['rival'])}{val} {e(a['res'])}{mins}{ret}{mto}{rend}{st}"


def texto_rend(nombre, r):
    e = html.escape
    if not r:
        return f"<div class='rd'><b>{e(nombre)}</b>: sin historial en nuestros datos</div>"
    partes = []
    s = r["sem"]
    if s:
        vs = "" if s["vs"] is None else f", <span class='{'pos' if s['vs'] > 0 else 'neg' if s['vs'] < 0 else ''}'>{s['vs']:+.1f} vs. casas</span>"
        partes.append(f"semana {s['g']}-{s['p']}, {round(s['min'] / 60, 1)} h{vs}")
    else:
        partes.append("sin partidos en los últimos 7 días")
    lista = r.get("sem_det") or []
    if lista:
        partes.append("partidos de la semana:<ul class='ps'>" + "".join(f"<li>{linea_partido(a)}</li>" for a in lista) + "</ul>")
    elif r["ant"]:
        partes.append("anterior: " + linea_partido(r["ant"]))
    for x in r.get("mto") or []:
        partes.insert(0, f"<b class='neg'>🚩 MTO {e(x[0][8:10] + '/' + x[0][5:7])} en {e(x[1])}</b>"
                         + (f" ({e(x[2])}, {x[3]} min)" if x[2] else "") + (f", {x[4]} MTO esta temporada" if x[4] else ""))
    m = r.get("dr") or {}
    fmt = lambda v: "–" if v is None else f"<span class='{'neg' if v < 1 else 'pos' if v > 1.5 else ''}'>{v:.2f}</span>"
    partes.append(f"Dominio medio: semana {fmt(m.get('semana'))}, temporada {fmt(m.get('temporada'))}, histórico {fmt(m.get('historico'))}")
    return f"<div class='rd'><b>{e(nombre)}</b>: " + " · ".join(partes) + "</div>"


def forma_detalle(nombre, r):
    """Tarjeta visual con el DR medio (semana, temporada, histórico) y el detalle de cada partido de la semana."""
    e = html.escape
    if not r:
        return f"<div class='fd'><h5>{e(nombre)}</h5><p class='vacio'>Sin historial en nuestros datos.</p></div>"
    m = r.get("dr") or {}
    def chip(t, v):
        if v is None:
            return f"<div class='drc'><span>{t}</span><b>–</b></div>"
        cls = "neg" if v < 1 else "pos" if v > 1.3 else ""
        return f"<div class='drc {cls}'><span>{t}</span><b>{v:.2f}</b></div>".replace(".", ",")
    s_ = r.get("sem")
    cab = (f"semana {s_['g']}-{s_['p']} · {round(s_['min'] / 60, 1)} h en pista".replace(".", ",")
           + ("" if s_.get("vs") is None else f" · <span class='{'pos' if s_['vs'] > 0 else 'neg' if s_['vs'] < 0 else ''}'>{s_['vs']:+.1f} victorias frente a lo que esperaban las casas</span>".replace(".", ",", 1))
           if s_ else "sin partidos en los últimos 7 días")
    mto = "".join(f"<div class='aviso'>🚩 Atención médica el {e(x[0][8:10] + '/' + x[0][5:7])} en {e(x[1])}"
                  + (f" ({e(x[2])}, {x[3]} min)" if x[2] else "") + (f" · {x[4]} esta temporada" if x[4] else "") + "</div>"
                  for x in (r.get("mto") or []))
    lista = r.get("sem_det") or ([r["ant"]] if r.get("ant") else [])
    tit = "Partidos de esta semana" if r.get("sem_det") else "Su último partido"
    filas = "".join(f"<li>{linea_partido(a)}</li>" for a in lista)
    return (f"<div class='fd'><h5>{e(nombre)}</h5><div class='drs'>{chip('Dominio, semana', m.get('semana'))}{chip('Temporada', m.get('temporada'))}{chip('Desde 2025', m.get('historico'))}</div>"
            f"<p class='fdc'>{cab}</p>{mto}" + (f"<h6>{tit}</h6><ul class='ps'>{filas}</ul>" if filas else "") + "</div>")


def bloque_yield(an, mk, hj, tj):
    """Tabla de yield histórico de cada jugador en ganador, hándicap y más/menos, y una frase con el dato más llamativo."""
    if not an:
        return "", ""
    A, B = an["A"]["nombre"], an["B"]["nombre"]
    if mk and mk.get("ganador"):
        cA, cB = mk["ganador"][0], mk["ganador"][1]
    else:
        cA, cB = 1 / an["final"], 1 / (1 - an["final"])
    LhA = mk["hcp"][0] if mk and mk.get("hcp") else hj
    Lt = mk["total"][0] if mk and mk.get("total") else tj
    yA = AN.yields(an["id1"], cA, LhA, Lt) or {}
    yB = AN.yields(an["id2"], cB, None if LhA is None else -LhA, Lt) or {}
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    fx = lambda v: f"{v:+g}".replace(".", ",")

    def c(d):
        if not d or not d.get("n"):
            return "<td class='nu'>sin datos</td>"
        y = 0.0 if abs(d["y"]) < 0.005 else d["y"]
        cl = "pos" if y > 0 else "neg" if y < 0 else ""
        return f"<td><b class='{cl}'>{y:+.0%}</b> <small>({d['n']}{', pocos' if d['n'] < 15 else ''})</small></td>"
    lt = "–" if Lt is None else f"{Lt:g}".replace(".", ",")
    cab = f"<tr><th></th><th>Ganador</th><th>Hándicap</th><th>Más de {lt}</th><th>Menos de {lt}</th></tr>"

    def fila(n, o, L, y):
        return (f"<tr><td><b>{html.escape(n)}</b><br><small>cuota {nf(o)}" + (f" · hcp {fx(L)}" if L is not None else "") + "</small></td>"
                + c(y.get("gan")) + c(y.get("hcp")) + c(y.get("mas")) + c(y.get("menos")) + "</tr>")
    tabla = (f"<div class='yi'><h4>Yield histórico a cuotas y líneas parecidas</h4><table>{cab}{fila(A, cA, LhA, yA)}"
             f"{fila(B, cB, None if LhA is None else -LhA, yB)}</table><div class='nu'>Rentabilidad de haber apostado siempre a ese jugador: "
             f"ganador a cuotas ±20% de las de hoy (2025-26); hándicap y más/menos en sus partidos con línea ±1,5 juegos (2026, cuota media de cierre). "
             f"Entre paréntesis, nº de partidos; con menos de 15, tómalo con cautela.</div></div>")
    nombres = {"gan": "a ganador", "hcp": "a su hándicap", "mas": "al más de juegos en partidos", "menos": "al menos de juegos en partidos"}
    cand = [(abs(d["y"]), n, k, d) for n, y in ((A, yA), (B, yB)) for k, d in y.items() if d and d.get("n", 0) >= 15 and abs(d["y"]) >= 0.10]
    frase = ""
    if cand:
        _, n, k, d = max(cand, key=lambda z: z[0])
        frase = f"Apostar {nombres[k]} de {n} en condiciones parecidas habría dado un {d['y']:+.0%} ({d['n']} partidos)."
    return tabla, frase


# ---------- Parte visual: valor, forma, semana y mapa del día ----------
VALOR_CAT = [(0.06, "Valor claro", "var(--ok)"), (0.04, "Bastante valor", "#3f9d5d"), (0.02, "Valor (apostable)", "#86c77f"),
             (-0.03, "Cuota justa", "var(--mid)"), (-9, "Sin valor", "var(--ko)")]


def mejor_casa(mk, lado):
    """(cuota, casa) más alta entre tus casas para el jugador 0/1; si no hay, la media del mercado."""
    c = [(v[lado], MIS_CASAS[k]) for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS]
    if c:
        return max(c)
    return (mk["ganador"][lado], "media") if mk.get("ganador") else (None, None)
MUESTRA = [(0, "#ffffff", "sin partidos esta semana"), (1, "var(--ko)", "1 partido"), (2, "#e67e22", "2 partidos"),
           (3, "#8fd08a", "3 partidos"), (4, "var(--ok)", "4 o más")]
RONDA = {"Q1": "Q1", "Q2": "Q2", "Q3": "Q3", "1/64-finals": "R128", "1/32-finals": "R64", "1/16-finals": "R32",
         "1/8-finals": "R16", "Quarter-finals": "QF", "Semi-finals": "SF", "Final": "F"}


def cat_valor(v):
    for lim, nom, col in VALOR_CAT:
        if v >= lim:
            return nom, col
    return VALOR_CAT[-1][1:]


def col_muestra(n):
    return MUESTRA[min(n, 4)][1]


def cabecera_visual(A, B, id1, id2, pA, mk, rA, rB):
    """Cuotas del mercado = nuestras cuotas + forma + H2H, en cajas de colores. Devuelve (html, puntos del mapa)."""
    e = html.escape
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    if pA is None:
        return {}, []
    pB = 1 - pA
    fa, na = AN.forma_num(rA)
    fb, nb = AN.forma_num(rB)
    g1, g2 = AN.h2h(id1, id2)
    cajas = []
    pts = []
    if mk.get("ganador"):
        (oA, kA), (oB, kB) = mejor_casa(mk, 0), mejor_casa(mk, 1)
        vA, vB = pA * oA - 1, pB * oB - 1
        (cA, colA), (cB, colB) = cat_valor(vA), cat_valor(vB)
        # la mejor cuota, el precio justo y el valor ya salen en la tabla de mercados
        if mk.get("apertura"):
            def mov(o0, o1):
                d = (1 / o1 - 1 / o0) * 100
                fl = "▼" if d >= 1 else "▲" if d <= -1 else "="
                col = "var(--ok)" if d >= 1 else "var(--ko)" if d <= -1 else "var(--sub)"
                return f"{nf(o0)} → {nf(o1)} <b style='color:{col}'>{fl}</b>"
            ga, gb = mk["ganador"][0], mk["ganador"][1]
            ap = mk["apertura"]
            dA = (1 / ga - 1 / ap[0]) * 100
            quien = A if dA > 0 else B
            frase = ("sin cambios" if abs(dA) < 1 else f"el mercado se mueve hacia {e(quien)} ({abs(dA):.0f} pts)")
            hist = mk.get("hist") or []
            tl = ""
            if hist:
                pasos = [("apertura", ap[0], ap[1])] + [(h[0], h[1], h[2]) for h in hist] + [((mk.get("hora") or "")[-5:] or "ahora", ga, gb)]
                tl = ("<div class='tl'>" + "".join(f"<span><i>{e(t)}</i><b>{nf(a)}</b><b>{nf(b)}</b></span>" for t, a, b in pasos) + "</div>")
            mc = mk.get("mov_casas")
            casas_txt = ""
            if mc and mc[2] >= 3:
                if mc[0] >= max(3, 0.7 * mc[2]):
                    casas_txt = f"{mc[0]} de {mc[2]} casas han bajado la cuota de {e(A)} desde las {mc[3]}: movimiento general, suele ser información o dinero fuerte."
                elif mc[1] >= max(3, 0.7 * mc[2]):
                    casas_txt = f"{mc[1]} de {mc[2]} casas han bajado la cuota de {e(B)} desde las {mc[3]}: movimiento general, suele ser información o dinero fuerte."
                elif mc[0] + mc[1] <= 1:
                    casas_txt = f"Desde las {mc[3]} casi ninguna casa ha movido la cuota."
            cajas.append(f"<div class='bx mv'><h5>Movimiento de la cuota</h5><div class='r'><span>{e(A)}</span><span>{mov(ap[0], ga)}</span></div>"
                         f"<div class='r'><span>{e(B)}</span><span>{mov(ap[1], gb)}</span></div>{tl}<div style='font-size:12px;opacity:.85'>{frase}</div>"
                         + (f"<div style='font-size:12px;margin-top:3px'><b>{casas_txt}</b></div>" if casas_txt else "") + "</div><span class='op'>+</span>")
        mvA = (1 / mk["ganador"][0] - 1 / mk["apertura"][0]) * 100 if mk.get("apertura") else None
        pts = [dict(nombre=A, x=vA, y=fa, n=na, col=colA, cat=cA, casa=kA, cuota=oA, prob=pA, lado=0, mv=mvA),
               dict(nombre=B, x=vB, y=fb, n=nb, col=colB, cat=cB, casa=kB, cuota=oB, prob=pB, lado=1, mv=None if mvA is None else -mvA)]
    else:
        cajas.append(f"<div class='bx'><h5>Nuestras cuotas</h5><div class='r'><span>{e(A)}</span><b>{nf(1 / pA)}</b></div>"
                     f"<div class='r'><span>{e(B)}</span><b>{nf(1 / pB)}</b></div><div style='font-size:11px;opacity:.8'>sin cuotas del mercado aún</div></div>"
                     f"<span class='op'>+</span>")
    et = lambda sc, n: re.sub(r"^\W+", "", AN.etiqueta_forma(sc, n)).replace("en ", "", 1) + (f" ({n} part.)" if n else "")
    cajas.append(f"<div class='bx fo'><h5>Forma semana</h5><div class='r'><span>{e(A)}</span><span>{e(et(fa, na))}</span></div>"
                 f"<div class='r'><span>{e(B)}</span><span>{e(et(fb, nb))}</span></div></div><span class='op'>+</span>")
    cajas.append(f"<div class='bx h2'><h5>H2H</h5><b>{g1}-{g2}</b></div>")
    mv_ = [x for x in cajas if "bx mv" in x]
    return {"mov": "<div class='eq'>" + "".join(mv_) + "</div>" if mv_ else "", "forma": f"{e(A)}: {e(et(fa, na))}; {e(B)}: {e(et(fb, nb))}",
            "caja": "<div class='eq'>" + "".join(x for x in cajas if x not in mv_ and "bx h2" not in x) + "</div>"}, pts


def _sets(res):
    out = []
    for st in (res or "").split():
        m = re.match(r"(\d+)-(\d+)", st)
        if m:
            out.append(f"<span class='{'sw' if int(m.group(1)) > int(m.group(2)) else 'sl'}'>{html.escape(st)}</span>")
        else:
            out.append(html.escape(st))
    return " ".join(out)


def semana_html(A, rA, B, rB):
    """Rondas de esta semana de cada jugador, una línea por partido."""
    def col(nombre, r):
        lista = (r or {}).get("sem_det") or []
        if lista:
            filas = []
            for a in lista:
                rd = RONDA.get(a.get("ronda") or "", a.get("ronda") or "")
                ver = "Gana a" if a["gana"] else "Pierde con"
                ret = " (ret.)" if a.get("estado") not in ("completo", None) else ""
                cu = f" · a cuota {a['cuota']:.2f}".replace(".", ",") if a.get("cuota") else ""
                filas.append(f"{'[' + html.escape(rd) + '] ' if rd else ''}{ver} {html.escape(a['rival'] or '')} {_sets(a['res'])}{ret}{cu}")
            cuerpo = "<br>".join(filas)
        else:
            ant = (r or {}).get("ant")
            cuerpo = "<span class='nu'>Sin partidos esta semana" + (f" (último hace {ant['dias']} días)" if ant else "") + "</span>"
        return f"<div><h5>{html.escape(nombre)} · esta semana</h5>{cuerpo}</div>"
    return f"<div class='sm'>{col(A, rA)}{col(B, rB)}</div>"


def mapa_html(puntos):
    """Mapa del día: movimiento del mercado desde la apertura (horizontal) frente a forma de la semana (vertical)."""
    puntos = [dict(p, x=p["mv"]) for p in puntos if p.get("mv") is not None]
    if not puntos:
        return ""
    e = html.escape
    W, H, L, R, T, Bm = 1000, 560, 60, 20, 20, 50
    XM, YM = 10.0, 2.0
    sx = lambda v: L + (max(-XM, min(XM, v)) + XM) / (2 * XM) * (W - L - R)
    sy = lambda v: T + (YM - max(-YM, min(YM, v))) / (2 * YM) * (H - T - Bm)
    g = [f"<svg id='mapa' viewBox='0 0 {W} {H}' xmlns='http://www.w3.org/2000/svg' font-family='system-ui,sans-serif'>",
         "<defs><linearGradient id='fz' x1='0' y1='1' x2='1' y2='0'><stop offset='0' stop-color='#d9928a'/>"
         "<stop offset='0.42' stop-color='#f2e0a6'/><stop offset='0.55' stop-color='#eef0b8'/><stop offset='1' stop-color='#7fbf8e'/></linearGradient></defs>",
         f"<rect x='{L}' y='{T}' width='{W - L - R}' height='{H - T - Bm}' fill='url(#fz)' opacity='.75'/>",
         f"<line x1='{sx(0)}' y1='{T}' x2='{sx(0)}' y2='{H - Bm}' stroke='#555' stroke-width='1' stroke-dasharray='4 4'/>",
         f"<line x1='{L}' y1='{sy(0)}' x2='{W - R}' y2='{sy(0)}' stroke='#555' stroke-width='1' stroke-dasharray='4 4'/>",
         f"<text x='{W - R - 12}' y='{T + 34}' text-anchor='end' font-size='28' font-weight='800' fill='var(--ok)' opacity='.35'>LE APOYAN</text>",
         f"<text x='{L + 12}' y='{H - Bm - 14}' font-size='28' font-weight='800' fill='var(--ko)' opacity='.35'>LE ABANDONAN</text>"]
    for v in (-10, -5, 0, 5, 10):
        g.append(f"<text x='{sx(v)}' y='{H - Bm + 18}' text-anchor='middle' font-size='13' fill='#555'>{v:+d} pts</text>")
    for v, t in ((1.5, "mejor"), (0, "su nivel"), (-1.5, "peor")):
        g.append(f"<text x='{L - 6}' y='{sy(v) + 4}' text-anchor='end' font-size='12' fill='#555'>{t}</text>")
    g.append(f"<text x='{(L + W - R) / 2}' y='{H - 8}' text-anchor='middle' font-size='14' fill='var(--ink)' font-weight='600'>"
             f"← el mercado le abandona · movimiento desde la apertura · el mercado le apoya →</text>")
    g.append(f"<text transform='translate(14,{(T + H - Bm) / 2}) rotate(-90)' text-anchor='middle' font-size='14' fill='var(--ink)' font-weight='600'>"
             f"Forma esta semana</text>")
    puestas = []
    circulos = [(sx(p["x"]), sy(p["y"])) for p in puntos]
    for p in sorted(puntos, key=lambda p: -abs(p["x"])):
        x, y = sx(p["x"]), sy(p["y"])
        corto = p["nombre"].rsplit(" ", 1)[0] if " " in p["nombre"] else p["nombre"]
        borde = "var(--ok)" if p["x"] >= 2 else "var(--ko)" if p["x"] <= -2 else "var(--midt)"
        ancho = 9 * len(corto)
        pref = ["end", "start"] if x > W - 160 else ["start", "end"]
        cand = [(a, d) for d in (0, 18, -18, 34, -34, 50, -50) for a in pref]
        anc, ly = pref[0], y
        for a, d in cand:
            x0 = x + 16 - 0 if a == "start" else x - 16 - ancho
            if not any(abs(y + d - py) < 17 and x0 < px1 and x0 + ancho > px0 for px0, px1, py in puestas) \
                    and not any(abs(y + d - cy) < 12 and x0 < cx + 12 and x0 + ancho > cx - 12 for cx, cy in circulos):
                anc, ly = a, y + d
                break
        dx = 16 if anc == "start" else -16
        x0 = x + dx - (ancho if anc == "end" else 0)
        puestas.append((x0, x0 + ancho, ly))
        guia = (f"<line x1='{x:.1f}' y1='{y:.1f}' x2='{x + dx * 0.8:.1f}' y2='{ly:.1f}' stroke='#555' stroke-width='1'/>"
                if abs(ly - y) > 1 else "")
        tit = f"{p['nombre']}: el mercado se ha movido {p['x']:+.1f} pts · forma {p['y']:+.1f} · {p['n']} partidos esta semana"
        g.append(f"<g class='pt' data-circ='{e(p['circ'])}' data-dia='{e(p['dia'])}' data-t='{p['t']}' onclick=\"ir('{p['pid']}')\">"
                 f"<title>{e(tit)}</title>"
                 f"{guia}<circle cx='{x:.1f}' cy='{y:.1f}' r='12' fill='{col_muestra(p['n'])}' stroke='{borde}' stroke-width='2.5'/>"
                 f"<text x='{x + dx:.1f}' y='{ly + 5:.1f}' text-anchor='{anc}' font-size='16' font-weight='700' fill='var(--ink)' "
                 f"paint-order='stroke' stroke='#fff' stroke-width='3'>{e(corto)}</text></g>")
    g.append("</svg>")
    dias = sorted({p["dia"] for p in puntos}, key=lambda d: d[3:5] + d[:2])
    botones = ("<div class='md'>" + "".join(f"<button data-d='{d}'{' class=on' if d == 'Todos' else ''}>{'Todos los días' if d == 'Todos' else d}</button>"
                                           for d in ["Todos"] + dias) + "</div>") if len(dias) > 1 else ""
    ley = ("<div class='ley'><b>Relleno = partidos esta semana:</b> " + "".join(f"<span><i style='background:{c}'></i>{t}</span>" for _, c, t in MUESTRA) + "</div>")
    return (f"<details class='mapa' open><summary><span>🗺️ Mapa del día (<span id='mapaN'>{len(puntos)}</span> jugadores)</span></summary>{botones}"
            f"<p id='mapaVacio' class='vacio' hidden>No hay jugadores con cuotas de este circuito o de esta búsqueda para poner en el mapa.</p>"
            f"<div class='sc'>{''.join(g)}</div>{ley}<div class='nu'>Horizontal: cuántos puntos de probabilidad le ha dado (o quitado) el mercado desde la apertura. "
            f"Vertical: cómo está jugando esta semana frente a lo habitual en él. Arriba a la derecha: en forma y con el mercado a favor; abajo a la izquierda, lo contrario. "
            f"Toca un jugador para abrir su partido.</div></details>")


# ---------- Estrategias (ver el Cuaderno de estrategias) ----------
NOMBRE_ESTR = {"1": "Cuota descolgada", "2": "1er set del gran favorito", "2b": "Partido en 2 sets (gran favorito)"}
CORRECCION = {"2": 0.074, "2b": 0.066}  # lo que el backtest de 2026 dice que el mercado se queda corto con favoritos >= 90%


def _justa(casas, lado, otro):
    qs = [(1 / v[lado]) / (1 / v[lado] + 1 / v[otro]) for v in casas.values() if v[lado] and v[otro]]
    return sum(qs) / len(qs) if qs else None


def _mejor(casas, lado):
    c = [(v[lado], MIS_CASAS[k]) for k, v in casas.items() if k in MIS_CASAS and v[lado]]
    return max(c) if c else (None, None)


def estrategias_partido(f, mk, pts, id1, id2):
    """Apuestas del partido que cumplen alguna estrategia."""
    out = []
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    base = dict(partido=f"{A} vs {B}", torneo=f["torneo"], circ=f["circ"], hora=f["hora"], inicio=f["r"].get("startTime"),
                mid=f["r"].get("matchId"))
    for pt in pts:  # 1: cuota descolgada
        if pt.get("x", -1) >= 0.02 and pt.get("casa") not in (None, "media") and 1.5 <= (pt.get("cuota") or 0) <= 3.5:
            out.append(dict(base, e="1", jid=id1 if pt["lado"] == 0 else id2, jugador=pt["nombre"],
                            apuesta=f"Gana {pt['nombre']}", casa=pt["casa"], cuota=pt["cuota"], prob=pt["prob"], valor=pt["x"]))
    q = mk.get("justa")
    if q is None or not (q >= 0.90 or q <= 0.10):
        return out
    lado = 0 if q >= 0.90 else 1
    fav, jid = (A, id1) if lado == 0 else (B, id2)
    if mk.get("set1"):  # 2: primer set del gran favorito
        fair = _justa(mk["set1"], lado, 1 - lado)
        o, casa = _mejor(mk["set1"], lado)
        if fair and o:
            p = min(0.985, fair + CORRECCION["2"])
            if p * o - 1 >= 0.02:
                out.append(dict(base, e="2", jid=jid, jugador=fav, apuesta=f"{fav} gana el 1er set", casa=casa, cuota=o, prob=p, valor=p * o - 1))
    if mk.get("sets25"):  # 2b: el partido acaba en 2 sets (menos de 2,5 sets)
        fair = _justa(mk["sets25"], 1, 0)
        o, casa = _mejor(mk["sets25"], 1)
        if fair and o:
            p = min(0.98, fair + CORRECCION["2b"])
            if p * o - 1 >= 0.02:
                out.append(dict(base, e="2b", jid=jid, jugador=fav, apuesta=f"Menos de 2,5 sets ({fav} favorito)", casa=casa, cuota=o, prob=p, valor=p * o - 1))
    return out


DINERO = []  # movimientos fuertes del mercado (aviso en la app 1.8)
AVISOS = []  # avisos para jugadores seguidos (la app filtra por los ⭐ del usuario)


ANTICIPO = RAIZ / "datos" / "papel" / "anticipo.csv"
ANT_COLS = ["visto", "match_id", "inicio", "tipo", "jugador", "lado", "casa", "cuota", "justa_pin", "apertura", "pts"]


def _apunta_anticipo(fila):
    """Registro en papel de los avisos de anticipación (uno por partido, tipo y jugador), para comprobarlos en enero."""
    if os.environ.get("GITHUB_ACTIONS") != "true" and not os.environ.get("ANTICIPO_LOCAL"):
        return
    ANTICIPO.parent.mkdir(parents=True, exist_ok=True)
    previos = set()
    if ANTICIPO.exists():
        with open(ANTICIPO, newline="", encoding="utf-8") as fh:
            previos = {(r["match_id"], r["tipo"], r["lado"]) for r in csv.DictReader(fh)}
    if (fila["match_id"], fila["tipo"], str(fila["lado"])) in previos:
        return
    nuevo = not ANTICIPO.exists()
    with open(ANTICIPO, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=ANT_COLS)
        if nuevo:
            w.writeheader()
        w.writerow(fila)


PREVISION = {}


def _precio(casas, lado, p):
    """Mejor de tus casas para ese lado y si paga al menos lo que vale (p = probabilidad sin margen del mercado ahora)."""
    if not casas:
        return {"val": False}
    casa, c = max(casas.items(), key=lambda kv: kv[1][lado])
    return {"casa": casa, "cuota": c[lado], "min": max(1.01, -(-100 // p) / 100), "val": 1.3 <= c[lado] <= 4 and c[lado] * p >= 1}


def anticipo(f, mk, mid, ini, A, B, dia, hora):
    """Avisos para llegar ANTES que el mercado:
    ⏱️ el dinero empieza a entrar (2,5 pts o más desde la foto anterior, en la misma dirección que desde la apertura,
       y todavía menos de 7 pts en total);
    💡 una de tus casas paga al menos un 4% más que el precio justo de Pinnacle (las casas españolas suelen seguirle)."""
    if datetime.fromisoformat(ini.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
        return
    g = mk.get("ganador")
    if not g or not g[0] or not g[1]:
        return
    nom = (A, B)
    cj = lambda x: f"{x:.2f}".replace(".", ",")
    casas = {MIS_CASAS[k]: v for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]}
    ahora = datetime.now(MADRID).strftime("%Y-%m-%d %H:%M")
    ap = mk.get("apertura")
    h = mk.get("hist") or []
    if h and h[-1][1] and h[-1][2]:
        paso = (1 / g[0] - 1 / h[-1][1]) * 100
        total = (1 / g[0] - 1 / ap[0]) * 100 if ap and ap[0] else paso
        lado = 0 if paso > 0 else 1
        rks = (f["r"].get("player1Rank"), f["r"].get("player2Rank"))
        sup_ = f["r"].get("surface")
        if abs(paso) >= 2.5 and paso * total > 0 and abs(total) < 7 and 1.3 <= g[lado] <= 4 and vale(rks[lado], sup_):
            pin = mk.get("pinnacle")
            conf = ""
            if pin and pin[0] and pin[1]:
                ppin = (1 / pin[lado]) / (1 / pin[0] + 1 / pin[1])
                pes = (1 / g[lado]) / (1 / g[0] + 1 / g[1])
                if ppin > pes + 0.015:
                    conf = " · Pinnacle ya va por ahí"
            mejor = max(casas.items(), key=lambda kv: kv[1][lado]) if casas else None
            DINERO.append({"id": f"t-{mid}-{lado}", "inicio": ini, **_precio(casas, lado, (1 / g[lado]) / (1 / g[0] + 1 / g[1])), "mid": mid, "jug": nom[lado], "partido": f"{A} vs {B} · {dia} {hora:%H:%M}", "titulo": f"⏱️ Empieza a entrar dinero en {nom[lado]}",
                           "texto": f"{abs(paso):.1f}".replace(".", ",") + f" pts desde las {h[-1][0]} ({abs(total):.0f} desde la apertura){conf}"
                                    f"{f' · mejor cuota {cj(mejor[1][lado])} en {mejor[0]}' if mejor else ''} · {A} vs {B} · {dia} {hora:%H:%M}"})
            _apunta_anticipo({"visto": ahora, "match_id": mid, "inicio": ini, "tipo": "temprano", "jugador": nom[lado], "lado": lado,
                              "casa": mejor[0] if mejor else "", "cuota": mejor[1][lado] if mejor else g[lado], "justa_pin": "",
                              "apertura": ap[lado] if ap else "", "pts": round(paso, 1)})
    # 📉 la cuota va a bajar (scripts/prevision.py): previsto desde la apertura, aún falta por moverse y tu casa paga con valor
    op = PV.oportunidad(PREVISION.get(mid), (1 / g[0]) / (1 / g[0] + 1 / g[1]), casas)
    if op:
        lado, casa, o, minima, falta = op
        DINERO.append({"id": f"m-{mid}-{lado}", "inicio": ini, "min": minima, "mid": mid, "jug": nom[lado],
                       "partido": f"{A} vs {B} · {dia} {hora:%H:%M}", "casa": casa, "cuota": o, "val": True, "titulo": f"📉 {casa} paga {cj(o)} y debería bajar",
                       "texto": f"Faltan unos {falta:.0f} pts por moverse · {A} vs {B} · {dia} {hora:%H:%M}"})
        _apunta_anticipo({"visto": ahora, "match_id": mid, "inicio": ini, "tipo": "prevision", "jugador": nom[lado], "lado": lado,
                          "casa": casa, "cuota": o, "justa_pin": "", "apertura": ap[lado] if ap else "", "pts": round(falta, 1)})
    pin = mk.get("pinnacle")
    if pin and pin[0] and pin[1] and casas:
        for lado in (0, 1):
            ppin = (1 / pin[lado]) / (1 / pin[0] + 1 / pin[1])
            casa, cs = max(casas.items(), key=lambda kv: kv[1][lado])
            o = cs[lado]
            if 1.3 <= o <= 4 and o * ppin >= 1.04:
                DINERO.append({"id": f"p-{mid}-{lado}", "inicio": ini, "min": round(1 / ppin, 2), "mid": mid, "jug": nom[lado], "partido": f"{A} vs {B} · {dia} {hora:%H:%M}", "casa": casa, "cuota": o, "val": True, "por": "paga más que Pinnacle", "titulo": f"🏷️ {casa} paga más que Pinnacle: {nom[lado]}",
                               "texto": f"{cj(o)} en {casa}; precio justo de Pinnacle {cj(1 / ppin)} (+{(o * ppin - 1) * 100:.0f}%)"
                                        f" · {A} vs {B} · {dia} {hora:%H:%M} · {f['torneo']}"})
                _apunta_anticipo({"visto": ahora, "match_id": mid, "inicio": ini, "tipo": "pinnacle", "jugador": nom[lado], "lado": lado,
                                  "casa": casa, "cuota": o, "justa_pin": round(1 / ppin, 3), "apertura": ap[lado] if ap else "",
                                  "pts": round((o * ppin - 1) * 100, 1)})
    for a in DINERO:
        if a.get("mid") == mid and COMB.torneo(f["r"]):
            a["tor"], a["i"] = COMB.torneo(f["r"]), COMB.info(f["r"])
    for a in DINERO:   # lo que paga Winamax a ese jugador
        if a.get("mid") == mid and a.get("jug") in nom and casas.get("Winamax"):
            a["wmx"] = casas["Winamax"][nom.index(a["jug"])]
            if a.get("min") and a["wmx"] >= a["min"]:
                a["wv"] = 1


def aviso_seguidos(f, mk, id1, id2, fase):
    ini = f["r"].get("startTime")
    if not ini:
        return
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    mid = f["r"].get("matchId") or f"{id1}-{id2}"
    q = mk.get("justa")
    cj = (lambda p: f"{1 / p:.2f}".replace(".", ","))
    hora = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID)
    dia = "hoy" if hora.date() == datetime.now(MADRID).date() else "mañana" if hora.date() == datetime.now(MADRID).date() + timedelta(days=1) else hora.strftime("%d/%m")
    txt = f"{A} vs {B} · {f['circ']} {f['torneo']}{' (previa)' if fase == 'previa' else ''}"
    if q is not None:
        txt += f" · cuotas justas {cj(q)} / {cj(1 - q)}"
    if mk.get("apertura") and mk.get("ganador"):
        d0 = (1 / mk["ganador"][0] - 1 / mk["apertura"][0]) * 100
        l0 = 0 if d0 > 0 else 1
        if abs(d0) >= 5 and vale((f["r"].get("player1Rank"), f["r"].get("player2Rank"))[l0], f["r"].get("surface")):
            haci = A if d0 > 0 else B
            DINERO.append({"id": f"d-{mid}-{int(abs(d0) // 4)}", "inicio": ini, "mid": mid, "jug": haci, "partido": f"{A} vs {B} · {dia} {hora:%H:%M}", "titulo": f"💸 Entra dinero fuerte en {haci}",
                           **_precio({MIS_CASAS[k]: v for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]}, l0,
                                     (1 / mk["ganador"][l0]) / (1 / mk["ganador"][0] + 1 / mk["ganador"][1])),
                           "texto": f"{abs(d0):.0f} pts desde la apertura · {A} vs {B} · {dia} {hora:%H:%M} · {f['torneo']}"})
    try:
        anticipo(f, mk, mid, ini, A, B, dia, hora)
    except Exception as ex:
        print("Aviso anticipo:", ex)
    AVISOS.append({"id": f"j-{mid}", "ids": [id1, id2], "inicio": ini,
                   "titulo": f"⭐ Juega {dia} a las {hora:%H:%M}: {A} vs {B}", "texto": txt})
    if mk.get("apertura") and mk.get("ganador"):
        d = (1 / mk["ganador"][0] - 1 / mk["apertura"][0]) * 100
        if abs(d) >= 5:
            haci = A if d > 0 else B
            AVISOS.append({"id": f"m-{mid}-{int(abs(d) // 5)}", "ids": [id1, id2], "inicio": ini,
                           "titulo": f"💸 El mercado se mueve hacia {haci}",
                           "texto": f"{abs(d):.0f} pts desde la apertura · {A} vs {B} · {dia} {hora:%H:%M} · {f['torneo']}"})


def vigila_vigia(ahora):
    """⚠️ si hay partidos en las próximas 6 h y el vigía lleva más de 3 h sin mirar (GitHub parado, Apify caído o sin crédito)."""
    cerca = [a for a in AVISOS if ahora < datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")) <= ahora + timedelta(hours=6)]
    try:
        ult = datetime.fromisoformat(json.loads((RAIZ / "docs" / "datos" / "vigia_ult.json").read_text(encoding="utf-8"))["t"])
    except Exception:
        ult = None
    if len(cerca) >= 5 and (ult is None or ahora - ult > timedelta(hours=3)):
        DINERO.append({"id": f"vigia-{ahora:%Y%m%d}", "inicio": (ahora + timedelta(hours=6)).isoformat().replace("+00:00", "Z"),
                       "titulo": "⚠️ El vigía de cuotas está parado",
                       "texto": "Lleva más de 3 horas sin mirar y hay partidos cerca. No te fíes de que no lleguen avisos: díselo a Claude."})


def escribir_alertas(alertas):
    """docs/alertas.json: lo que lee la app para avisar. Solo partidos que aún no han empezado."""
    ahora = datetime.now(timezone.utc)
    lista = []
    for a in alertas:
        if not a.get("inicio") or datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")) <= ahora:
            continue
        cu = f"{a['cuota']:.2f}".replace(".", ",")
        lista.append({"id": f"{a['mid']}-{a['e']}-{a['jid']}", "titulo": f"🎾 {a['apuesta']} @ {cu} ({a['casa']})",
                      "texto": f"{a['partido']} · {a['hora']} · {a['circ']} {a['torneo']} · Estrategia: {NOMBRE_ESTR[a['e']]} · valor {a['valor']:+.0%}",
                      "inicio": a["inicio"]})
    futuro = lambda x: datetime.fromisoformat(x["inicio"].replace("Z", "+00:00")) > ahora
    seg = [a for a in AVISOS if futuro(a)]
    cu = lambda x: f"{x:.2f}".replace(".", ",")
    sen = []
    for a in SENALES:
        if not futuro(a):
            continue
        h = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")).astimezone(MADRID)
        sen.append({"id": f"s-{a['mid']}-{a['jid']}", "inicio": a["inicio"],
                    "titulo": f"🎯 Señal: {a['jugador']} a ganar · {cu(a['cuota'])} en {a['casa']}",
                    "texto": f"vs {a['rival']} · {h:%d/%m %H:%M} · {a['circ']} {a['torneo']} · modelo {a['pmod']:.0%} (mercado {a['p']:.0%}) · {a['motivos']}"})
    vigila_vigia(ahora)
    din = [a for a in DINERO if futuro(a)]
    # "alertas" (versiones viejas) va vacío; la 1.7 lee "seguidos"; la 1.8 además "senales" y "dinero"
    (RAIZ / "docs" / "alertas.json").write_text(json.dumps({"generado": ahora.isoformat(), "alertas": lista, "seguidos": seg,
                                                            "senales": [], "dinero": combinar(din), "dinero_crudo": din},
                                                           ensure_ascii=False), encoding="utf-8")
    try:
        import historial
        historial.registrar(combinar(din))
    except Exception as ex:
        print("Aviso historial:", ex)
    print(f"Alertas para la app: {len(lista)}")


def alertas_html(lista):
    if not lista:
        return ""
    cu = lambda x: f"{x:.2f}".replace(".", ",")
    filas = "".join(f"<div>🔔 <b>{html.escape(a['apuesta'])}</b> a <b>{cu(a['cuota'])}</b> en <b>{html.escape(a['casa'])}</b> "
                    f"<small>({html.escape(NOMBRE_ESTR[a['e']])}, valor {'estimado ' if a['e'] != '1' else ''}{a['valor']:+.0%})</small></div>" for a in lista)
    nota = ("<div class='nu' style='margin-top:4px'>En 1er set y sets, el valor estimado incluye lo que el mercado se quedó corto con los grandes favoritos en 2026; "
            "por eso puede salir positivo aunque la tabla de abajo marque negativo.</div>") if any(a["e"] != "1" for a in lista) else ""
    return f"<div class='alr'>{filas}{nota}</div>"


# ---------- Registro en papel: lo que habría jugado cada estrategia ----------
PAPEL = RAIZ / "datos" / "papel" / "apuestas.csv"
CAMPOS_PAPEL = ["registrado", "estrategia", "partido", "match_id", "jugador_id", "jugador", "rival", "apuesta", "circuito", "torneo",
                "casa", "cuota", "prob_justa", "valor"]


def registrar_papel(alertas):
    """Guarda (o actualiza el mismo día) cada apuesta que cumple una estrategia. Solo en las pasadas de la noche (LINEAS=1)."""
    if os.environ.get("LINEAS") != "1":
        return
    ahora = datetime.now(MADRID)
    filas = {}
    if PAPEL.exists():
        for r in csv.DictReader(open(PAPEL, encoding="utf-8")):
            r["estrategia"] = r.get("estrategia") or "1"
            r["apuesta"] = r.get("apuesta") or f"Gana {r['jugador']}"
            filas[(r["match_id"], r["estrategia"], r["jugador_id"])] = r
    n = 0
    for a in alertas:
        if not a.get("mid") or not a.get("inicio"):
            continue
        ini = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
        if ini <= ahora:
            continue
        clave = (a["mid"], a["e"], a["jid"])
        if clave in filas and filas[clave]["registrado"][:10] != ahora.strftime("%Y-%m-%d"):
            continue  # ya registrada otro día: se queda la primera
        rival = a["partido"].replace(a["jugador"], "").replace(" vs ", "").strip()
        filas[clave] = {"registrado": ahora.strftime("%Y-%m-%d %H:%M"), "estrategia": a["e"],
                        "partido": ini.astimezone(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": a["mid"], "jugador_id": a["jid"],
                        "jugador": a["jugador"], "rival": rival, "apuesta": a["apuesta"], "circuito": a["circ"], "torneo": a["torneo"],
                        "casa": a["casa"], "cuota": f"{a['cuota']:.2f}", "prob_justa": f"{a['prob']:.4f}", "valor": f"{a['valor']:.4f}"}
        n += 1
    PAPEL.parent.mkdir(parents=True, exist_ok=True)
    with open(PAPEL, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS_PAPEL)
        w.writeheader()
        w.writerows(sorted(filas.values(), key=lambda r: (r["partido"], r["jugador"])))
    print(f"Registro en papel: {n} apuestas guardadas o actualizadas.")


VIVO = []  # partidos para la calculadora en directo (docs/datos/directo.json)


def escribir_vivo():
    (RAIZ / "docs" / "datos").mkdir(parents=True, exist_ok=True)
    (RAIZ / "docs" / "datos" / "directo.json").write_text(json.dumps({"generado": datetime.now(MADRID).strftime("%d/%m %H:%M"),
                                                                      "partidos": sorted(VIVO, key=lambda x: x["ini"])},
                                                                     ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


SENALES = []  # señales del día (se registran en datos/papel/senales.csv)
RUTA_SENALES = RAIZ / "datos" / "papel" / "senales.csv"
CAMPOS_SENALES = ["registrado", "foto_cuotas", "partido", "match_id", "jugador_id", "jugador", "rival", "circuito", "torneo",
                  "casa", "cuota", "prob_mercado", "prob_modelo", "beneficio_esperado", "motivos", "cuota_ultima", "hora_ultima"]


def registrar_senales():
    """Cada señal se guarda la primera vez que aparece (con la cuota de ese momento); en pasadas siguientes solo se actualiza la última cuota."""
    ahora = datetime.now(MADRID)
    filas = {}
    if RUTA_SENALES.exists():
        for r in csv.DictReader(open(RUTA_SENALES, encoding="utf-8")):
            filas[(r["match_id"], r["jugador_id"])] = r
    n = 0
    for a in SENALES:
        ini = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
        if ini <= ahora:
            continue
        k = (a["mid"], a["jid"])
        if k in filas:
            filas[k]["cuota_ultima"] = f"{a['cuota']:.2f}"; filas[k]["hora_ultima"] = a["foto"]
            continue
        filas[k] = {"registrado": ahora.strftime("%Y-%m-%d %H:%M"), "foto_cuotas": a["foto"],
                    "partido": ini.astimezone(MADRID).strftime("%Y-%m-%d %H:%M"), "match_id": a["mid"], "jugador_id": a["jid"],
                    "jugador": a["jugador"], "rival": a["rival"], "circuito": a["circ"], "torneo": a["torneo"], "casa": a["casa"],
                    "cuota": f"{a['cuota']:.2f}", "prob_mercado": f"{a['p']:.4f}", "prob_modelo": f"{a['pmod']:.4f}",
                    "beneficio_esperado": f"{a['ev']:.4f}", "motivos": a["motivos"], "cuota_ultima": f"{a['cuota']:.2f}", "hora_ultima": a["foto"]}
        n += 1
    RUTA_SENALES.parent.mkdir(parents=True, exist_ok=True)
    with open(RUTA_SENALES, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS_SENALES)
        w.writeheader()
        w.writerows(sorted(filas.values(), key=lambda r: r["partido"]))
    print(f"Señales: {n} nuevas registradas ({len(filas)} en total).")


def escribir_sistema():
    """docs/datos/sistema.json: cada señal registrada con su resultado, el precio de cierre y el CLV."""
    if not RUTA_SENALES.exists():
        return
    res = {}
    for fn in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
        for x in csv.DictReader(open(fn, encoding="utf-8")):
            res[x["match_id"]] = x
    out = []
    for r in csv.DictReader(open(RUTA_SENALES, encoding="utf-8")):
        if r["registrado"] < "2026-12-22":  # antes de esa fecha eran de la regla antigua, ya retirada
            continue
        x = res.get(r["match_id"])
        fila = dict(r)
        if x:
            gana = x["ganador_id"] == r["jugador_id"]
            fila["estado"] = x["estado"]
            fila["resultado"] = x["resultado"] if gana else " ".join(re.sub(r"^(\d+)-(\d+)", r"\2-\1", t) for t in x["resultado"].split())
            c_yo = x["cuota_cierre_ganador" if gana else "cuota_cierre_perdedor"]
            c_el = x["cuota_cierre_perdedor" if gana else "cuota_cierre_ganador"]
            if x["estado"] != "walkover":
                fila["gana"] = 1 if gana else 0
            if c_yo and c_el:
                qc = (1 / float(c_yo)) / (1 / float(c_yo) + 1 / float(c_el))
                fila["prob_cierre"] = round(qc, 4)
                fila["clv"] = round(float(r["cuota"]) * qc - 1, 4)
        out.append(fila)
    (RAIZ / "docs" / "datos").mkdir(parents=True, exist_ok=True)
    (RAIZ / "docs" / "datos" / "sistema.json").write_text(json.dumps({"generado": datetime.now(MADRID).strftime("%d/%m %H:%M"),
                                                                       "senales": out}, ensure_ascii=False), encoding="utf-8")


def _resultado(r, x):
    """1 ganada, 0 perdida, None si no se puede saber."""
    gana_partido = x["ganador_id"] == r["jugador_id"]
    e = r.get("estrategia") or "1"
    if e == "1":
        return int(gana_partido)
    sets = [s for s in (x.get("resultado") or "").split() if re.match(r"\d+-\d+", s)]
    if not sets:
        return None
    if e == "2":
        a, b = re.match(r"(\d+)-(\d+)", sets[0]).groups()
        ganador_set1 = int(a) > int(b)  # desde el ganador del partido
        return int(ganador_set1 == gana_partido)
    if e == "2b":
        return int(len(sets) == 2)
    return None


def resumen_papel():
    """Cruza el registro con los resultados y las cuotas de cierre. Devuelve el bloque HTML."""
    if not PAPEL.exists():
        return ""
    res = {}
    for fn in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        if fn.stem < "2026-12":
            continue
        for r in csv.DictReader(open(fn, encoding="utf-8")):
            res[r["match_id"]] = r
    filas = list(csv.DictReader(open(PAPEL, encoding="utf-8")))
    if not filas:
        return ""
    tot = {}
    tabla = []
    for r in sorted(filas, key=lambda r: r["partido"], reverse=True):
        e = r.get("estrategia") or "1"
        t = tot.setdefault(e, {"n": 0, "g": 0, "ben": 0.0, "clv": 0.0, "nclv": 0, "reg": 0})
        t["reg"] += 1
        o = float(r["cuota"])
        x = res.get(r["match_id"])
        est, cl_txt = "pendiente", "–"
        if x and x.get("estado") == "walkover":
            est = "anulada (no jugó)"
        elif x:
            g = _resultado(r, x)
            if g is not None:
                t["n"] += 1; t["g"] += g; t["ben"] += (o - 1) if g else -1
                est = "✅ ganada" if g else "❌ perdida"
                if e == "1":
                    try:
                        cg, cp = float(x["cuota_cierre_ganador"]), float(x["cuota_cierre_perdedor"])
                        qg = (1 / cg) / (1 / cg + 1 / cp)
                        v = o * (qg if x["ganador_id"] == r["jugador_id"] else 1 - qg) - 1
                        t["clv"] += v; t["nclv"] += 1
                        cl_txt = f"{v:+.1%}".replace(".", ",")
                    except (TypeError, ValueError, KeyError):
                        pass
        if len(tabla) < 30:
            tabla.append(f"<tr><td>{html.escape(r['partido'][8:10] + '/' + r['partido'][5:7])}</td><td>{html.escape(e)}</td>"
                         f"<td><b>{html.escape(r.get('apuesta') or r['jugador'])}</b> <small>vs {html.escape(r['rival'])}</small></td>"
                         f"<td>{html.escape(r['casa'])}</td><td>{r['cuota'].replace('.', ',')}</td><td>{float(r['valor']):+.0%}</td>"
                         f"<td>{est}</td><td>{cl_txt}</td></tr>")
    lineas = []
    for e in sorted(tot):
        t = tot[e]
        if t["n"]:
            txt = (f"<b>{e}. {NOMBRE_ESTR.get(e, e)}:</b> {t['n']} resueltas · {t['g']} acertadas · "
                   f"<b class='{'pos' if t['ben'] >= 0 else 'neg'}'>{t['ben']:+.2f} u</b> · yield {t['ben'] / t['n']:+.1%}"
                   + (f" · CLV {t['clv'] / t['nclv']:+.1%}" if t["nclv"] else ""))
        else:
            txt = f"<b>{e}. {NOMBRE_ESTR.get(e, e)}:</b> {t['reg']} registradas, aún sin resultados"
        lineas.append(txt.replace(".", ",").replace(f"<b>{e},", f"<b>{e}."))
    return (f"<details class='papel'><summary>📒 Registro en papel (sin dinero) · {sum(t['reg'] for t in tot.values())} apuestas</summary>"
            f"<div style='line-height:1.7;margin:6px 0'>{'<br>'.join(lineas)}</div>"
            f"<div class='nu'>Cada noche (21:07 y 21:37) se apunta, a 1 unidad, cada apuesta que cumple una estrategia, con la cuota de ese momento. "
            f"1 = cuota descolgada (tus casas pagan 2% o más sobre el precio justo, cuota 1,50-3,50; CLV = cuánto mejor que el cierre). "
            f"2 = el favorito de 90% o más gana el 1er set. 2b = ese partido acaba en 2 sets (menos de 2,5 sets). Detalle en el Cuaderno de estrategias.</div>"
            f"<div class='tw'><table><tr><th>Día</th><th>Estr.</th><th>Apuesta</th><th>Casa</th><th>Cuota</th><th>Valor</th><th>Resultado</th><th>CLV</th></tr>"
            f"{''.join(tabla)}</table></div></details>")


def tabla_mercados(A, B, mk):
    """Todos los mercados del partido: precio justo (media sin margen de las casas), mejor cuota de tus casas, cuota mínima y valor."""
    e = html.escape
    nf = lambda x: "–" if not x else f"{x:.2f}".replace(".", ",")
    fx = lambda v: f"{v:+g}".replace(".", ",")
    filas = []

    pin = lambda x: (1 / x[0]) / (1 / x[0] + 1 / x[1]) if x and x[0] and x[1] else None

    def par(nombre, casas, etq, ref=None):
        if not casas:
            return
        v = [x for x in casas.values() if x[0] and x[1]]
        if not v:
            return
        q0 = pin(ref) or sum((1 / a) / (1 / a + 1 / b) for a, b in v) / len(v)
        if pin(ref):
            nombre = nombre + " 📌"
        for lado, (t, q) in enumerate(((etq[0], q0), (etq[1], 1 - q0))):
            c = [(x[lado], MIS_CASAS[k]) for k, x in casas.items() if k in MIS_CASAS and x[lado]]
            o, casa = max(c) if c else (None, None)
            val = q * o - 1 if o else None
            todas = sorted((x[lado] for x in casas.values() if x[lado]), reverse=True)
            sola = o and len(todas) >= 3 and o >= todas[1] * 1.04  # tu casa paga un 4% más que la segunda mejor
            if sola:
                casa = (casa or "") + " · sola"
            cls = "" if val is None else "vb" if val >= 0.02 else "vm" if val >= -0.03 else "vr"
            filas.append(f"<tr class='{cls}'><td><small>{e(nombre)}</small><br><b>{e(t)}</b></td><td>{nf(1 / q)}<br><small>mín. <b>{nf(1.02 / q)}</b></small></td>"
                         f"<td><b>{nf(o)}</b><br><small>{e(casa or '–')}</small></td><td><b>{'–' if val is None else ('0%' if abs(val) < 0.005 else f'{val:+.0%}')}</b></td></tr>")
    par("Ganador", mk.get("casas"), (A, B), mk.get("pinnacle"))
    par("1er set", mk.get("set1"), (A, B), mk.get("pin_s1"))
    if mk.get("sets25"):
        par("Sets", {k: [v[1], v[0]] for k, v in mk["sets25"].items()}, ("Menos de 2,5 (2-0)", "Más de 2,5 (3 sets)"))
    if mk.get("hcp_c"):
        L = mk["hcp"][0]
        par("Hándicap juegos", mk["hcp_c"], (f"{A} {fx(L)}", f"{B} {fx(-L)}"), mk.get("pin_hcp"))
    if mk.get("total_c"):
        lt = f"{mk['total'][0]:g}".replace(".", ",")
        par("Total juegos", mk["total_c"], (f"Más de {lt}", f"Menos de {lt}"), mk.get("pin_tot"))
    if not filas:
        return ""
    return ("<div class='tm'><h4>Mercados: precio justo y tus casas</h4><div class='tw'><table><tr><th>Apuesta</th><th>Justo · mínima</th><th>Tus casas</th><th>Valor</th></tr>" + "".join(filas) + "</table></div>"
            "<div class='nu'>Precio justo = el de <b>Pinnacle</b> sin margen (marcado 📌) cuando lo tenemos; si no, la media de todas las casas españolas sin su margen. Cuota mínima = la que da un 2% sobre el precio justo: "
            "por debajo, la apuesta nace perdiendo. Verde: alguna de tus casas la supera. «sola»: esa casa paga un 4% más que todas las demás (descuadre o retraso: puede corregirse pronto). bet365 y Betfair entran con la foto de la noche (21:37); Solcasino: compárala tú con la cuota mínima.</div></div>")


import vista as VI
import saber as SB


def contexto_html(f, id1, id2):
    """Lugar, tiempo, viaje y perfil de sets del partido."""
    import contexto as CX
    e = html.escape
    r = f["r"]
    ini = r.get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    g = CX.geo(f["torneo"], r.get("tournamentCountry"))
    lineas, notas = [], []
    if g:
        lugar = f"📍 {e(g['ciudad'] or '')}" + (f" · {round(g['alt'])} m de altura" if g.get("alt") is not None else "")
        if g.get("alt") and g["alt"] >= 800:
            notas.append("⛰️ altura: la bola vuela más, más saques directos y menos juegos al resto")
        if r.get("indoor"):
            lugar += " · pista cubierta"
        else:
            t = CX.tiempo(g, ini)
            if t:
                f["_tiempo"] = f"{t['temp']:.0f} °C, viento {t['viento']:.0f} km/h"
                lugar += (f" · 🌡️ {t['temp']:.0f} °C · 💨 {t['viento']:.0f} km/h (rachas {t['rachas']:.0f}) · 💧 {t['hum']:.0f}%"
                          f" · 🌧️ {t['lluvia']:.0f}%")
                if t["rachas"] >= 40 or t["viento"] >= 25:
                    notas.append("💨 viento fuerte: más roturas y más errores, peor para los sacadores y para los partidos rápidos")
                if t["temp"] >= 30:
                    notas.append("🔥 calor: bola más viva y más desgaste físico (ojo con quien viene cargado)")
                elif t["temp"] <= 12:
                    notas.append("🥶 frío: bola más lenta y pesada, favorece a quien defiende")
                if t["lluvia"] >= 50:
                    notas.append("🌧️ posible lluvia: interrupciones y cambios de ritmo")
        f["_ciudad"] = e(g["ciudad"] or "")
        lineas.append(lugar)
    for nombre, jid in ((f["A"]["nombre"], id1), (f["B"]["nombre"], id2)):
        v = CX.viaje(AN.ficha(jid), f["torneo"], g, hoy)
        if not v:
            continue
        if v["mismo"]:
            lineas.append(f"🏠 {e(nombre)}: ya juega en este torneo ({v['partidos']} partido{'s' if v['partidos'] > 1 else ''})")
        else:
            txt = f"✈️ {e(nombre)}: viene de {e(v['torneo'])}"
            if v.get("km") is not None:
                txt += f" ({v['km']:,} km".replace(",", ".")
                if v.get("husos"):
                    txt += f", {v['husos']:+.0f} h de diferencia horaria"
                txt += ")"
            txt += f", último partido hace {v['dias']} días"
            if v.get("km", 0) >= 5000 and v["dias"] <= 4:
                txt += " ⚠️ viaje largo y poco margen"
            lineas.append(txt)
    for nombre, jid in ((f["A"]["nombre"], id1), (f["B"]["nombre"], id2)):
        for fe_, tor, tour, rd in CX.proximos_de(PROXIMOS, jid, f["torneo"])[:1]:
            nivel = {"atp": "ATP", "wta": "WTA", "challenger-men": "Challenger", "challenger-women": "WTA 125"}.get(tour, tour)
            previa = " (previa)" if rd in ("Q1", "Q2", "Q3") or "qualif" in (rd or "").lower() else ""
            sube = tour in ("atp", "wta") and f["r"].get("tour") in ("challenger-men", "challenger-women")
            notas.append(f"📅 {e(nombre)} ya está en el cuadro de {e(tor)} ({nivel}{previa}) el {fe_[8:10]}/{fe_[5:7]}"
                         + (": salta a un torneo de más nivel, puede tener la cabeza allí" if sube else ": ojo a su implicación aquí"))
    pa, pb = CX.perfil_sets(AN.ficha(id1), hoy), CX.perfil_sets(AN.ficha(id2), hoy)
    tabla = ""
    if pa and pb:
        def c(x):
            a, b = x
            return f"<b>{a / b:.0%}</b> <small>{a}/{b}</small>" if b else "–"
        filas = [("Tie-breaks ganados", "tb"), ("Sets decisivos ganados", "dec"), ("Gana tras ganar el 1er set", "s1g"),
                 ("Remonta tras perder el 1er set", "s1p"), ("Partidos que llegan al set decisivo", "tres")]
        tabla = ("<table><tr><th>Últimos 12 meses</th><th>" + e(f["A"]["nombre"]) + "</th><th>" + e(f["B"]["nombre"]) + "</th></tr>"
                 + "".join(f"<tr><td>{t}</td><td>{c(pa[k])}</td><td>{c(pb[k])}</td></tr>" for t, k in filas) + "</table>"
                 + "<div class='nu'>Ojo: comprobado con 2025-26, estos porcentajes de cada jugador <b>no se repiten</b> de una temporada a otra "
                 "(remontar, cerrar partidos o ganar sets decisivos es casi todo azar). Los tie-breaks algo sí. Míralos como curiosidad, no como señal. "
                 "Para el directo, usa la tabla «En directo» de la pestaña Cuotas.</div>")
    sitio = "<div class='ctx'>" + "".join(f"<div class='ln'>{x}</div>" for x in lineas) + "".join(f"<div class='ctn'>{x}</div>" for x in notas) + "</div>" if lineas or notas else ""
    pc = lambda x: f"{x[0] / x[1]:.0%}" if x[1] else "–"
    return {"sitio": sitio, "sets": f"<div class='ctx'><div class='tw'>{tabla}</div></div>" if tabla else "",
            "sets_r": f"Tie-breaks ganados: {pc(pa['tb'])} y {pc(pb['tb'])}" if tabla else ""}


def pinnacle_html(f, mk):
    """Pinnacle es la casa de referencia del mercado (márgenes bajos, acepta a ganadores): su precio sin margen."""
    p = mk.get("pinnacle")
    if not p or not p[0] or not p[1]:
        return ""
    qa = (1 / p[0]) / (1 / p[0] + 1 / p[1])
    q = mk.get("justa")
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    q = mk.get("justa_es", q)
    dif = "" if q is None else (f" Las casas españolas le dan un {q:.0%} a {html.escape(f['A']['nombre'].rstrip('.'))}"
                                + (": coinciden." if abs(qa - q) < 0.02 else f"; Pinnacle {'más' if qa > q else 'menos'} ({(qa - q) * 100:+.0f} pts). Cuando discrepan, suele acertar más Pinnacle."))
    return (f"<div class='pin'>📌 <b>Pinnacle</b> (la casa de referencia del mercado, la que usamos como precio justo): {html.escape(f['A']['nombre'])} <b>{nf(p[0])}</b> · "
            f"{html.escape(f['B']['nombre'])} <b>{nf(p[1])}</b> → sin margen, <b>{qa:.0%}</b> para {html.escape(f['A']['nombre'].rstrip('.'))}.{dif}</div>")


def directo_html(f, mk, pA):
    """Probabilidad y cuota justa de cada jugador según cómo vaya el partido (casi 20.000 partidos reales)."""
    import directo as DI
    e = html.escape
    q = mk.get("justa") if mk.get("justa") is not None else pA
    if q is None:
        return ""
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    def celda(p):
        return f"<b>{p:.0%}</b><small>cuota {nf(1 / p)}</small>" if p and p > 0.005 else "–"
    filas = []
    for nombre, p in ((f["A"]["nombre"], q), (f["B"]["nombre"], 1 - q)):
        filas.append(f"<tr><td>{e(nombre)}</td><td>{celda(p)}</td><td>{celda(DI.prob('gana_s1', p))}</td>"
                     f"<td>{celda(DI.prob('pierde_s1', p))}</td><td>{celda(DI.prob('decisivo', p))}</td></tr>")
    return ("<div class='dir'><h4>📺 En directo: cuota justa según cómo vaya</h4><div class='tw'><table>"
            "<tr><th></th><th>Antes de empezar</th><th>Si gana el 1.er set</th><th>Si pierde el 1.er set</th><th>Si llegan al set decisivo</th></tr>"
            + "".join(filas) + "</table></div><div class='nu'>Calculado con casi 20.000 partidos reales de 2025-26: lo que acabó pasando cuando un jugador "
            "con esa probabilidad previa ganaba o perdía el primer set. Si en directo te pagan <b>bastante más</b> que esta cuota, el mercado está exagerando "
            "la reacción. Es una referencia media: lesiones, físico o un cambio claro de juego en pista pesan más.</div>"
            f"<a class='bt sec' style='margin-top:8px;display:inline-block' href='directo.html#{html.escape(f['r'].get('matchId') or '')}'>📺 Calculadora con el marcador exacto</a></div>")


def veredicto(f, mk, pts, rA, rB, id1, id2):
    """Lo esencial del partido en 3-5 frases cortas."""
    import contexto as CX
    e = html.escape
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    out = []
    q = mk.get("justa")
    if q is not None:
        fav, pf = (A, q) if q >= 0.5 else (B, 1 - q)
        txt = f"Las casas ven favorito a <b>{e(fav)}</b> ({pf:.0%})."
        if mk.get("apertura") and mk.get("ganador"):
            d = (1 / mk["ganador"][0] - 1 / mk["apertura"][0]) * 100
            if abs(d) >= 3:
                txt += f" El dinero entra a <b>{e(A if d > 0 else B)}</b>: {abs(d):.0f} puntos desde la apertura."
        out.append(txt)
    etq = lambda r_: AN.etiqueta_forma(*AN.forma_num(r_)) if AN.forma_num(r_)[1] else None
    fa, fb = etq(rA), etq(rB)
    if fa and fb and fa != fb:
        out.append(f"Forma esta semana: {e(A)} {e(fa)}; {e(B)} {e(fb)}.")
    ini = f["r"].get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    import perfil as PF
    zz = [n for n, j in ((A, id1), (B, id2)) if PF.manos().get(j) == "L"]
    if zz:
        out.append("🫲 " + " y ".join(e(z) for z in zz) + (" son zurdos." if len(zz) > 1 else " es zurdo: mira en Jugadores cómo le va al rival contra zurdos."))
    for nombre, jid, r_ in ((A, id1, rA), (B, id2, rB)):
        p = CX.proximos_de(PROXIMOS, jid, f["torneo"])
        if p:
            out.append(f"📅 {e(nombre)} ya tiene partido la semana que viene en {e(p[0][1])}: ojo a su implicación.")
        if (r_ or {}).get("mto"):
            out.append(f"🚩 {e(nombre)} {mto_txt(jid, r_['mto'])}.")
    for nombre, jid in ((A, id1), (B, id2)):
        dfs = CX.defensa(AN.ficha(jid), hoy, 3)
        if not dfs:
            continue
        ahora = dfs[0]["pts"]
        fut = max(dfs[1:], key=lambda d: d["pts"])
        if fut["pts"] >= 50 and fut["pts"] >= 3 * max(ahora, 1):
            cuando = "la semana que viene" if fut["k"] == 1 else f"dentro de {fut['k']} semanas"
            out.append(f"📌 {e(nombre)} defiende {fut['pts']:,} puntos {cuando} en {e(fut['torneo'])}: puede dosificarse aquí.".replace(",", "."))
        elif ahora >= 100 or (ahora >= 25 and dfs[0].get("cat") in ("CH", "W125")):
            out.append(f"📌 {e(nombre)} defiende {ahora:,} puntos esta semana ({e(dfs[0]['txt'])} en {e(dfs[0]['torneo'])}): le aprieta sumar.".replace(",", "."))
    g = CX.geo(f["torneo"], f["r"].get("tournamentCountry"))
    for nombre, jid in ((A, id1), (B, id2)):
        v = CX.viaje(AN.ficha(jid), f["torneo"], g, hoy)
        if v and not v["mismo"] and v.get("km", 0) >= 5000 and v["dias"] <= 4:
            out.append(f"✈️ {e(nombre)} llega de un viaje largo ({v['km']:,} km) con poco descanso.".replace(",", "."))
    return [x for x in out if not x.startswith(("Las casas ven", "Forma esta semana", "🚩"))]  # eso ya se ve en la cabecera, la comparación o las pistas


def jugadores_html(f, id1, id2):
    """Pestaña Jugadores: rendimiento frente a las casas por condiciones, presión y tipo de rival."""
    import perfil as PF
    import contexto as CX
    e = html.escape
    r = f["r"]
    ini = r.get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    fa, fb = AN.ficha(id1), AN.ficha(id2)
    if not fa or not fb:
        return {}
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    g = CX.geo(f["torneo"], r.get("tournamentCountry")) or {}
    pais_t = r.get("tournamentCountry")
    sup = r.get("surface") or "hard"
    ind = bool(r.get("indoor"))

    def celda(x):
        if not x:
            return "<td class='nu'>–</td>"
        _, n, ex, real, esp = x
        return (f"<td><b>{ex:+.1f}</b> <small>({n})</small><br><small>gana {real:.0%} · esperado {esp:.0%}</small></td>").replace(".", ",")

    def tabla(titulo, la, lb):
        da, db = {x[0]: x for x in la}, {x[0]: x for x in lb}
        claves = list(dict.fromkeys([x[0] for x in la] + [x[0] for x in lb]))
        if not claves:
            return ""
        filas = "".join(f"<tr><td>{e(k)}</td>{celda(da.get(k))}{celda(db.get(k))}</tr>" for k in claves)
        return f"<h5>{titulo}</h5><div class='tw'><table><tr><th></th><th>{e(A)}</th><th>{e(B)}</th></tr>{filas}</table></div>"

    ca = PF.condiciones(fa, hoy, sup, ind, g.get("alt"), pais_t if fa.get("pais") == pais_t else None)
    cb = PF.condiciones(fb, hoy, sup, ind, g.get("alt"), pais_t if fb.get("pais") == pais_t else None)
    h2 = ""
    h = ["<div class='jg2'>"
         "<div class='nu'>Victorias de más (+) o de menos (–) respecto a lo que daban las cuotas de cierre, últimos 2 años; entre paréntesis, partidos.</div>",
         tabla("Según las condiciones de este partido", ca, cb),
         tabla("Según el momento del torneo", PF.detalles(fa, hoy), PF.detalles(fb, hoy)),
         tabla("Según el tipo de rival", PF.vs_tipo_rival(fa, hoy), PF.vs_tipo_rival(fb, hoy)),
         "<div class='nu'>Comprobado con los datos: quien rinde por encima de las cuotas un año no lo repite al siguiente "
         "(correlación casi cero entre 2025 y 2026). Sirve para conocer al jugador, no como señal de apuesta.</div>"]
    pa, pb = PF.presion(fa, hoy), PF.presion(fb, hoy)
    if pa and pb:
        def pc(t):
            a, b, m = t
            if not b:
                return "<td>–</td>"
            v = a / b
            cl = "" if m is None else ("pos" if v >= m + 0.03 else "neg" if v <= m - 0.03 else "")
            return f"<td><b class='{cl}'>{v:.0%}</b> <small>{a}/{b}</small></td>"
        ms = pa["salvados"][2]
        mc = pa["convertidos"][2]
        h2 = ("<div class='jg2'><div class='tw'><table><tr><th></th>"
                 f"<th>{e(A)}</th><th>{e(B)}</th></tr>"
                 f"<tr><td>Bolas de break salvadas{f' <small>(media {ms:.0%})</small>' if ms else ''}</td>{pc(pa['salvados'])}{pc(pb['salvados'])}</tr>"
                 f"<tr><td>Bolas de break convertidas{f' <small>(media {mc:.0%})</small>' if mc else ''}</td>{pc(pa['convertidos'])}{pc(pb['convertidos'])}</tr>"
                 "</table></div><div class='nu'>En verde o rojo, 3 puntos por encima o por debajo de la media de su circuito, en el último año.</div></div>")
    h.append("</div>")
    ex = lambda l: f"{l[0][2]:+.1f}".replace(".", ",").replace("-", "−") if l else "–"
    pz = lambda t: f"{t[0] / t[1]:.0%}" if t[1] else "–"
    return {"exp": "".join(h) if ca or cb else "", "exp_r": f"{e(A)} {ex(ca)}, {e(B)} {ex(cb)} victorias" if ca or cb else "",
            "pre": h2, "pre_r": f"Salvan el {pz(pa['salvados'])} y el {pz(pb['salvados'])} de las bolas de break" if h2 else ""}


# ---------- Rediseño: banderas, pistas "para mirar", cabecera del partido e historial ----------
ISO2 = {"Argentina": "AR", "Australia": "AU", "Austria": "AT", "Belarus": "BY", "Belgium": "BE", "Bolivia": "BO", "Bosnia and Herzegovina": "BA",
        "Brazil": "BR", "Bulgaria": "BG", "Canada": "CA", "Chile": "CL", "China": "CN", "Chinese Taipei": "TW", "Taiwan": "TW", "Colombia": "CO",
        "Croatia": "HR", "Cyprus": "CY", "Czech Republic": "CZ", "Czechia": "CZ", "Denmark": "DK", "Dominican Republic": "DO", "Ecuador": "EC",
        "Egypt": "EG", "Estonia": "EE", "Finland": "FI", "France": "FR", "Georgia": "GE", "Germany": "DE", "Great Britain": "GB",
        "United Kingdom": "GB", "Greece": "GR", "Hong Kong": "HK", "Hungary": "HU", "India": "IN", "Indonesia": "ID", "Ireland": "IE",
        "Israel": "IL", "Italy": "IT", "Japan": "JP", "Kazakhstan": "KZ", "Latvia": "LV", "Lebanon": "LB", "Lithuania": "LT", "Luxembourg": "LU",
        "Malaysia": "MY", "Mexico": "MX", "Moldova": "MD", "Monaco": "MC", "Morocco": "MA", "Netherlands": "NL", "New Zealand": "NZ",
        "Norway": "NO", "Paraguay": "PY", "Peru": "PE", "Philippines": "PH", "Poland": "PL", "Portugal": "PT", "Qatar": "QA", "Romania": "RO",
        "Russia": "RU", "Saudi Arabia": "SA", "Serbia": "RS", "Singapore": "SG", "Slovakia": "SK", "Slovenia": "SI", "South Africa": "ZA",
        "South Korea": "KR", "Korea": "KR", "Spain": "ES", "Sweden": "SE", "Switzerland": "CH", "Thailand": "TH", "Tunisia": "TN", "Turkey": "TR",
        "Ukraine": "UA", "United Arab Emirates": "AE", "Uruguay": "UY", "USA": "US", "United States": "US", "Uzbekistan": "UZ",
        "Venezuela": "VE", "Vietnam": "VN", "Armenia": "AM", "Azerbaijan": "AZ", "Montenegro": "ME", "North Macedonia": "MK", "Kenya": "KE",
        "Nigeria": "NG", "Pakistan": "PK", "Iran": "IR", "Algeria": "DZ", "Jordan": "JO", "Costa Rica": "CR", "Guatemala": "GT",
        "El Salvador": "SV", "Puerto Rico": "PR", "Barbados": "BB", "Jamaica": "JM", "Iceland": "IS", "Malta": "MT", "Andorra": "AD"}


def bandera(pais):
    c = ISO2.get(pais or "")
    if not c:
        return "<img src='banderas/mundo.svg' alt='' title='Internacional'>" if pais in ("World", "Europe") else ""
    return f"<img src='banderas/{c.lower()}.svg' alt='{c}' title='{html.escape(pais)}'>"


def aro(rk):
    """Aro del círculo: oro top 10, plata top 50, azul top 100."""
    try:
        rk = int(rk)
    except (TypeError, ValueError):
        return ""
    return " r1" if rk <= 10 else " r2" if rk <= 50 else " r3" if rk <= 100 else ""


def ava(nombre, pais, jid, cls="", rk=None):
    """Círculo con la bandera de fondo, iniciales y aro por ranking; igual que docs/ava.js."""
    n = (nombre or "").strip().split()
    ini = next((x for x in n if x.endswith(".") or ".-" in x), "")
    ap = next((x for x in n if x != ini), "")
    h = 0
    for c in (jid or nombre or ""):
        h = (h * 31 + ord(c)) % 12
    return f"<span class='ava a{h} {cls}{aro(rk)}' aria-hidden='true'>{bandera(pais)}<b>{html.escape(((ini[:1]) + (ap[:1])).upper() or '?')}</b></span>"


# Qué dice el histórico de cada pista (scripts/backtest_pistas.py, 2025-26). Solo las "probadas" cuentan en "Para mirar".
EVIDENCIA = {
    "forma": ("probada", "En 2025-26, el que llega en mejor forma ganó 1,5 pts más de lo que daban las casas"),
    "mercado": ("probada", "En top 250, el jugador al que va el dinero ganó algo más de lo que daban las casas en los cuatro semestres de 2025-26; a cuota media no da beneficio, hace falta la mejor cuota"),
    "forma_buena": ("probada", "En 2025-26, los jugadores en gran momento ganaron 1,7 pts más de lo que daban las casas"),
    "forma_mala": ("probada", "En 2025-26, los jugadores en mal momento ganaron 1,4 pts menos de lo que daban las casas"),
    "rivales": ("probada", "En 2025-26, el que ganó un 6% más de juegos contra los mismos rivales ganó 2 pts más de lo que daban las casas"),
    "racha_floja": ("probada", "En 2025-26, los que llegaban con racha contra rivales mucho más flojos que el de hoy ganaron 2,9 pts menos de lo esperado"),
    "carga": ("sin efecto", "Llegar con más partidos no le perjudica: en 2025-26 incluso ganó algo más de lo esperado (viene en racha)"),
    "defiende_futuro": ("sin efecto", "En 2025-26 no se vio que estos jugadores rindan menos de lo esperado"),
    "defiende_ahora": ("sin efecto", "En 2025-26 no se vio que estos jugadores rindan más de lo esperado"),
    "viaje": ("sin efecto", "Con pocos casos (258), no se vio que rindan peor de lo esperado"),
    "itf": ("aviso", "Sus partidos ITF no entran en la forma, el Elo ni las señales de la app: mira su ficha para verlos"),
    "sin_explicar": ("aviso", "En 2025-26, con 8 puntos o más sin explicación, el jugador ganó 3,3 pts (±1,4) más de lo que decía el cierre en 1.156 partidos; entre 5 y 8 puntos, nada"),
    "dobles": ("aviso", "Aún no está comprobado cuánto influye: empezamos a guardar los dobles el 22-12-2026"),
    "paron": ("aviso", "Tras un parón largo, su valoración y su forma en la app son de antes de parar: tómalas con pinzas. Aún no está comprobado si el mercado lo tiene en cuenta"),
}


def mto_txt(jid, mtos):
    """'pidió atención médica el 10/12 contra X en Torneo (iba 6-3 2-1, a los 75 min; ganó 6-3 6-4) · 3 esta temporada'."""
    e = html.escape
    m = sorted(mtos, reverse=True)[0]
    fecha, torneo, marc, mins, temp = (list(m) + [None] * 5)[:5]
    ps = []
    if fecha:
        f0 = date.fromisoformat(fecha)
        cerca = [x for x in (AN.ficha(jid) or {}).get("partidos", []) if abs((date.fromisoformat(x[0]) - f0).days) <= 1]
        ps = sorted(cerca, key=lambda x: (abs((date.fromisoformat(x[0]) - f0).days), x[12] != "retirada"))
        if marc:  # el marcador en el momento del MTO tiene que encajar con el resultado final
            ms = re.findall(r"(\d+)-(\d+)", str(marc).split(" (")[0])

            def encaja(x):
                rs = re.findall(r"(\d+)-(\d+)", x[11] or "")
                if len(ms) > len(rs) + (1 if x[12] == "retirada" else 0):
                    return False
                cerr = ms[:-1]  # sets ya terminados
                return all(set(a) == set(b) for a, b in zip(cerr, rs))
            ps = [x for x in ps if encaja(x)]
    hoy = datetime.now(MADRID).date()
    d = (hoy - date.fromisoformat(fecha)).days if fecha else None
    cuando = "hoy" if d == 0 else "ayer" if d == 1 else f"hace {d} días" if d is not None else ""
    t = f"pidió atención médica el {fecha[8:10]}/{fecha[5:7]} ({cuando})" if fecha else "pidió atención médica hace poco"
    if ps:
        x = ps[0]
        t += f" contra <a href='partido.html#{e(jid)}|{e(x[0])}|{e(x[6] or '')}'>{e(x[7] or '')}</a> en {e(x[1])}"
    elif torneo:
        t += f" en {e(torneo)}"
    det = []
    if marc:
        mtxt = str(marc).split(" (")[0]
        if ps:
            ms = re.findall(r"(\d+)-(\d+)", mtxt)
            rs = re.findall(r"(\d+)-(\d+)", ps[0][11] or "")
            if ms[:-1] and all(a == (b[1], b[0]) for a, b in zip(ms[:-1], rs)) and any(a[0] != a[1] for a in ms[:-1]):
                mtxt = " ".join(f"{b}-{a}" for a, b in ms)  # darle la vuelta: desde el punto de vista del jugador
        det.append(f"iba {e(mtxt)}")
    if mins:
        det.append(f"a los {mins} min")
    if ps:
        x = ps[0]
        det.append(("se retiró" if x[12] == "retirada" and not x[10] else ("ganó " if x[10] else "perdió ") + e(x[11] or "")))
    if det:
        t += " (" + ", ".join(det) + ")"
    if temp:
        t += f" · {temp} {'atención médica' if temp == 1 else 'atenciones médicas'} esta temporada"
    return t


def actividad_itf(jid, hoy):
    """Partidos ITF recientes (datos/itf, fuera del Elo y de los modelos) y parones largos de un jugador."""
    fi = AN.ficha(jid)
    if not fi:
        return None
    h = hoy.isoformat()
    itf = [x for x in fi.get("itf", []) if x[0] < h]
    rec = [x for x in itf if (hoy - date.fromisoformat(x[0])).days <= 60]
    # solo cuenta como "viene de ITF" si en el último mes ha jugado al menos tantos ITF como del resto
    i30 = sum(1 for x in itf if (hoy - date.fromisoformat(x[0])).days <= 30)
    o30 = sum(1 for x in fi.get("partidos", []) if x[0] < h and (hoy - date.fromisoformat(x[0])).days <= 30)
    if not (i30 and i30 >= o30):
        rec = []
    fechas = sorted({x[0] for x in fi.get("partidos", []) + itf if x[0] < h}, reverse=True)
    paron = None
    for a, b in zip(fechas, fechas[1:]):
        if (hoy - date.fromisoformat(a)).days > 120:
            break
        dias = (date.fromisoformat(a) - date.fromisoformat(b)).days
        if dias >= 75:
            paron = {"vuelta": a, "dias": dias, "antes": b}
            break
    inactivo = (hoy - date.fromisoformat(fechas[0])).days if fechas else None
    if inactivo is not None and inactivo < 60:
        inactivo = None
    if not rec and not paron and not inactivo:
        return None
    torneos = list(dict.fromkeys(x[1] for x in rec))
    return {"n": len(rec), "g": sum(1 for x in rec if x[10]), "desde": min((x[0] for x in rec), default=None),
            "torneos": torneos, "paron": paron, "inactivo": inactivo, "ultimo": fechas[0] if fechas else None}


ITF_CACHE = {}


def itf_de(jid, f):
    ini = f["r"].get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    k = (jid, hoy)
    if k not in ITF_CACHE:
        try:
            ITF_CACHE[k] = actividad_itf(jid, hoy)
        except Exception as ex:
            print("Aviso ITF:", ex)
            ITF_CACHE[k] = None
    return ITF_CACHE[k]


@functools.lru_cache(1)
def DOBLES():
    return DB.leer()


def dobles_txt(jid, f):
    """[(texto, pesa)] de los dobles recientes: el último jugado (36 h) y si su pareja se retiró o no se presentó (4 días).
    pesa = True si puede llegar cansado o tocado."""
    ini = f["r"].get("startTime")
    if not ini:
        return []
    e = html.escape
    L = DB.de(jid, datetime.fromisoformat(ini.replace("Z", "+00:00")), DOBLES())
    out = []
    for h, x, gano, comp in L:
        if x["e"] in ("completo", "retirada") and h <= 36:
            du = x["du"]
            t = f"{du // 60} h {du % 60:02d} min" if du and du >= 60 else f"{du} min" if du else "duración sin datos"
            out.append((f"terminó un partido de dobles {h:.0f} h antes de este ({t}, {'ganó' if gano else 'perdió'})", bool(du and du >= 80 and h <= 24)))
            break
    for h, x, gano, comp in L:
        if not gano and x["e"] in ("retirada", "walkover", "baja") and h <= 96:
            q = {"retirada": "su pareja se retiró del dobles", "walkover": "su pareja no se presentó al dobles", "baja": "su pareja se dio de baja del dobles"}[x["e"]]
            cu = "hoy" if h < 14 else f"hace {max(1, round(h / 24))} día{'s' if round(h / 24) > 1 else ''}"
            out.append((f"{q} {cu} (con {e(comp)}). Puede ser por él, por su compañero o para reservarse" if (AN.ficha(jid) or {}).get("sexo") != "mujeres"
                        else f"{q} {cu} (con {e(comp)}). Puede ser por ella, por su compañera o para reservarse", True))
            break
    return out


def movido(mk):
    """Puntos (sin margen) que ha ganado el primer jugador desde la apertura; negativo si van hacia el segundo."""
    g, ap = mk.get("ganador"), mk.get("apertura")
    if not g or not ap or not g[0] or not g[1] or not all(ap):
        return 0
    return (PV.sin_margen(g[0], g[1]) - PV.sin_margen(ap[0], ap[1])) * 100


def _hoy(f):
    ini = f["r"].get("startTime")
    return datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()


def fisico(f, jid, r_, corto=False):
    """Lo que puede hacer que un jugador llegue tocado o cansado: lista de frases cortas."""
    hoy, fi, out = _hoy(f), AN.ficha(jid) or {}, []
    dias = lambda x: (hoy - date.fromisoformat(x)).days
    m = sorted((r_ or {}).get("mto") or [], reverse=True)
    if m and m[0][0]:
        out.append(f"pidió atención médica hace {dias(m[0][0])} días")
    rt = [x for x in fi.get("partidos", []) + fi.get("itf", []) if x[12] == "retirada" and not x[10] and 0 <= dias(x[0]) <= 21]
    if rt:
        out.append(f"se retiró de un partido hace {dias(max(x[0] for x in rt))} días")
    it = itf_de(jid, f) or {}
    if it.get("inactivo"):
        out.append(f"{it['inactivo']} días sin competir")
    elif it.get("paron"):
        out.append("acaba de volver de un parón")
    out += [re.sub(r"\. Puede ser.*", "", t) for t, pesa in dobles_txt(jid, f) if pesa]
    mins = sum(x[13] or 0 for x in fi.get("partidos", []) if 0 < dias(x[0]) <= 7 and x[12] != "walkover")
    if mins >= 480:
        out.append(f"{mins // 60} h en pista en 7 días")
    return out


def porque_se_mueve(f, d, rA, rB, id1, id2):
    """Motivos conocidos para que el dinero vaya hacia ese lado. Mismas reglas que la prueba con 2025-26 (analisis/sin_explicar.py), más MTO y dobles."""
    rx, ry, jy = (rA, rB, id2) if d > 0 else (rB, rA, id1)
    (fx, nx), (fy, ny) = AN.forma_num(rx), AN.forma_num(ry)
    out = []
    if nx and fx >= .9:
        out.append("llega en gran momento")
    if ny and fy <= -.9:
        out.append("su rival está en mal momento")
    if not out and nx and ny and fx - fy >= .6:
        out.append("llega en mejor forma")
    return out + [f"su rival {x}" if x[0] not in "0123456789" else f"su rival lleva {x}" for x in fisico(f, jy, ry)]


def url_noticias(nombre, jid):
    s = (NB_J().get(jid) or [""])[0]
    completo = re.sub(r"^w?\d+-", "", s).replace("-", " ") or nombre
    return "https://www.google.com/search?tbm=nws&q=" + quote(completo + " tennis")


def minimas(mk, sg):
    """Cuota desde la que compensa cada jugador: la de la señal 📉, o el precio justo más el margen de la regla."""
    q, pin = mk.get("justa"), mk.get("pinnacle") and all(mk["pinnacle"][:2])
    if q is None:
        return None
    m = [1.03 / q, 1.03 / (1 - q)]
    if pin:   # 🏷️ una casa tuya paga un 3% más que Pinnacle: ahí basta con que siga pagando un 1% más
        for l, p in ((0, q), (1, 1 - q)):
            c = max((v[l] for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]), default=0)
            if c * p >= 1.03 and 1.3 <= c <= 4:
                m[l] = 1.01 / p
    if sg:
        m[sg["lado"]] = sg["minima"]
    return [round(x, 2) for x in m]


def repaso_html(f, mk, sg, rA, rB, id1, id2):
    """Datos para el repaso antes de apostar (docs/repaso.js pinta los colores en el móvil)."""
    mn = minimas(mk, sg)
    if not mn:
        return ""
    cs = [(MIS_CASAS[k], v) for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]]
    mej = [list(max(((v[l], c) for c, v in cs), key=lambda x: x[0])) if cs else None for l in (0, 1)]
    for l in (0, 1):   # si Winamax llega a la mínima, el repaso empieza con su cuota
        o, ok = preferida(mk, l, mn[l])
        if ok:
            mej[l] = [o, "Winamax"]
    q = mk["justa"]
    ev = [(mej[l][0] / mn[l] if mej[l] else 0) for l in (0, 1)]
    pin = mk.get("pinnacle")
    d = movido(mk)
    datos = [[], []]
    for l, jid in enumerate((id1, id2)):
        fi = AN.ficha(jid) or {}
        lim = (_hoy(f) - timedelta(days=365)).isoformat()
        n = sum(1 for x in fi.get("partidos", []) if x[0] >= lim and x[12] != "walkover")
        if n < 10:
            datos[l].append(f"solo {n} partidos en el último año" if n else "sin partidos en el último año")
        if ((itf_de(jid, f) or {}).get("n") or 0) >= 3:
            datos[l].append("viene de jugar ITF y su forma no los cuenta")
    try:
        h = datetime.strptime(f"{_hoy(f).year}/{mk.get('hora')}", "%Y/%d/%m %H:%M").replace(tzinfo=MADRID).timestamp() * 1000
    except (ValueError, TypeError):
        h = None
    D = {"n": [f["A"]["nombre"], f["B"]["nombre"]], "j": [id1, id2], "l": sg["lado"] if sg else (0 if ev[0] >= ev[1] else 1), "min": mn, "mej": mej,
         "pin": round(PV.sin_margen(pin[0], pin[1]), 4) if pin and all(pin[:2]) else None, "mv": round(d, 1),
         "sx": bool(abs(d) >= 5 and not porque_se_mueve(f, d, rA, rB, id1, id2)), "fi": [fisico(f, id1, rA), fisico(f, id2, rB)], "da": datos, "h": h, "q": round(q, 4), "f": f["hora"], "i": COMB.info(f["r"]) or {"ids": [id1, id2], "c": f["circ"], "s": f.get("sup_txt") or f["sup"], "t": f["torneo"]}}
    return f"<div class='rp' data-rp='{html.escape(json.dumps(D, ensure_ascii=False, separators=(',', ':')), quote=True)}'></div>"


def para_mirar(f, mk, sg, rA, rB, id1, id2):
    """'puntos|motivo': cuánto merece la pena mirar este partido (la página enseña los 5 primeros). No es una señal de apuesta."""
    mn, q = minimas(mk, None), mk.get("justa")
    if sg or not mn:   # los que tienen señal ya salen en «Con precio ahora»
        return ""
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    nom = (f["A"]["nombre"], f["B"]["nombre"])
    M = []
    op = []
    for l in (0, 1):
        c = max(((v[l], MIS_CASAS[k]) for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]), default=None, key=lambda x: x[0])
        if c and 1.3 <= c[0] <= 4:
            op.append((c[0] / mn[l], l, c))
    if op:
        r, l, c = max(op, key=lambda x: x[0])
        if r >= 1:
            M.append((4, f"{nom[l]} a {nf(c[0])} en {c[1]} ya compensa, pero sin confirmar"))
        elif r >= .955:
            M.append((3 if r >= .97 else 2, f"{nom[l]} está cerca de compensar: {nf(c[0])} en {c[1]} y pides {nf(mn[l])}"))
    d = movido(mk)
    if abs(d) >= 5:
        x = nom[0] if d > 0 else nom[1]
        if porque_se_mueve(f, d, rA, rB, id1, id2):
            M.append((2, f"el dinero va hacia {x} ({abs(d):.0f} pts)"))
        else:
            M.append((4 if abs(d) >= 8 else 3, f"el dinero va hacia {x} ({abs(d):.0f} pts) y no sabemos por qué"))
    pv, g = PREVISION.get(f["r"].get("matchId")), mk.get("ganador")
    if pv and g and g[0] and g[1]:
        falta = (pv["p"] - PV.sin_margen(g[0], g[1])) * 100
        lp = 0 if falta > 0 else 1
        if abs(falta) >= 2.5 and op and r >= .955 and l != lp:
            M.append((1, "pero espera: su cuota debería subir"))   # el valor está en el lado contrario al que irá el dinero
        elif abs(falta) >= 2.5:
            M.append((2, f"la cuota de {nom[lp]} debería bajar"))
    fav = 0 if q >= .6 else 1 if q <= .4 else None
    if fav is not None and fisico(f, (id1, id2)[fav], (rA, rB)[fav]):
        M.append((1, f"el favorito, {nom[fav]}, llega con dudas físicas"))
    if not M:
        return ""
    M.sort(key=lambda x: -x[0])
    return f"{sum(x[0] for x in M)}|" + ". ".join(t[:1].upper() + t[1:] for _, t in M[:2])


def pistas_partido(f, mk, rA, rB, id1, id2):
    """Lo que el mercado puede estar infravalorando: (icono, texto). Pistas para mirar, no apuestas hechas."""
    import contexto as CX
    import perfil as PF
    e = html.escape
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    ini = f["r"].get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    out = []
    g = CX.geo(f["torneo"], f["r"].get("tournamentCountry"))
    for nombre, jid, r_, otro, ido in ((A, id1, rA, B, id2), (B, id2, rB, A, id1)):
        ficha = AN.ficha(jid)
        # motivación: puntos que defiende y torneo de la semana que viene
        dfs = CX.defensa(ficha, hoy, 3) or []
        if dfs:
            ahora = dfs[0]["pts"]
            fut = max(dfs[1:], key=lambda d: d["pts"]) if len(dfs) > 1 else {"pts": 0}
            if fut["pts"] >= 50 and fut["pts"] >= 3 * max(ahora, 1):
                cuando = "la semana que viene" if fut["k"] == 1 else f"en {fut['k']} semanas"
                out.append(("🎯", f"<b>{e(nombre)}</b> se juega {fut['pts']:,} puntos {cuando} en {e(fut['torneo'])}".replace(",", "."), "defiende_futuro"))
            elif ahora >= 100 or (ahora >= 25 and dfs[0].get("cat") in ("CH", "W125")):
                out.append(("🎯", f"<b>{e(nombre)}</b> se juega {ahora:,} puntos esta semana".replace(",", "."), "defiende_ahora"))
        p = CX.proximos_de(PROXIMOS, jid, f["torneo"])
        if p:
            out.append(("📅", f"<b>{e(nombre)}</b> ya está en el cuadro de {e(p[0][1])}", None))
        # después de ganar un torneo o llegar lejos
        tl = CX.tras_llegar_lejos(ficha, f["torneo"], f["r"].get("surface") or "hard", hoy)
        if tl:
            out.append(("📉" if tl["malo"] else "🏆", f"<b>{e(nombre)}</b> {e(tl['txt'])}", None))
        # físico
        if (r_ or {}).get("mto"):
            out.append(("🚩", f"<b>{e(nombre)}</b> {mto_txt(jid, r_['mto'])}", None))
        v = CX.viaje(ficha, f["torneo"], g, hoy)
        if v and not v["mismo"] and v.get("km", 0) >= 5000 and v["dias"] <= 4:
            out.append(("✈️", f"<b>{e(nombre)}</b> llega de un viaje largo ({v['km']:,} km) con {v['dias']} días de margen".replace(",", "."), "viaje"))
        for t_, _ in dobles_txt(jid, f):
            out.append(("👥", f"<b>{e(nombre)}</b> {t_}", "dobles"))
        # zurdos
        if PF.manos().get(ido) == "L" and ficha:
            vz = [x for x in PF.vs_tipo_rival(ficha, hoy) if x[0] == "Contra zurdos"]
            if vz and vz[0][1] >= 6 and vz[0][2] <= -1.0:
                out.append(("🫲", f"{e(otro)} es zurdo y a <b>{e(nombre)}</b> le cuestan los zurdos ({vz[0][2]:+.1f} victorias frente a lo esperado, {vz[0][1]} partidos)".replace(".", ",", 1), None))
    # carga de partidos: solo si uno llega claramente más castigado que el otro
    nA = sum(((rA or {}).get("sem") or {"g": 0, "p": 0})[k] for k in ("g", "p"))
    nB = sum(((rB or {}).get("sem") or {"g": 0, "p": 0})[k] for k in ("g", "p"))
    if max(nA, nB) >= 4 and abs(nA - nB) >= 2:
        mas, men = (A, B) if nA > nB else (B, A)
        out.append(("🔋", f"<b>{e(mas)}</b> lleva {max(nA, nB)} partidos esta semana; <b>{e(men)}</b>, {min(nA, nB)}", "carga"))
    # ITF y parones: la app no cuenta los ITF en la forma, así que avisa y no da pistas de forma de ese jugador
    iA, iB = itf_de(id1, f), itf_de(id2, f)
    for nombre, it in ((A, iA), (B, iB)):
        if not it:
            continue
        if it["n"]:
            dd = it["desde"]
            out.append(("🎾", f"<b>{e(nombre)}</b> viene de jugar ITF: {it['n']} partidos ({it['g']}-{it['n'] - it['g']}) desde el {dd[8:10]}/{dd[5:7]}"
                        f" ({e(', '.join(it['torneos'][:3]))}). Ojo: la forma de la app no cuenta los ITF", "itf"))
        if it["paron"]:
            pr = it["paron"]; meses = pr["dias"] / 30.4
            cuanto = f"{meses:.0f} meses" if meses >= 2 else f"{pr['dias']} días"
            out.append(("⏸️", f"<b>{e(nombre)}</b> volvió a jugar el {pr['vuelta'][8:10]}/{pr['vuelta'][5:7]} tras {cuanto} sin competir", "paron"))
        if it.get("inactivo"):
            u = it["ultimo"]
            out.append(("⏸️", f"<b>{e(nombre)}</b> lleva {it['inactivo']} días sin competir (último partido el {u[8:10]}/{u[5:7]})", "paron"))
    if iA and iA["n"]:
        rA = None
    if iB and iB["n"]:
        rB = None
    # forma muy distinta
    fa, na = AN.forma_num(rA)
    fb, nb = AN.forma_num(rB)
    if na and nb and abs(fa - fb) >= 1.2:
        mejor, peor = (A, B) if fa > fb else (B, A)
        out.append(("🔥", f"<b>{e(mejor)}</b> llega jugando bastante mejor que <b>{e(peor)}</b> esta semana", "forma"))
    else:
        for nombre, sc, n in ((A, fa, na), (B, fb, nb)):
            if n and sc >= 0.9:
                out.append(("🔥", f"<b>{e(nombre)}</b> está en gran momento esta semana", "forma_buena"))
            elif n and sc <= -0.9:
                out.append(("🥶", f"<b>{e(nombre)}</b> está en mal momento esta semana", "forma_mala"))
    # mercado: cuánto se ha movido y si algo de lo que sabemos lo explica
    d = movido(mk)
    if abs(d) >= 5:
        x, otro, jo = (A, B, id2) if d > 0 else (B, A, id1)
        por = porque_se_mueve(f, d, rA, rB, id1, id2)
        t = f"El mercado se ha movido {abs(d):.0f} pts hacia <b>{e(x)}</b> desde la apertura"
        if por:
            out.append(("💸", f"{t}. Encaja con lo que sabemos: {e(', '.join(por))}", "mercado"))
        else:
            extra = (" En 2025-26, cuando pasó esto con 8 puntos o más, ese jugador ganó unos 3 pts más de lo que decía el cierre: mejor no ir en contra." if abs(d) >= 8 else "")
            out.append(("❓", f"{t} y <b>nada de lo que sabemos lo explica</b>. <a href='{e(url_noticias(otro, jo))}' target='_blank' rel='noopener'>Buscar noticias de {e(otro)}</a>.{extra}", "sin_explicar"))
    mc = mk.get("mov_casas")
    if mc and mc[2] >= 3 and max(mc[0], mc[1]) >= max(3, 0.7 * mc[2]):
        out.append(("💸", f"{max(mc[0], mc[1])} de {mc[2]} casas han movido la cuota a la vez desde las {mc[3]}", "mercado"))
    return out


def info_probada(f, id1, id2):
    """Las dos señales nuevas comprobadas: rivales comunes y racha contra rivales flojos. Devuelve lista (lado, clave, texto, extra)."""
    import info as IN
    ini = f["r"].get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    fa, fb = AN.ficha(id1) or {}, AN.ficha(id2) or {}
    out = []
    if fa and fb:
        rc = IN.rivales_comunes(fa, fb, hoy)
        d = rc["dif_juegos"]
        if d is not None and rc["n"] >= 2 and abs(d) >= 0.06:
            lado = 0 if d > 0 else 1
            out.append((lado, "rivales", f"contra los mismos rivales ({rc['n']}) ganó un {abs(d) * 100:.0f}% más de juegos", 0.020))
        for lado, fx, vrival in ((0, fa, fb.get("val")), (1, fb, fa.get("val"))):
            q = IN.calidad_forma(fx, hoy, vrival)
            if q and q["n"] >= 4 and q["g"] / q["n"] >= 0.7 and q["media_rival"] and vrival and q["media_rival"] <= vrival - 120:
                out.append((1 - lado, "racha_floja", f"la racha de su rival llega contra rivales mucho más flojos (media {q['media_rival']}, hoy {vrival})", 0.029))
    return out


def senal_partido(f, mk, rA=None, rB=None, extra_info=None):
    """🎯 Señal: la cuota debería bajar (scripts/prevision.py) y tu mejor casa paga al menos lo que valdrá la apuesta al cierre.
    Sustituye desde el 22-12-2026 al modelo conjunto (forma, dinero, rivales, racha): repetida la prueba con la valoración que cada
    jugador tenía ese día, aquel daba -0,8% (n=1.152), no +3,9%."""
    g, mid = mk.get("ganador"), f["r"].get("matchId")
    pv = PREVISION.get(mid)
    if not g or not g[0] or not g[1] or not pv:
        return None
    casas = {MIS_CASAS[k]: v for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]}
    p0 = (1 / g[0]) / (1 / g[0] + 1 / g[1])
    op = PV.oportunidad(pv, p0, casas)
    if not op:
        return None
    lado, casa, cuota, minima, falta = op
    p, ph = (p0, pv["p"]) if lado == 0 else (1 - p0, 1 - pv["p"])
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    mot = [f"📉 su cuota justa está ahora en {nf(1 / p)} y debería cerrar cerca de {nf(1 / ph)}"]
    if mk.get("apertura") and all(mk["apertura"]):
        d = (p0 - pv["o"]) * 100 * (1 if lado == 0 else -1)
        if d >= 1.5:
            mot.append(f"💸 el dinero ya va hacia él ({d:.0f} pts desde la apertura)")
    return {"lado": lado, "nombre": (f["A"]["nombre"], f["B"]["nombre"])[lado], "pmod": ph, "motivos": mot, "fuerza": 1, "casa": casa,
            "cuota": cuota, "minima": minima, "justa": 1 / p, "p": p, "ev": ph * cuota - 1, "extra": ph - p,
            "otras": sorted(((k, v[lado]) for k, v in casas.items()), key=lambda kv: -kv[1])}


def sin_partidos():
    """Pantalla de los días sin tenis: cuándo vuelve, tus apuestas pendientes (las pone el móvil) y las últimas finales."""
    MES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    e, hoy = html.escape, datetime.now(MADRID).date()
    fechas = sorted((x[0], x[1] or "") for v in PROXIMOS.values() for x in v if x and x[0])
    if not fechas:   # más allá de lo que publica la fuente: apuntado a mano
        try:
            fechas = sorted((k, v) for k, v in json.loads((RAIZ / "datos" / "calendario.json").read_text(encoding="utf-8")).items() if k > hoy.isoformat())
        except (OSError, ValueError):
            fechas = []
    if fechas:
        d = date.fromisoformat(fechas[0][0])
        n = (d - hoy).days
        t = f"<h4>El tenis vuelve {'mañana' if n == 1 else f'en {n} días'}</h4><p>El {d.day} de {MES[d.month - 1]}, con {e(fechas[0][1])}. Los avisos empezarán a llegar la tarde anterior.</p>"
    else:
        t = "<h4>Hoy y mañana no hay partidos</h4><p>En cuanto se publiquen los próximos, saldrán aquí solos.</p>"
    F = []
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-2:]:
        with open(p, newline="", encoding="utf-8") as fh:
            R = list(csv.DictReader(fh))
        # la fuente no siempre dice la ronda: también es final el único partido del último día de un torneo ya acabado
        ult = {}
        for r in R:
            ult[(r["torneo"], r["tour"])] = max(ult.get((r["torneo"], r["tour"]), ""), r["fecha"])
        n = {}
        for r in R:
            n[(r["torneo"], r["tour"], r["fecha"])] = n.get((r["torneo"], r["tour"], r["fecha"]), 0) + 1
        for r in R:
            k = (r["torneo"], r["tour"])
            if r["estado"] != "walkover" and r["fecha"] < hoy.isoformat() and (r["ronda"] == "Final" or (not r["ronda"] and r["fecha"] == ult[k] and n[(*k, r["fecha"])] == 1)):
                F.append(r)
    CIR = {"atp": "ATP", "wta": "WTA", "challenger-men": "Challenger", "challenger-women": "WTA 125"}
    F = sorted(F, key=lambda r: r["fecha"], reverse=True)[:6]
    fin = "".join(f"<a href='partido.html#{e(r['ganador_id'])}|{r['fecha']}|{e(r['perdedor_id'])}'><b>{e(r['ganador'])}</b> ganó a {e(r['perdedor'])}<small>{e(r['torneo'])}, {CIR.get(r['tour'], '')} · {e(r['resultado'])}</small></a>" for r in F)
    return (f"<div class='rec vac'>{t}</div><div id='pend'></div>" + (f"<div class='rec vac'><h4>Últimas finales</h4><div class='fin2'>{fin}</div></div>" if fin else "")
            + "<div class='rec vac'><h4>Mientras tanto</h4><p><a href='ejemplo.html'>Ver un día de ejemplo</a> para practicar con la app.</p><p><a href='pronosticos.html?ej'>Hacer pronósticos de prueba</a> con partidos de la semana pasada.</p></div>")


def recorrido_html(f, mk):
    """De dónde viene la cuota y adónde debería ir: cuota justa (sin margen) al abrir, ahora y al cierre previsto."""
    g, ap = mk.get("ganador"), mk.get("apertura")
    if not g or not g[0] or not g[1] or not ap or not all(ap):
        return ""
    e, nf = html.escape, lambda p: f"{1 / p:.2f}".replace(".", ",")
    p0, p1 = PV.sin_margen(ap[0], ap[1]), PV.sin_margen(g[0], g[1])
    pv = PREVISION.get(f["r"].get("matchId"))
    p2 = pv["p"] if pv else None
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    fila = lambda n, a, b, c: (f"<tr><td>{e(n)}</td><td>{nf(a)}</td><td>{nf(b)}</td>" + (f"<td class='fu{' ba' if c - b >= 0.015 else ''}'>{nf(c)}</td>" if c else "") + "</tr>")
    d, q = (p1 - p0) * 100, ((p2 - p1) * 100 if p2 else 0)
    hecho = "Apenas se ha movido desde que abrió." if abs(d) < 1.5 else f"El dinero ha ido hacia <b>{e(A if d > 0 else B)}</b>: {abs(d):.0f} pts desde que abrió."
    falta = "" if not p2 else (" No se espera mucho más movimiento." if abs(q) < 1.5 else f" Debería {'ir' if abs(d) < 1.5 else 'seguir'} hacia <b>{e(A if q > 0 else B)}</b>, unos {abs(q):.0f} pts{'' if abs(d) < 1.5 else ' más'}."
                               if d * q >= 0 or abs(d) < 1.5 else f" Se espera que se dé la vuelta hacia <b>{e(A if q > 0 else B)}</b>, unos {abs(q):.0f} pts.")
    l = 0 if (p2 if p2 else p1) >= p0 else 1
    pp = [p if l == 0 else 1 - p for p in (p0, p1, p2) if p]
    mx, mi = max(pp), min(pp)
    ys = [58 - 34 * (p - mi) / max(mx - mi, .02) for p in pp]  # más probabilidad = cuota más baja = más abajo en el dibujo
    ys = [82 - y for y in ys]
    xs = [44, 180, 316][:len(pp)]
    dib = (f"<svg class='rut' viewBox='0 0 360 92' role='img' aria-label='Cuota de {e((A, B)[l])}'><path d='M{xs[0]} {ys[0]:.0f}L{xs[1]} {ys[1]:.0f}'/>"
           + (f"<path class='fut' d='M{xs[1]} {ys[1]:.0f}L{xs[2]} {ys[2]:.0f}'/>" if len(pp) > 2 else "")
           + "".join(f"<circle cx='{x}' cy='{y:.0f}' r='5' class='{'fut' if i == 2 else ''}'/><text x='{x}' y='{y - 11:.0f}'>{nf(p)}</text><text x='{x}' y='90' class='pie'>{n}</text>"
                     for i, (x, y, p, n) in enumerate(zip(xs, ys, pp, ("Abrió", "Ahora", "Cierre previsto")))) + "</svg>")
    f["_ruta"] = (e((A, B)[l]), nf(pp[0]), nf(pp[1]), nf(pp[2]) if len(pp) > 2 else "")
    return (f"<div class='rec'><h4>Adónde va la cuota</h4><p class='rq'>Cuota de <b>{e((A, B)[l])}</b></p>{dib}<table><tr><th></th><th>Abrió</th><th>Ahora</th>{'<th>Cierre previsto</th>' if p2 else ''}</tr>"
            + fila(A, p0, p1, p2) + fila(B, 1 - p0, 1 - p1, 1 - p2 if p2 else None) + f"</table><p>{hecho}{falta}</p>"
            f"<div class='nu'>Cuotas justas, sin el margen de la casa. {'La previsión acierta la dirección 3 de cada 4 veces cuando espera 2 puntos o más; con menos, es orientativa.' if p2 else 'Sin previsión: faltan partidos de alguno de los dos.'}</div></div>")


def casas_html(f, mk):
    """Lo que paga cada casa y si es más o menos de lo justo (Pinnacle si la hay; si no, la media sin margen)."""
    cs = {k: v for k, v in (mk.get("casas") or {}).items() if v and v[0] and v[1]}
    g = mk.get("ganador")
    if not cs or not g or not g[0] or not g[1]:
        return ""
    e, nf = html.escape, lambda x: f"{x:.2f}".replace(".", ",")
    pin = mk.get("pinnacle")
    hay = bool(pin and pin[0] and pin[1])
    p = PV.sin_margen(pin[0], pin[1]) if hay else PV.sin_margen(g[0], g[1])
    pc = lambda x: f"{x * 100:+.0f}%".replace("-", "−")
    mias = sorted(((MIS_CASAS[k], v) for k, v in cs.items() if k in MIS_CASAS), key=lambda kv: -max(kv[1][0] * p, kv[1][1] * (1 - p)))
    if not mias:
        return ""
    m0, m1 = max(v[0] for _, v in mias), max(v[1] for _, v in mias)
    cel = lambda o, q, mejor: f"<td class='{'me' if mejor else ''}'><b>{nf(o)}</b><small>{pc(o * q - 1)}</small></td>"
    fs = "".join(f"<tr><td>{e(k)}</td>{cel(v[0], p, v[0] == m0)}{cel(v[1], 1 - p, v[1] == m1)}</tr>" for k, v in mias)
    if hay:
        fs += f"<tr class='pin'><td>Pinnacle<small>referencia</small></td><td><b>{nf(pin[0])}</b></td><td><b>{nf(pin[1])}</b></td></tr>"
    return (f"<div class='csa'><h4>Qué paga cada una de tus casas</h4><table><tr><th>Casa</th><th>{e(f['A']['nombre'])}</th><th>{e(f['B']['nombre'])}</th></tr>{fs}</table>"
            f"<div class='nu'>El porcentaje es lo que ganas o pierdes de media frente al precio justo {'de Pinnacle' if hay else '(media de las casas, sin margen)'}. En verde, la que mejor paga.</div></div>")


def senal_html(sg):
    if not sg:
        return ""
    e = html.escape
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    ben = f"{sg['ev'] * 100:+.1f}%".replace(".", ",")
    otras = " · ".join(f"{e(c)} {nf(o)}" for c, o in sg["otras"][:5])
    return (f"<div class='sgn'><h4>🎯 Señal: <b>{e(sg['nombre'])}</b> a ganar el partido</h4><ul>"
            + "".join(f"<li>{m}</li>" for m in sg["motivos"])
            + f"</ul><div class='sgp'><div><span>Mejor de tus casas</span><b>{nf(sg['cuota'])}</b><small>{e(sg['casa'])}</small></div>"
            f"<div><span>Entra solo a</span><b>{nf(sg['minima'])}</b><small>o más</small></div>"
            f"<div><span>Valor estimado</span><b>{ben}</b><small>frente al cierre previsto</small></div></div>"
            f"<div class='nu'>Tus casas: {otras}. En partidos que el modelo no había visto (julio-diciembre 2026) acertó hacia dónde iba la cuota "
            "3 de cada 4 veces. Eso ayuda a coger buen precio, pero <b>aún no está demostrado que gane dinero</b>: se está probando en papel. "
            "Vale solo para el <b>ganador del partido</b>. Comprueba la cuota antes de apuntarla: puede haber cambiado.</div></div>")


def analisis_html(f, id1, id2, mk, rk1, rk2):
    """Pestaña Análisis: proyección, rivales comunes, calidad de la forma, perfiles, sede, cansancio, motivación."""
    import info as IN
    import contexto as CX
    e = html.escape
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    ini = f["r"].get("startTime")
    hoy = datetime.fromisoformat(ini.replace("Z", "+00:00")).astimezone(MADRID).date() if ini else datetime.now(MADRID).date()
    fa, fb = AN.ficha(id1) or {}, AN.ficha(id2) or {}
    sup = {"dura": "hard", "dura (cubierta)": "hard", "tierra": "clay", "hierba": "grass"}.get(f["sup"], f["sup"])
    sexo = fa.get("sexo") or fb.get("sexo") or ("mujeres" if f["r"].get("tour") in ("wta", "challenger-women", "wta-125") else "hombres")
    nf = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")
    chip = lambda n: (lambda t: f"<span class='fia {t[0]}'>{t[1]}</span>")(IN.fiabilidad(n))
    tag_p = "<span class='evp2'>ℹ️ ayuda, no basta</span>"
    tag_i = "<span class='evi2'>solo informativo</span>"
    out = {}
    # --- proyección
    try:
        pr = IN.proyeccion(IN.sr_jugador(id1, sexo, sup), IN.sr_jugador(id2, sexo, sup), sup, f.get("vel"))
    except Exception as ex:
        print("Aviso proyección:", ex); pr = None
    if pr:
        c = IN.calibrar(pr)
        filas = [("Mantiene su saque", f"{c['hold_a']:.0%}", f"{c['hold_b']:.0%}")]
        tot = mk.get("total")
        lin = ""
        if tot:
            pm = IN.p_mas(c["dist"], tot[0])
            qo = (1 / tot[1]) / (1 / tot[1] + 1 / tot[2]) if tot[1] and tot[2] else None
            lin = (f"<div class='pj'><span>Más de {nf(tot[0], 1)} juegos</span><b>{pm:.0%}</b><small>casas: {qo:.0%}</small></div>" if qo else "")
        out["proy"] = (f"{nf(c['juegos'], 1)} juegos, {c['tres_sets']:.0%} de ir a 3 sets", f"<section class='an'><h4>🎾 Cómo puede ir el partido {tag_i}</h4>"
                   f"<div class='pjs'><div class='pj'><span>Juegos esperados</span><b>{nf(c['juegos'], 1)}</b></div>"
                   f"<div class='pj'><span>Se va a 3 sets</span><b>{c['tres_sets']:.0%}</b></div>"
                   f"<div class='pj'><span>Habrá tie-break</span><b>{c['tiebreak']:.0%}</b></div>{lin}</div>"
                   f"<table class='an2'><tr><th></th><th>{e(A)}</th><th>{e(B)}</th></tr>"
                   + "".join(f"<tr><td>{t}</td><td><b>{x}</b></td><td><b>{y}</b></td></tr>" for t, x, y in filas)
                   + "</table><div class='nu'>Cruza el saque de cada uno con el resto del otro (corregidos por el nivel de sus rivales, en esta superficie y con la velocidad de este torneo). "
                   "Comprobado con 17.000 partidos de 2026: describe bien el partido, pero <b>no bate a las casas</b> ni en ganador ni en total de juegos. Úsalo para entender el partido y para el directo.</div></section>")
    # --- rivales comunes
    try:
        rc = IN.rivales_comunes(fa, fb, hoy)
    except Exception as ex:
        print("Aviso rivales comunes:", ex); rc = None
    if rc and rc["n"]:
        dif = rc["dif_juegos"]
        prob = dif is not None and rc["n"] >= 2 and abs(dif) >= 0.06
        res = ""
        if dif is not None:
            quien = A if dif > 0 else B
            res = (f"<p class='rcs'>Contra los mismos rivales, <b>{e(quien)}</b> ganó un <b>{abs(dif) * 100:.0f}% más de juegos</b>. "
                   + (f"{tag_p} En 2025-26, el jugador con esta ventaja (6 puntos o más, con 2+ rivales comunes) ganó 2 pts más de lo que esperaba el mercado.</p>" if prob
                      else (f"Solo hay {rc['n']} rival en común: muy poco para fiarse, no es señal.</p>" if rc["n"] < 2
                            else "La diferencia es pequeña: no es señal.</p>")))
        def celda(lst):
            return " ".join(f"<a href='partido.html#{e(x_id)}|{e(p[0])}|{e(p[6])}' class='rsr {'g' if p[10] else 'p'}' title='{e(p[0])} {e(p[1])}'>{'G' if p[10] else 'P'} <small>{e(p[11] or '')}</small></a>"
                            for x_id, p in lst)
        filas = "".join(f"<tr><td><a href='jugadores.html#{e(x['rid'])}'>{e(x['rival'])}</a></td><td>{celda([(id1, p) for p in x['a'][:3]])}</td><td>{celda([(id2, p) for p in x['b'][:3]])}</td></tr>"
                        for x in rc["filas"][:10])
        out["rc"] = ((f"{e(quien)} ganó un {abs(dif) * 100:.0f}% más de juegos" if dif is not None else f"{rc['n']} en común"), f"<section class='an'><h4>🤝 Rivales comunes (último año) {chip(rc['n'] * 2)}</h4>{res}"
                   f"<div class='tw'><table class='an2'><tr><th>Rival</th><th>{e(A)} <small>{rc['ga']}-{rc['na'] - rc['ga']}</small></th><th>{e(B)} <small>{rc['gb']}-{rc['nb'] - rc['gb']}</small></th></tr>{filas}</table></div></section>")
    # --- calidad de la forma
    va, vb = fa.get("val"), fb.get("val")
    bloques = []
    for nombre, fx, vrival in ((A, fa, vb), (B, fb, va)):
        try:
            q = IN.calidad_forma(fx, hoy, vrival)
        except Exception:
            q = None
        if not q:
            continue
        trampa = q["n"] >= 4 and q["g"] / q["n"] >= 0.7 and q["media_rival"] and vrival and q["media_rival"] <= vrival - 120
        vm = q["vs_mejores"]
        bloques.append(f"<div class='cf {'trap' if trampa else ''}'><b>{e(nombre)}</b>: {q['g']}-{q['n'] - q['g']} en sus últimos {q['n']} partidos"
                       + (f" · rival medio <b>{q['media_rival']}</b> de valoración" if q["media_rival"] else "")
                       + (f" (hoy: <b>{vrival}</b>)" if vrival else "")
                       + (f" · contra rivales mejores que él: {vm[0]}-{vm[1] - vm[0]}" if vm[1] else "")
                       + (f"<div class='aviso'>⚠️ Racha contra rivales bastante más flojos que el de hoy {tag_p}: en 2025-26 estos jugadores ganaron 2,9 pts <b>menos</b> de lo esperado (el mercado se fía demasiado de la racha).</div>" if trampa else "")
                       + "</div>")
    if bloques:
        resf = "; ".join(re.sub(r"<[^>]+>", "", b).split(" en sus")[0] for b in bloques)
        out["cal"] = (resf, f"<section class='an'><h4>📈 ¿Contra quién ha ganado?</h4>{''.join(bloques)}</section>")
    # --- perfil de juego (scripts/estilo.py; lo dibuja docs/perfil.js)
    try:
        import estilo as ES
        J, _ = ES.perfiles(hoy.isoformat())
        ja, jb = J.get(id1), J.get(id2)
        hueco = lambda q: f"<div class='pfj' data-p='{q}' data-j='{e(id1)},{e(id2)}' data-s='{sup}'></div>"
        if ja or jb:
            t_ = [f"{e(n)}: {x['tipo'][0].lower() + x['tipo'][1:]}" for n, x in ((A, ja), (B, jb)) if x]
            out["perf"] = ("; ".join(t_), hueco("quien"))
            out["_tipos"] = (ja["tipo"] if ja else "", jb["tipo"] if jb else "")
            out["rasgos"] = ("Saque, resto y ritmo, frente a su circuito", hueco("rasgos") + hueco("cien"))
            out["supf"] = ("Dónde juega mejor, si ha cambiado y a quién se parece", hueco("sup"))
        if ja and jb:
            out["choque"] = ("Quién saca más partido a su saque", hueco("choque"))
        bl, cort = [], []
        for nombre, fx, jid, o, on in ((A, fa, id1, id2, B), (B, fb, id2, id1, A)):
            c = ES.contra_parecidos(fx, o, hoy) if fx else None
            if not c:
                continue
            esp = "" if c["esp"] is None else f" Las casas esperaban {nf(c['esp'], 1)}."
            cort.append(f"{e(nombre)} {c['g']}-{c['n'] - c['g']}")
            fs = "".join(f"<tr><td><span class='rs {'g' if p[10] else 'p'}'>{'G' if p[10] else 'P'}</span></td><td><a href='jugadores.html#{e(p[6])}'>{e(p[7] or '')}</a><br><small>{e(p[0][8:10])}/{e(p[0][5:7])}/{e(p[0][2:4])}, {e(p[1])}</small></td>"
                         f"<td><a class='vp' href='partido.html#{e(jid)}|{e(p[0])}|{e(p[6])}'>{e(p[11] or '')}</a></td></tr>" for p in c["ps"])
            bl.append(f"<h5>{e(nombre)} contra jugadores del estilo de {e(on)}</h5><p class='pf-n'><b class='g'>{c['g']}-{c['n'] - c['g']}</b><span>en {c['n']} partido{'s' if c['n'] > 1 else ''}.{esp}</span></p><table class='hi'>{fs}</table>")
        if bl:
            out["simil"] = ("; ".join(cort), "<div class='hist'>" + "".join(bl) + "<p class='nu'>Los 40 jugadores que más se parecen al rival de hoy por cómo sacan y restan, en los últimos 2 años. "
                            "Probado en 2026: no da ventaja clara frente a las cuotas. Úsalo para saber qué partidos mirar.</p></div>")
    except Exception as ex:
        print("Aviso perfil:", ex)
    # --- sede y velocidad
    bl = []
    for nombre, fx in ((A, fa), (B, fb)):
        try:
            ed = IN.sede(fx, hoy, f["torneo"])
            vv = IN.velocidad(fx, hoy, f.get("vel"))
        except Exception:
            ed, vv = [], None
        t = []
        et = SB.en_este((fx or {}).get("id"), (fx or {}).get("partidos") or [], f["torneo"], f["r"].get("tour") or "") if fx else None
        if et and et["w"] + et["l"]:
            t.append(f"En este torneo, <b>{et['w']}-{et['l']}</b> en toda su carrera ({et['a']} {'años' if et['a'] > 1 else 'año'}). " + (f"Fue campeón en {et['y']}" if et["o"] == 8 else f"Lo mejor: {et['m']} en {et['y']}" if et["m"] else ""))
        elif ed:
            t.append("En este torneo: " + " · ".join(f"{x['anio']} <b>{x['g']}-{x['p']}</b>" for x in ed))
        elif fx:
            t.append("Primera vez en este torneo")
        if vv and vv["hoy"] in ("rápida", "lenta"):
            g = vv["rapida" if vv["hoy"] == "rápida" else "lenta"]
            if g and g["n"] >= 3:
                t.append(f"En pistas {vv['hoy']}s como la de hoy: {g['g']}-{g['n'] - g['g']}, "
                         f"{'+' if g['exceso'] >= 0 else ''}{nf(g['exceso'], 1)} victorias frente a lo que esperaba el mercado {chip(g['n'])}")
        if t:
            bl.append(f"<li><b>{e(nombre)}</b>: {' · '.join(t)}</li>")
    if bl:
        out["sede"] = ("Cómo les ha ido aquí", f"<section class='an'><h4>📍 Esta sede y esta pista {tag_i}</h4><ul class='an3'>{''.join(bl)}</ul></section>")
    # --- cansancio
    g = CX.geo(f["torneo"], f["r"].get("tournamentCountry"))
    if g:
        g = dict(g, _torneo=f["torneo"])
    bl = []
    for nombre, fx in ((A, fa), (B, fb)):
        try:
            c = IN.cansancio(fx, hoy, g, CX.geo)
        except Exception:
            c = None
        if not c:
            continue
        col = "var(--ok)" if c["indice"] < 30 else "var(--mid)" if c["indice"] < 60 else "var(--ko)"
        bl.append(f"<div class='can'><div class='cn'><b>{e(nombre)}</b><span>{c['indice']}/100</span></div><div class='cb'><i style='width:{max(3, c['indice'])}%;background:{col}'></i></div>"
                  f"<small>{c['n14']} partidos y {nf(c['min14'] / 60, 1)} h en pista en 14 días"
                  + (f" · {c['dias_sin']} días desde su último partido" if c["dias_sin"] is not None else "")
                  + ("".join(f" · {m}" for m in c["motivos"][1:] if not m.endswith('14 días')) if c["motivos"] else "") + "</small></div>")
    if bl:
        resc = " y ".join(re.findall(r"<span>(\d+)/100", "".join(bl))) + " sobre 100"
        out["can"] = (resc, f"<section class='an'><h4>🔋 Cansancio acumulado {tag_i}</h4>{''.join(bl)}"
                   "<div class='nu'>Suma horas en pista, días seguidos jugando, partidos largos, viajes y cambios de huso. "
                   "En 2025-26 el cansancio <b>no mostró efecto</b> frente a lo que ya descuenta el mercado: no apuestes solo por esto.</div></section>")
    # --- lo que se juegan: puntos si gana o pierde, lo que le caduca y dónde está inscrito
    try:
        bl, cor = [], []
        mil = lambda n: f"{n:,.0f}".replace(",", ".")
        tn_ = f["r"].get("tournament") or f["torneo"]
        pj_ = {i: SB.aqui(i, x.get("partidos") or [], tn_, hoy) for i, x in ((id1, fa), (id2, fb))}
        rd_ = SB.ronda_de(pj_[id1], pj_[id2], f["r"].get("tour") or "", tn_, hoy)
        for nombre, jid, fx in ((A, id1, fa), (B, id2, fb)):
            ms = (fx or {}).get("mas") or {}
            p, li = ms.get("p"), []
            sp = SB.si_pasa(jid, f["r"].get("tour") or "", tn_, hoy, rd_, pj_[jid]) if p and rd_ else None
            if sp:
                (n0, r0, _), (n1, r1, g1) = sp
                pz = (lambda r: f"n.º {r}") if p["ok"] else (lambda r: f"alrededor del {round(r, -1) or r}")
                li.append(f"<div class='sip'><span><b>{pz(r1)}</b>si gana, con {mil(n1)} puntos</span><span><b>{pz(r0)}</b>si pierde, con {mil(n0)}</span></div>")
                cor.append(f"{e(nombre)}: {'+' + mil(n1 - n0) if n1 > n0 else 'sin puntos nuevos'} si gana")
            if p:
                cae = [(k, x) for k, x in enumerate(CX.defensa(fx, hoy, 4) or []) if x["bruto"]]
                for k, x in cae[:2]:
                    cu = "Esta semana" if k == 0 else "La semana que viene" if k == 1 else f"En {k} semanas"
                    li.append(f"<p>{cu} le caducan <b>{mil(x['bruto'])}</b> puntos ({e(x['txt'])} en {e(x['torneo'])}). " + (f"De verdad pierde {mil(x['pts'])}, porque entra otro resultado que tenía fuera." if x["pts"] < x["bruto"] else "Los pierde enteros.") + "</p>")
                if not cae:
                    li.append("<p>No le caduca nada en el próximo mes: lo que gane, suma.</p>")
            ag = [x for x in SB.agenda(jid, hoy + timedelta(days=7 - hoy.weekday())) if x[4] != "baja"][:2]
            if ag:
                es = {"cuadro": "cuadro", "invitado": "invitación", "previa": "previa", "reserva": "reserva"}
                li.append("<p>Después está inscrito en " + " y ".join(f"<b>{e(x[1])}</b> ({es.get(x[4], x[4])}, {x[0][8:10]}/{x[0][5:7]})" for x in ag) + ".</p>")
            for d, tn, _ in SB.bajas(jid):
                if d:
                    li.append(f"<p class='bj'>Se dio de baja de {e(tn)} el {d[8:10]}/{d[5:7]}.</p>")
            if li:
                bl.append(f"<div class='mjg'><h5>{e(nombre)}</h5>{''.join(li)}</div>")
        if bl:
            out["mot"] = ("; ".join(cor) or "Puntos que le caducan y próximos torneos", "<section class='an'>" + "".join(bl) + "<div class='nu'>Puestos calculados con el ranking de hoy; pueden cambiar según lo que hagan los demás. "
                          "En 2025 y 2026, defender muchos puntos no cambió el rendimiento: te ayuda a entender su semana, no a encontrar cuota.</div></section>")
    except Exception as ex:
        print("Aviso puntos:", ex)
    return out


def pistas_html(pis, extra=()):
    """Lo más importante para entender el partido, en frases cortas. Primero lo que avisa de datos incompletos."""
    orden = {"aviso": 0, "probada": 1, None: 2, "sin efecto": 3}
    pis = sorted(pis, key=lambda x: orden[EVIDENCIA.get(x[2], (None,))[0]])
    li = [f"<li><span>{ic}</span><span>{tx}</span></li>" for ic, tx, _ in pis] + [f"<li><span>•</span><span>{x}</span></li>" for x in extra]
    if not li:
        return ""
    mas = f"<details class='mas'><summary>Ver {len(li) - 4} más</summary><ul>{''.join(li[4:])}</ul></details>" if len(li) > 5 else "".join(li[4:])
    corte = li[:4]
    dentro = "".join(corte) + (mas if len(li) <= 5 else "")
    return (f"<div class='cj2'><h4>Claves del partido</h4><ul class='clv'>{dentro}</ul>{mas if len(li) > 5 else ''}"
            "<p class='nu'>Ayudan a entender el partido. Por sí solas no dan beneficio: lo que decide es el precio.</p></div>")


@functools.lru_cache(1)
def NB_J():
    return NB.enlaces()


def cabecera_partido(f, id1, id2, rA, rB, mk, pA):
    """Los dos jugadores, cada uno a su lado de la red, sobre una pista del color de la superficie."""
    e, nf = html.escape, lambda x: f"{x:.2f}".replace(".", ",")
    q = mk.get("justa")
    q = q if q is not None else pA
    lados = []
    for lado, (nombre, jid, pj) in enumerate(((f["A"]["nombre"], id1, f["r"].get("player1") or {}), (f["B"]["nombre"], id2, f["r"].get("player2") or {}))):
        fi = AN.ficha(jid) or {}
        rk = pj.get("rank") or fi.get("ranking")
        p = None if q is None else (q if lado == 0 else 1 - q)
        lados.append(f"<div class='hj'><div class='hav'>{ava(nombre, pj.get('country') or fi.get('pais'), jid, 'g', rk)}"
                     + (f"<b class='{'fav' if p >= .5 else ''}'>{p * 100:.0f}<i>%</i></b>" if p else "") + "</div>"
                     f"<a href='jugadores.html#{e(jid)}'>{e(nombre)}</a>"
                     f"<small>{f'n.º {rk}' if rk else 'sin ranking'}<button type='button' class='st' data-id='{e(jid or '')}' data-n='{e(nombre)}' aria-label='Seguir a {e(nombre)}'>☆</button></small>"
                     + (f"<span class='hq'>cuota justa <b>{nf(1 / p)}</b></span>" if p else "") + "</div>")
    barra = f"<div class='hb'><i style='width:{q * 100:.0f}%'></i></div>" if q is not None else ""
    return f"<div class='hero {VI.sup_clase(f.get('sup_txt') or f['sup'])}'>{VI.PISTA}<div class='hjs'>{lados[0]}{lados[1]}</div>{barra}</div>"


def carne(fi):
    """Edad, altura, mano y mejor ranking, en una línea."""
    v = ((fi or {}).get("mas") or {}).get("v")
    if not v:
        return ""
    m = fi.get("sexo") == "mujeres"
    x = [f"{v['ed']} años" if v.get("ed") else "", f"{v['h'] / 100:.2f} m".replace(".", ",") if v.get("h") else "", {"L": "zurda" if m else "zurdo", "R": "diestra" if m else "diestro"}.get(v.get("m"), ""),
         f"llegó al {v['r'][0]} en {v['r'][1][:4]}" if v.get("r") else ""]
    return f"<small>{', '.join(y for y in x if y)}</small>"


def enlaces_jugadores(f, id1, id2):
    """Ficha propia, Tennis Abstract y TenniStack de cada jugador."""
    e, out = html.escape, []
    for nombre, jid, pj in ((f["A"]["nombre"], id1, f["r"].get("player1") or {}), (f["B"]["nombre"], id2, f["r"].get("player2") or {})):
        fi = AN.ficha(jid) or {}
        out.append(f"<div class='jl'>{ava(nombre, pj.get('country') or fi.get('pais'), jid, '', pj.get('rank') or fi.get('ranking'))}<div><b>{e(nombre)}</b>{carne(fi)}</div><span><a href='jugadores.html#{e(jid)}'>Ficha</a>"
                   + "".join(f"<a href='{e(u)}' target='_blank' rel='noopener'>{w}</a>" for w, u in NB.urls(jid, fi.get("sexo"), NB_J())) + "</span></div>")
    return "<div class='cj2 jls'>" + "".join(out) + "</div>"


def preferida(mk, l, mn):
    """(cuota de Winamax a ese lado, ¿llega a la mínima?) o (None, False) si no hay dato."""
    c = (mk.get("casas") or {}).get("Winamax")
    return (c[l], bool(mn and c[l] >= mn)) if c and c[0] and c[1] else (None, False)


def winamax_html(mk, l, mn):
    o, ok = preferida(mk, l, mn)
    t = f"{o:.2f}".replace(".", ",") if o else ""
    return f"<p class='wmx'>{f'✅ Winamax paga <b>{t}</b>: llega a la mínima' if ok else f'❌ Winamax paga <b>{t}</b>: no llega' if o else 'Winamax: sin dato, míralo en su app'}</p>"


def precio_html(f, mk, sg):
    """La respuesta corta: ¿alguna de tus casas paga lo suficiente? Si no, a partir de qué cuota."""
    e, nf = html.escape, lambda x: f"{x:.2f}".replace(".", ",")
    A, B = f["A"]["nombre"], f["B"]["nombre"]
    mias = {MIS_CASAS[k]: v for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]}
    def entra(eti, l, cuota, casa, mn, texto, pie):
        return (f"<div class='pre si'><span class='et'>{eti}</span><h4>{e((A, B)[l])}</h4><div class='dos'><div><b>{nf(cuota)}</b><span>te paga {e(casa)}</span></div>"
                f"<div><b>{nf(mn)}</b><span>mínimo para entrar</span></div></div>{VI.pastillas(mias, l, mn)}<p>{texto}</p><small>{pie}</small></div>")
    if sg:
        return entra("Su cuota debería bajar", sg["lado"], sg["cuota"], sg["casa"], sg["minima"], f"Se espera que cierre cerca de {nf(1 / sg['pmod'])}.",
                     "Regla en prueba: acierta hacia dónde va la cuota 3 de cada 4 veces, pero aún no está demostrado que gane dinero.")
    q = mk.get("justa")
    cs = list(mias.items())
    if q is None or not cs:
        return "<div class='pre'><h4>Aún no hay cuotas de tus casas</h4><p>Aparecerán aquí en cuanto las publiquen.</p></div>"
    pin = mk.get("pinnacle") and all(mk["pinnacle"][:2])
    mej = [max(((v[l], c) for c, v in cs), key=lambda x: x[0]) for l in (0, 1)]
    val = [mej[0][0] * q - 1, mej[1][0] * (1 - q) - 1]
    l = 0 if val[0] >= val[1] else 1
    if pin and val[l] >= 0.03 and 1.3 <= mej[l][0] <= 4:
        return entra("Pagan de más", l, mej[l][0], mej[l][1], round(1.01 / (q if l == 0 else 1 - q), 2), f"Es un {val[l]:.0%} más de lo que marca Pinnacle.",
                     "Regla en prueba. Comprueba la cuota en tu casa: puede haber cambiado.")
    mn = minimas(mk, None)
    def lado(n, l, m):
        falta = max(0, mn[l] / m[0] - 1)
        return (f"<div class='lj'><b>{e(n)}</b><div class='dos'><div><b>{nf(m[0])}</b><span>te paga {e(m[1])}</span></div><div><b>{nf(mn[l])}</b><span>mínimo</span></div></div>"
                f"<div class='fal'><i style='width:{max(6, 100 - falta * 500):.0f}%'></i></div><small>{'Está justo en el mínimo' if falta < .005 else f'Tendría que subir un {falta:.0%}'}</small></div>")
    return f"<div class='pre no'><h4>Ahora no hay buen precio</h4><div class='ljs'>{lado(A, 0, mej[0])}{lado(B, 1, mej[1])}</div></div>"


def comparar_html(f, id1, id2, rA, rB):
    """Comparación rápida en barras: valoración, saque, resto, dominio (DR), últimos partidos y cara a cara."""
    import info as IN
    fa, fb = AN.ficha(id1) or {}, AN.ficha(id2) or {}
    if not fa or not fb:
        return ""
    e = html.escape
    sup = {"dura": "hard", "dura (cubierta)": "hard", "tierra": "clay", "hierba": "grass"}.get(f["sup"], f["sup"])
    k = {"clay": "tierra", "grass": "hierba"}.get(sup, "dura")
    sa, sb = IN.sr_jugador(id1, fa.get("sexo"), sup) or {}, IN.sr_jugador(id2, fb.get("sexo"), sup) or {}
    dr = lambda r_, c: ((r_ or {}).get("dr") or {}).get(c)
    n1 = lambda x: f"{x:.0f}%"
    n2 = lambda x: f"{x:.2f}".replace(".", ",")
    va, vb = fa.get(f"val_{k}") or fa.get("val"), fb.get(f"val_{k}") or fb.get("val")
    sq = lambda d, c: d.get(c)
    M = [(f"Nivel en {k}", va, vb, str, None), ("Puntos ganados al saque", sq(sa, 'saque_' + k), sq(sb, 'saque_' + k), n1, (45, 75)),
         ("Puntos ganados al resto", sq(sa, 'resto_' + k), sq(sb, 'resto_' + k), n1, (22, 52)),
         ("Dominio esta semana", dr(rA, "semana"), dr(rB, "semana"), n2, (.5, 1.7)), ("Dominio en la temporada", dr(rA, "temporada"), dr(rB, "temporada"), n2, (.7, 1.5))]
    out = []
    for t, a, b, fm, esc in M:
        if a is None or b is None:
            continue
        lo, hi = esc or (min(a, b) - 220, max(a, b) + 60)
        w = lambda v: max(4, min(100, 100 * (v - lo) / (hi - lo)))
        igual = fm(a) == fm(b)
        out.append(f"<div class='cq'><b class='{'m' if a > b and not igual else ''}'>{fm(a)}</b><span>{t}</span><b class='{'m' if b > a and not igual else ''}'>{fm(b)}</b>"
                   f"<div class='bb'><i class='{'m' if a > b and not igual else ''}'><u style='width:{w(a):.0f}%'></u></i><i class='{'m' if b > a and not igual else ''}'><u style='width:{w(b):.0f}%'></u></i></div></div>")
    def bolas(fi, inv):
        u = sorted([x for x in fi.get("partidos", []) + fi.get("itf", []) if x[12] != "walkover"], key=lambda x: x[0], reverse=True)[:6]
        u = u if inv else u[::-1]
        return "".join(f"<em class='{'g' if x[10] else 'p'}' title='{e(x[0])} {e(x[7] or '')} {e(x[11] or '')}'>{'G' if x[10] else 'P'}</em>" for x in u)
    out.append(f"<div class='cq bo'><div>{bolas(fa, False)}</div><span>Últimos 6</span><div>{bolas(fb, True)}</div></div>")
    h = [x for x in fa.get("partidos", []) if x[6] == id2]
    if h:
        g = sum(x[10] for x in h)
        out.append(f"<div class='cq'><b class='{'m' if g > len(h) - g else ''}'>{g}</b><span>Cara a cara</span><b class='{'m' if g < len(h) - g else ''}'>{len(h) - g}</b></div>")
    return f"<div class='cj2'><h4>Frente a frente</h4><div class='ley2'><b>{e(f['A']['nombre'])}</b><b>{e(f['B']['nombre'])}</b></div><div class='cqs'>{''.join(out)}</div><p class='nu'><button type='button' class='gl' data-g='dominio'>Dominio</button>: por encima de 1 gana más puntos de los que cede.</p></div>"


def historial_html(f, id1, id2):
    """Últimos partidos de cada jugador y el cara a cara, con enlaces a las fichas para ir navegando."""
    e = html.escape
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    def drh(x):
        st = x[16] if len(x) > 16 else None
        if not st or st[0] is None or st[1] is None or st[0] >= 100:
            return "–"
        d = st[1] / (100 - st[0])
        return f"<b class='{'neg' if d < 1 else 'pos' if d > 1.3 else ''}'>{d:.2f}</b>".replace(".", ",")

    def bloque(nombre, jid):
        fi = AN.ficha(jid)
        if not fi:
            return ""
        filas = []
        todos = sorted(fi["partidos"] + fi.get("itf", []), key=lambda x: x[0], reverse=True)
        for x in todos[:12]:
            es_itf = str(x[2]).startswith("itf")
            sets = " ".join(f"<b class='{'sw' if int(a) > int(b) else 'sl'}'>{a}-{b}{f'<sup>{t}</sup>' if t else ''}</b>"
                            for a, b, t in re.findall(r"(\d+)-(\d+)(?:\((\d+)\))?", x[11] or ""))
            if x[12] == "retirada":
                sets += f" <small class='ret'>{'se retiró' if not x[10] else 'se retiró el rival'}</small>"
            rd = RONDA.get(x[5] or "", x[5] or "")
            filas.append(f"<tr><td><span class='rs {'g' if x[10] else 'p'}'>{'G' if x[10] else 'P'}</span></td>"
                         f"<td>{e(x[7] or '') if es_itf else f'<a href={chr(39)}jugadores.html#{e(x[6] or chr(32))}{chr(39)}>{e(x[7] or chr(32))}</a>'}<br><small>{e(x[0][8:10])}/{e(x[0][5:7])} · {e(x[1])}{(' · ' + e(rd)) if rd else ''}{' · <b class=itf>ITF</b>' if es_itf else ''}</small></td>"
                         + (f"<td>{sets or e(x[12] or '')}</td>" if es_itf else f"<td><a class='vp' href='partido.html#{e(jid)}|{e(x[0])}|{e(x[6] or '')}'>{sets or e(x[12] or '')}<i>ver partido ›</i></a></td>") + f"<td>{drh(x)}</td><td>{nf(x[18]) if len(x) > 18 and x[18] else '–'}</td></tr>")
        return (f"<h5><a href='jugadores.html#{e(jid)}'>{e(nombre)}</a> · últimos partidos</h5><div class='tw'><table class='hi'>"
                f"<tr><th></th><th>Rival</th><th>Resultado</th><th>DR</th><th>Cuota</th></tr>{''.join(filas)}</table></div>")
    fa = AN.ficha(id1)
    h2 = [x for x in (fa or {}).get("partidos", []) if x[6] == id2]
    cara = ""
    if h2:
        cara = ("<h5>Cara a cara</h5><div class='tw'><table class='hi'>" + "".join(
            f"<tr><td><span class='rs {'g' if x[10] else 'p'}'>{'G' if x[10] else 'P'}</span></td><td>{e(f['A']['nombre'])}<br><small>{e(x[0])} · {e(x[1])}</small></td>"
            f"<td><a class='vp' href='partido.html#{e(id1)}|{e(x[0])}|{e(id2)}'>{' '.join(e(s) for s in (x[11] or '').split())}<i>ver partido ›</i></a></td></tr>" for x in h2) + "</table></div>")
    pie = "<div class='nu'>Toca un resultado para ver cómo fue el partido, o un rival para abrir su ficha.</div></div>"
    quita = lambda x: re.sub(r"^<h5>.*?</h5>", "", x, flags=re.S)
    caj = lambda x: "<div class='hist'>" + quita(x) + pie if x else ""
    g = sum(1 for x in h2 if x[10])
    def bolas(jid):
        fi = AN.ficha(jid) or {}
        u = sorted([x for x in fi.get("partidos", []) + fi.get("itf", []) if x[12] != "walkover"], key=lambda x: x[0], reverse=True)[:10]
        return "<span class='blk'>" + "".join(f"<em class='{'g' if x[10] else 'p'}'>{'G' if x[10] else 'P'}</em>" for x in u) + "</span>" if u else ""
    return {"cara": caj(cara), "cara_r": (f"{g}-{len(h2) - g}" if h2 else ""), "a": caj(bloque(f["A"]["nombre"], id1)), "b": caj(bloque(f["B"]["nombre"], id2)),
            "a_r": bolas(id1), "b_r": bolas(id2)}


def justas(mk):
    """Probabilidad justa (media sin margen de todas las casas) de cada mercado, desde el lado del jugador A / del 'más'."""
    def nv(casas):
        v = [(1 / x[0]) / (1 / x[0] + 1 / x[1]) for x in (casas or {}).values() if x and x[0] and x[1]]
        return round(sum(v) / len(v), 4) if v else None
    pin = lambda x: round((1 / x[0]) / (1 / x[0] + 1 / x[1]), 4) if x and x[0] and x[1] else None
    return {"g": mk.get("justa"), "s1": pin(mk.get("pin_s1")) or nv(mk.get("set1")), "s25": nv(mk.get("sets25")),
            "hcp": pin(mk.get("pin_hcp")) or nv(mk.get("hcp_c")), "tot": pin(mk.get("pin_tot")) or nv(mk.get("total_c"))}


TABS = (("r", "resumen", "Resumen", " class='on'"), ("a", "cuota", "Cuotas", ""), ("j", "jugador", "Jugadores", ""), ("h", "bola", "Partidos", ""), ("c", "sitio", "Contexto", ""))


def boton_juego(f, mk, an, id1, id2, sg=None):
    """Enlace a Mis apuestas con los datos del partido ya rellenos (cuotas de tus casas en cada mercado)."""
    import base64
    mis = lambda d: {MIS_CASAS[k]: v for k, v in (d or {}).items() if k in MIS_CASAS}
    ini = f["r"].get("startTime") or ""
    datos = {"mid": f["r"].get("matchId"), "ini": ini, "hora": f["hora"], "t": f["torneo"], "c": f["circ"],
             "s": f.get("sup_txt") or f["sup"], "a": [id1, f["A"]["nombre"]], "b": [id2, f["B"]["nombre"]],
             "pj": round(an["final"], 4) if an else None, "gan": mis(mk.get("casas")), "s1": mis(mk.get("set1")),
             "s25": mis(mk.get("sets25")), "hcp": mk.get("hcp"), "tot": mk.get("total"), "ap": mk.get("apertura"),
             "hcpc": mis(mk.get("hcp_c")), "totc": mis(mk.get("total_c")), "jq": justas(mk),
             "sg": {"l": sg["lado"], "x": round(sg["extra"], 4), "m": " · ".join(re.sub(r"<[^>]+>", "", m) for m in sg["motivos"])} if sg else None}
    cod = base64.urlsafe_b64encode(json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode()).decode().rstrip("=")
    v = datetime.now(MADRID).strftime("%Y%m%d%H%M")  # evita que el móvil enseñe una versión vieja de Mis apuestas
    return f"<a class='bt sec jg' href='apuestas.html?v={v}#add={cod}'>Apuntar otro mercado (sets, juegos…)</a>"


def clave_torneo(torneo, tour):
    return re.sub(r"[^a-z0-9]+", "-", f"{torneo} {tour}".lower()).strip("-")


def escribir_torneos(filas):
    """docs/datos/torneos.json: cada torneo de la chuleta con sus resultados de estos días y lo que queda por jugar."""
    hoy = datetime.now(MADRID).date()
    desde = (hoy - timedelta(days=16)).isoformat()
    T = {}
    for f in filas:
        r = f["r"]
        k = clave_torneo(f["torneo"], r.get("tour"))
        t = T.setdefault(k, {"nombre": f["torneo"], "tour": r.get("tour"), "circ": f["circ"], "sup": f.get("sup_txt") or f["sup"],
                             "pais": r.get("tournamentCountry") or "", "vel": f.get("vel"), "j": {}, "hechos": [], "prox": [], "_mid": set()})
        p1, p2 = r.get("player1") or {}, r.get("player2") or {}
        t["prox"].append({"mid": r.get("matchId"), "ini": r.get("startTime"), "fase": "previa" if "qualif" in (r.get("tournamentStage") or "").lower() else "cuadro",
                          "a": [p1.get("playerId"), f["A"]["nombre"], p1.get("country")], "b": [p2.get("playerId"), f["B"]["nombre"], p2.get("country")],
                          "q": (f.get("mk") or {}).get("justa"),
                          "sg": [f["_sg"]["lado"], f["_sg"]["cuota"], f["_sg"]["casa"], f["_sg"]["minima"]] if f.get("_sg") else None})
        k_ = {"tierra": "tierra", "hierba": "hierba"}.get(f["sup"], "dura")
        for pj in (p1, p2):
            jid = pj.get("playerId")
            if jid and jid not in t["j"]:
                fi = AN.ficha(jid) or {}
                sc, n = AN.forma_num(rendimiento(jid))
                t["j"][jid] = [pj.get("rank") or fi.get("ranking"), fi.get(f"val_{k_}") or fi.get("val"), AN.etiqueta_forma(sc, n) if n else ""]
    meses = sorted({hoy.strftime("%Y-%m"), (hoy - timedelta(days=20)).strftime("%Y-%m")})
    por = {(t["nombre"], t["tour"]): t for t in T.values()}
    for m in meses:
        ruta = RAIZ / "datos" / "partidos" / f"{m}.csv"
        if not ruta.exists():
            continue
        for x in csv.DictReader(open(ruta, encoding="utf-8")):
            t = por.get((x["torneo"], x["tour"]))
            if not t or x["fecha"] < desde or x["match_id"] in t["_mid"]:
                continue
            t["_mid"].add(x["match_id"])
            c1, c2 = x["cuota_cierre_ganador"], x["cuota_cierre_perdedor"]
            q = None
            if c1 and c2:
                q = round((1 / float(c1)) / (1 / float(c1) + 1 / float(c2)), 3)
            t["hechos"].append({"f": x["fecha"], "r": x["ronda"], "g": [x["ganador_id"], x["ganador"], x["ganador_pais"]],
                                "p": [x["perdedor_id"], x["perdedor"], x["perdedor_pais"]], "res": x["resultado"], "e": x["estado"],
                                "min": int(float(x["minutos"])) if x["minutos"] else None, "q": q})
    for t in T.values():
        hechos_ids = t.pop("_mid")
        t["prox"] = [p for p in t["prox"] if p["mid"] not in hechos_ids]
        # si un torneo con el mismo nombre se jugó hace más de una semana (otra edición), quedarse con lo reciente
        if t["hechos"]:
            fechas = sorted({h["f"] for h in t["hechos"]})
            corte = fechas[-1]
            for a, b in zip(fechas[::-1][1:], fechas[::-1]):
                if (date.fromisoformat(b) - date.fromisoformat(a)).days > 3:
                    break
                corte = a
            t["hechos"] = [h for h in t["hechos"] if h["f"] >= corte]
    (RAIZ / "docs" / "datos").mkdir(parents=True, exist_ok=True)
    (RAIZ / "docs" / "datos" / "torneos.json").write_text(json.dumps(T, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Torneos: {len(T)}")


def escribir_cierres():
    """docs/datos/cierres.json: resultado y cuotas medias de cierre de los últimos 60 días, para Mis apuestas."""
    import gzip
    desde = (datetime.now(MADRID) - timedelta(days=60)).strftime("%Y-%m-%d")
    out = {}
    for fn in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        if fn.stem < desde[:7]:
            continue
        for r in csv.DictReader(open(fn, encoding="utf-8")):
            if r["fecha"] < desde:
                continue
            fl = lambda x: float(x) if x not in ("", None) else None
            out[r["match_id"]] = {"g": r["ganador_id"], "p": r["perdedor_id"], "e": r["estado"], "r": r["resultado"],
                                  "c": [fl(r["cuota_cierre_ganador"]), fl(r["cuota_cierre_perdedor"])]}
    for fn in sorted((RAIZ / "datos" / "cuotas").glob("*_GB.csv.gz")):
        if fn.name[:7] < desde[:7]:
            continue
        with gzip.open(fn, "rt", encoding="utf-8") as fh:
            for x in csv.DictReader(fh):
                m = out.get(x["match_id"])
                if not m or not x["media_cierre"]:
                    continue
                o = float(x["media_cierre"])
                if x["mercado"] == "HOME_AWAY" and x["ambito"] == "FIRST_SET":
                    jid = m["g"] if x["seleccion"] == x["ganador"] else m["p"]
                    m.setdefault("s1", {})[jid] = o
                elif x["mercado"] == "OVER_UNDER" and x["ambito"] == "FULL_TIME" and x["tipo_linea"] == "SETS" and x["linea"] == "2.5":
                    m.setdefault("s25", {})[x["seleccion"]] = o
                elif x["ambito"] == "FULL_TIME" and x["tipo_linea"] == "GAMES" and x["linea"]:
                    ln = float(x["linea"])
                    if x["mercado"] == "ASIAN_HANDICAP" and x["seleccion"] in ("player1", "player2"):
                        h = m.setdefault("h", {"p1": m["g"] if x["ganador"] == "player1" else m["p"], "l": {}})
                        clave = f"{ln:g}" if x["seleccion"] == "player1" else f"{-ln:g}"  # línea vista desde player1
                        h["l"].setdefault(clave, [None, None])[0 if x["seleccion"] == "player1" else 1] = o
                    elif x["mercado"] == "OVER_UNDER" and x["seleccion"] in ("over", "under"):
                        m.setdefault("t", {}).setdefault(f"{ln:g}", [None, None])[0 if x["seleccion"] == "over" else 1] = o
    d = RAIZ / "docs" / "datos"
    d.mkdir(parents=True, exist_ok=True)
    (d / "cierres.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Cierres para Mis apuestas: {len(out)} partidos")


def lectura_html(an, rA, rB, rf, mk, vel, sup, frase_yield=""):
    try:
        ps = AN.lectura(an, rA, rB, rf, mk, vel, sup)
    except Exception as ex:
        return ""
    if not ps:
        return ""
    if frase_yield:
        ps.append(("Rentabilidad", frase_yield))

    filas = "".join(f"<dt>{html.escape(t)}</dt><dd>{html.escape(x)}</dd>" for t, x in ps)
    return f"<div class='lec'><h4>Lectura del partido</h4><dl>{filas}</dl></div>"


def texto_analisis(an):
    if not an:
        return ""
    e = html.escape
    A, B = an["A"]["nombre"], an["B"]["nombre"]
    fmt = lambda p: f"{p:.0%}"
    cj = lambda p: f"{1 / p:.2f}".replace(".", ",")
    aj = "".join(f"<li>{x:+.1f} pts para {e(A)}: {e(t)}</li>" for x, t in an["ajustes"]) or "<li>sin ajustes</li>"
    rango = f" · Juegos: {an['rango'][0]}-{an['rango'][2]} (mediana {an['rango'][1]})" if an["rango"] and None not in an["rango"] else ""
    estrellas = "★" * an["conf"] + "☆" * (5 - an["conf"])
    return (f"<details class='an'><summary><b>Análisis:</b> {e(A)} <b>{fmt(an['final'])}</b> – {e(B)} <b>{fmt(1 - an['final'])}</b> · "
            f"cuota justa {cj(an['final'])} / {cj(1 - an['final'])} · confianza {estrellas}</summary>"
            f"<div>{e(an['resumen'])}</div>"
            + (f"<div><b>Probabilidad = precio justo del mercado</b> (casas españolas, sin margen) + {PESO_FORMA:g} × el ajuste de forma. "
               f"Lo que diría solo nuestro análisis: {e(A)} {fmt(an['final_modelo'])}. En el backtest de 2026 el mercado acertó más que nuestros ajustes, "
               f"por eso los de abajo son solo información.</div>" if an.get("desde_mercado") else "<div><b>Sin cuotas del mercado todavía:</b> probabilidad de nuestro análisis (orientativa).</div>")
            + f"<div>Base (valoración en la superficie {an['A']['val_sup']} vs {an['B']['val_sup']}): {e(A)} {fmt(an['base'])} → ajuste total {an['total']:+.1f} pts{rango}</div>"
            f"<ul>{aj}</ul></details>")


def buscar(c, mercado, lado):
    for x in c["filas"]:
        if x["mercado"] == mercado and x["lado"] == lado:
            return x
    return None


def justa(x):
    return f"{x['cuota_justa']:.2f}".replace(".", ",") if x else "–"


def celda(etq, x):
    if not x:
        return f"{etq}: –"
    return f"{etq}: justa {justa(x)} · <b>mín. {cuota(x)}</b>"


def cuota(x):
    return f"{x['cuota_minima']:.2f}".replace(".", ",") if x else "–"


def circ_dia(t):
    return {"atp": "ATP", "wta": "WTA", "challenger-men": "Challenger", "challenger-women": "WTA 125"}.get(t, t or "")


def generar(filas):
    hoy = datetime.now(MADRID)
    (RAIZ / "datos" / "chuletas").mkdir(parents=True, exist_ok=True)
    (RAIZ / "docs").mkdir(exist_ok=True)
    csvf = []
    bloques = {}
    fichas, del_dia = {}, []
    for f in filas:
        c, A, B = f["c"], f["A"]["nombre"], f["B"]["nombre"]
        gA, gB = buscar(c, "Ganador", A), buscar(c, "Ganador", B)
        hj, tj = c.get("linea_justa_handicap"), c.get("linea_justa_total")
        hA = buscar(c, "Hándicap juegos", f"{A} {hj:+g}") if hj is not None else None
        hB = buscar(c, "Hándicap juegos", f"{B} {-hj:+g}") if hj is not None else None
        tm = buscar(c, "Total juegos", f"Más de {tj:g}") if tj is not None else None
        tn = buscar(c, "Total juegos", f"Menos de {tj:g}") if tj is not None else None
        pA = c.get("prob_A")
        csvf.append({"hora": f["hora"], "circuito": f["circ"], "torneo": f["torneo"], "superficie": f["sup"],
                     "jugador_A": A, "jugador_B": B, "prob_A": f"{pA:.3f}" if pA is not None else "",
                     "min_A": cuota(gA), "min_B": cuota(gB),
                     "handicap_justo_A": f"{hj:+g}" if hj is not None else "", "min_hcp_A": cuota(hA), "min_hcp_B": cuota(hB),
                     "total_justo": f"{tj:g}" if tj is not None else "", "min_mas": cuota(tm), "min_menos": cuota(tn),
                     "avisos": " | ".join(f["avisos"])})
        fase = "previa" if "qualif" in (f["r"].get("tournamentStage") or "").lower() else "cuadro"
        clave = (f["hora"][:5], f["circ"], f["torneo"], "dura (cubierta)" if f.get("sup_txt") == "cubierta" else f["sup"], f["vel"], fase,
                 f["r"].get("tournamentCountry") or "")
        bloques.setdefault(clave, []).append((f, gA, gB, hj, hA, hB, tj, tm, tn, pA))
    with open(RAIZ / "datos" / "chuletas" / f"{hoy:%Y-%m-%d}.csv", "w", newline="", encoding="utf-8") as fh:
        if csvf:
            w = csv.DictWriter(fh, fieldnames=list(csvf[0].keys())); w.writeheader(); w.writerows(csvf)
    e = html.escape
    partes = []
    puntos = []
    alertas = []
    npart = 0
    nf = lambda x: f"{x:.2f}".replace(".", ",")
    for (dia, circ, torneo, sup, vel, fase, paist), lista in sorted(bloques.items(), key=lambda kv: (kv[0][0][3:5] + kv[0][0][:2], kv[0][1], kv[0][2], kv[0][5] == "previa")):
        velt = ("pista rápida" if vel >= 1.5 else "pista lenta" if vel <= -1.5 else "velocidad media") if vel is not None else ""
        supc = "cub" if "cubierta" in sup else {"tierra": "tie", "hierba": "hie"}.get(sup, "dur")
        partes.append(f"<section class='blq' data-circ='{e(circ)}' data-dia='{e(dia)}'><a class='th' href='torneo.html#{clave_torneo(torneo, lista[0][0]['r'].get('tour'))}'><span class='fl'>{bandera(paist)}</span>"
                      f"<i class='mp {VI.sup_clase(sup)}'></i><span class='tn'><b>{e(torneo)}{' · previa' if fase == 'previa' else ''}</b><small>{e(circ)} · {e(sup)}{' · ' + velt if velt and velt != 'velocidad media' else ''}</small></span><span class='ch'>Justa</span></a>")
        for f, gA, gB, hj, hA, hB, tj, tm, tn, pA in lista:
            nA, nB = e(f["A"]["nombre"]), e(f["B"]["nombre"])
            fx = lambda v: f"{v:+g}".replace(".", ",")
            mk, rf, vm = f.get("mk") or {}, f.get("rfin"), (f["c"].get("valor_exigido") or 5) / 100
            an = f.get("an")
            id1, id2 = (f["r"].get("player1") or {}).get("playerId", ""), (f["r"].get("player2") or {}).get("playerId", "")
            rA, rB = rendimiento(id1), rendimiento(id2)
            for r_, j_ in ((rA, id1), (rB, id2)):
                it_ = itf_de(j_, f)
                if r_ is not None and it_ and it_["n"]:
                    r_["itf_n"] = it_["n"]
            try:
                pis = pistas_partido(f, mk, rA, rB, id1, id2)
            except Exception as ex:
                print("Aviso pistas:", ex)
                pis = []
            try:
                try:
                    ip = info_probada(f, id1, id2)
                except Exception as ex:
                    print("Aviso info probada:", ex)
                    ip = []
                for lado_i, clave, txt, _ in ip:
                    nom = (f["A"]["nombre"], f["B"]["nombre"])[lado_i]
                    pis.append(("🤝" if clave == "rivales" else "⚠️", f"<b>{html.escape(nom)}</b>: {html.escape(txt)}", clave))
                sg = senal_partido(f, mk, rA, rB, ip)
            except Exception as ex:
                print("Aviso señal:", ex)
                sg = None
            minq = lambda o1, o2: nf(1.02 / ((1 / o1) / (1 / o1 + 1 / o2)))  # igual que la tabla de mercados: 2% sobre el precio justo
            # ---- Resumen (lo clave) ----
            alerta = any("MTO" in x or "retir" in x or "walkover" in x for x in f["avisos"]) or bool((rA or {}).get("mto")) or bool((rB or {}).get("mto"))
            disc_t = mk.get("total") and tj is not None and abs(tj - mk["total"][0]) >= 1.5
            disc_h = mk.get("hcp") and hj is not None and abs(hj - mk["hcp"][0]) >= 1.5
            iconos = (" 🚩" if alerta else "") + (" ⚠️" if (disc_t or disc_h) else "")
            conf = ("★" * an["conf"] + "☆" * (5 - an["conf"])) if an else ""
            prob = f"{pA * 100:.0f}%" if pA is not None else "–"
            r_gan = (f"{nf(1.02 / mk['justa'])} / {nf(1.02 / (1 - mk['justa']))}" if mk.get("justa") else f"{cuota(gA)} / {cuota(gB)}*")
            if mk.get("total"):
                L, o1, o2, _ = mk["total"]
                l_tot, r_tot = f"Total {f'{L:g}'.replace('.', ',')}", f"{minq(o1, o2)} / {minq(o2, o1)}"
            elif tj is not None:
                l_tot, r_tot = f"Total {f'{tj:g}'.replace('.', ',')}*", f"{cuota(tm)} / {cuota(tn)}"
            else:
                l_tot, r_tot = "Total", "–"
            if mk.get("hcp"):
                L, o1, o2, _ = mk["hcp"]
                l_hcp, r_hcp = f"Hcp. {fx(L)}", f"{minq(o1, o2)} / {minq(o2, o1)}"
            elif hj is not None:
                l_hcp, r_hcp = f"Hcp. {fx(hj)}*", f"{cuota(hA)} / {cuota(hB)}"
            else:
                l_hcp, r_hcp = "Hcp.", "–"
            # ---- Detalle (dentro del partido) ----
            def mcelda(etq, o1, o2, p_mod):
                q = (1 / o1) / (1 / o1 + 1 / o2)
                pm = "" if p_mod is None else f" · modelo {p_mod:.0%}"
                return f"{etq}: media {nf(o1)} · justa {nf(1 / q)} · <b>mín. {nf((1 + vm) / q)}</b>{pm}"
            det = []
            det.append("<div class='cj'><h4>Ganador</h4>" + celda(nA, gA) + "<br>" + celda(nB, gB)
                       + (f"<div class='mk'>Mercado: {nA} {nf(mk['ganador'][0])} / {nB} {nf(mk['ganador'][1])} "
                          f"(sin margen {((1 / mk['ganador'][0]) / (1 / mk['ganador'][0] + 1 / mk['ganador'][1])):.0%})</div>" if mk.get("ganador") else "")
                       + f"<div class='nu'>valor exigido {f['c'].get('valor_exigido', '')}%</div></div>")
            hcp = "<div class='cj'><h4>Hándicap de juegos</h4>"
            if mk.get("hcp") and rf:
                L, o1, o2, n = mk["hcp"]
                pa = sum(v for k, v in rf["diff"].items() if k + L > 0); pb = sum(v for k, v in rf["diff"].items() if -(k + L) > 0)
                hcp += (f"<div class='mk'><b>Mercado</b> ({n} casas, {e(mk.get('hora', ''))}){' ⚠️' if disc_h else ''}<br>"
                        + mcelda(f"{nA} {fx(L)}", o1, o2, pa) + "<br>" + mcelda(f"{nB} {fx(-L)}", o2, o1, pb) + "</div>")
            if hj is not None:
                hcp += "<div class='nu'>Nuestra línea:<br>" + celda(f"{nA} {fx(hj)}", hA) + "<br>" + celda(f"{nB} {fx(-hj)}", hB) + "</div>"
            det.append(hcp + "</div>")
            tot = "<div class='cj'><h4>Total de juegos</h4>"
            if mk.get("total") and rf:
                L, o1, o2, n = mk["total"]
                po = sum(v for k, v in rf["tot"].items() if k > L); pu = sum(v for k, v in rf["tot"].items() if k < L)
                lt = f"{L:g}".replace(".", ",")
                tot += (f"<div class='mk'><b>Mercado</b> ({n} casas, {e(mk.get('hora', ''))}){' ⚠️' if disc_t else ''}<br>"
                        + mcelda(f"Más de {lt}", o1, o2, po) + "<br>" + mcelda(f"Menos de {lt}", o2, o1, pu) + "</div>")
            if tj is not None:
                tot += ("<div class='nu'>Nuestra línea:<br>" + celda(f"Más de {tj:g}".replace(".", ","), tm) + "<br>"
                        + celda(f"Menos de {tj:g}".replace(".", ","), tn) + "</div>")
            det.append(tot + "</div>")
            enlace = (f"<a class='bt sec' href='jugadores.html#{e(id1)},{e(id2)}|{quote(f.get('sup_txt') or f['sup'])}|{quote(f['torneo'])}|"
                      f"{'' if f['vel'] is None else f['vel']}|{quote(f['circ'])}'>Ver fichas y comparar</a>")
            try:
                bj = boton_juego(f, mk, an, id1, id2, sg)
            except Exception as ex:
                print("Aviso botón juego:", ex)
                bj = ""
            avisos = "".join(f"<div class='av'>⚠ {e(a)}</div>" for a in f["avisos"])
            texto = e(" ".join([f["A"]["nombre"], f["B"]["nombre"], f["torneo"], f["circ"]]).lower())
            try:
                ytabla, yfrase = bloque_yield(an, mk, hj, tj)
            except Exception:
                ytabla, yfrase = "", ""
            npart += 1
            pid = f"m{f['r']['matchId']}" if f["r"].get("matchId") else f"p{npart}"
            try:
                visual, pts = cabecera_visual(f["A"]["nombre"], f["B"]["nombre"], id1, id2, pA, mk, rA, rB)
                semana = semana_html(f["A"]["nombre"], rA, f["B"]["nombre"], rB)
            except Exception as ex:
                print("Aviso cabecera visual:", ex)
                visual, pts, semana = {}, [], ""
            alr = ""
            try:
                ctx = contexto_html(f, id1, id2)
            except Exception as ex:
                print("Aviso contexto:", ex)
                ctx = {}
            try:
                tmerc = tabla_mercados(f["A"]["nombre"], f["B"]["nombre"], mk)
            except Exception as ex:
                print("Aviso tabla mercados:", ex)
                tmerc = ""
            try:
                al = estrategias_partido(f, mk, pts, id1, id2)
            except Exception as ex:
                print("Aviso estrategias:", ex)
                al = []
            alertas.extend(al)
            if al:
                alr = alertas_html(al)
            for pt in pts:
                puntos.append(dict(pt, pid=pid, circ=f["circ"], dia=dia, t=texto, mid=f["r"].get("matchId"), inicio=f["r"].get("startTime"),
                                   jid=id1 if pt["lado"] == 0 else id2, rival=f["B"]["nombre"] if pt["lado"] == 0 else f["A"]["nombre"],
                                   torneo=f["torneo"]))
            vchip = "".join(f"<i class='vd' style='background:{pt['col']}' title='{e(pt['cat'])}'></i>" for pt in pts)
            if al:
                vchip += " 🔔"
            def fila_j(nombre, lado, r_):
                sc, n_ = AN.forma_num(r_)
                ic = "🎾" if (r_ or {}).get("itf_n") else AN.etiqueta_forma(sc, n_).split()[0] if n_ else ""
                pr = "" if pA is None else f"{(pA if lado == 0 else 1 - pA) * 100:.0f}%"
                qj = mk.get("justa")
                pj_ = (qj if lado == 0 else 1 - qj) if qj is not None else ((pA if lado == 0 else 1 - pA) if pA is not None else None)
                sub, cls = ("" if qj is not None else "sin cuotas aún"), ""
                g_, a_ = mk.get("ganador"), mk.get("apertura")
                if g_ and g_[0] and g_[1] and a_ and all(a_):
                    mv = (PV.sin_margen(g_[0], g_[1]) - PV.sin_margen(a_[0], a_[1])) * 100 * (1 if lado == 0 else -1)
                    if abs(mv) >= 2:
                        sub, cls = (f"▼ {mv:.0f} pts", "dn") if mv > 0 else (f"▲ {-mv:.0f} pts", "up")
                if pj_:
                    od = f"<span class='od {'vj' if qj is not None else 'vn'}'><b>{nf(1 / pj_)}</b><i class='{cls}'>{sub}</i></span>"
                else:
                    od = "<span class='od vn'><b>–</b><i>sin datos</i></span>"
                paisj = ((f["r"].get("player1") if lado == 0 else f["r"].get("player2")) or {}).get("country")
                import perfil as PF_
                zu = "<i class='zu' title='zurdo'>zurdo</i>" if PF_.manos().get(id1 if lado == 0 else id2) == "L" else ""
                ic = ic if ic in ("🔥", "🥶") else ""
                tit = {"🔥": "en gran momento", "🥶": "en mal momento"}.get(ic, "")
                rkj = ((f["r"].get("player1") if lado == 0 else f["r"].get("player2")) or {}).get("rank")
                return (f"<span class='pl'>{ava(nombre, paisj, id1 if lado == 0 else id2, '', rkj)}<span class='nm'>{e(nombre)}{f'<i title={chr(39)}{tit}{chr(39)}>{ic}</i>' if ic else ''}</span>"
                        f"<span class='pr'>{pr}</span>{od}</span>")
            f["_sg"] = sg
            marcas = (f"<span class='tip'>{VI.ico('cuota')}<span>{e(sg['nombre'])} a <b>{nf(sg['cuota'])}</b> en {e(sg['casa'])}, mínimo {nf(sg['minima'])}</span></span>" if sg else "")
            try:
                jgh = jugadores_html(f, id1, id2)
            except Exception as ex:
                print("Aviso jugadores:", ex)
                jgh = {}
            try:
                cabp = cabecera_partido(f, id1, id2, rA, rB, mk, pA)
            except Exception as ex:
                print("Aviso cabecera partido:", ex)
                cabp = ""
            try:
                import info as IN
                fx = AN.ficha(id1) or AN.ficha(id2) or {}
                sexo_ = fx.get("sexo") or ("mujeres" if f["r"].get("tour") in ("wta", "challenger-women", "wta-125") else "hombres")
                sup_ = {"dura": "hard", "dura (cubierta)": "hard", "tierra": "clay", "hierba": "grass"}.get(f["sup"], f["sup"])
                pr_ = IN.proyeccion(IN.sr_jugador(id1, sexo_, sup_), IN.sr_jugador(id2, sexo_, sup_), sup_, f.get("vel"))
                VIVO.append({"mid": f["r"].get("matchId"), "ini": f["r"].get("startTime") or "", "a": f["A"]["nombre"], "b": f["B"]["nombre"],
                             "t": f["torneo"], "c": f["circ"], "q": round(mk["justa"], 4) if mk.get("justa") is not None else (round(pA, 4) if pA else None),
                             "pa": round(pr_["pa"], 4) if pr_ else None, "pb": round(pr_["pb"], 4) if pr_ else None, "sx": sexo_})
            except Exception as ex:
                print("Aviso directo:", ex)
            if sg and f["r"].get("startTime"):
                SENALES.append({"mid": f["r"].get("matchId"), "jid": id1 if sg["lado"] == 0 else id2, "inicio": f["r"]["startTime"],
                                "jugador": sg["nombre"], "rival": f["B"]["nombre"] if sg["lado"] == 0 else f["A"]["nombre"],
                                "circ": f["circ"], "torneo": f["torneo"], "casa": sg["casa"], "cuota": sg["cuota"], "p": sg["p"],
                                "pmod": sg["pmod"], "ev": sg["ev"], "foto": ((mk.get("hist") or [[mk.get("hora") or ""]])[-1][0] or "")[-5:],
                                "motivos": " · ".join(re.sub(r"<[^>]+>", "", m) for m in sg["motivos"])})
            try:
                aviso_seguidos(f, mk, id1, id2, fase)
            except Exception as ex:
                print("Aviso seguidos:", ex)
            try:
                anal = analisis_html(f, id1, id2, mk, (f["r"].get("player1") or {}).get("rank") or f["r"].get("player1Rank"),
                                     (f["r"].get("player2") or {}).get("rank") or f["r"].get("player2Rank"))
            except Exception as ex:
                print("Aviso análisis:", ex)
                anal = {}
            try:
                dire = directo_html(f, mk, pA)
            except Exception as ex:
                print("Aviso directo:", ex)
                dire = ""
            try:
                hist = historial_html(f, id1, id2)
            except Exception as ex:
                print("Aviso historial:", ex)
                hist = {}
            try:
                comparar = comparar_html(f, id1, id2, rA, rB)
            except Exception as ex:
                print("Aviso comparar:", ex)
                comparar = ""
            try:
                ver = veredicto(f, mk, pts, rA, rB, id1, id2)
            except Exception as ex:
                print("Aviso veredicto:", ex)
                ver = []
            try:
                rps = repaso_html(f, mk, sg, rA, rB, id1, id2)
            except Exception as ex:
                print("Aviso repaso:", ex)
                rps = ""
            try:
                top = para_mirar(f, mk, sg, rA, rB, id1, id2)
            except Exception as ex:
                print("Aviso para mirar:", ex)
                top = ""
            ntj = "<div class='ntj' data-j='" + e(json.dumps([[id1, f["A"]["nombre"]], [id2, f["B"]["nombre"]]], ensure_ascii=False), quote=True) + "'></div>" if id1 and id2 else ""
            nA_, nB_ = e(f["A"]["nombre"]), e(f["B"]["nombre"])
            X, ph = VI.fila, lambda k: anal.get(k, ("", ""))
            ruta = recorrido_html(f, mk)
            ru = f.get("_ruta")
            qh = mk.get("justa") if mk.get("justa") is not None else pA
            pct = ("", "") if qh is None else (f"{qh * 100:.0f}", f"{100 - qh * 100:.0f}")
            cas = casas_html(f, mk)
            mj = [max(((v[l], MIS_CASAS[k]) for k, v in (mk.get("casas") or {}).items() if k in MIS_CASAS and v and v[0] and v[1]), default=None) for l in (0, 1)]
            pn_a = (X("mov", "cuota", "Adónde va la cuota", f"{ru[0]}: {' → '.join(x for x in ru[1:] if x)}" if ru else "", ruta + visual.get("mov", ""), True)
                    + X("casas", "casas", "Qué paga cada casa", f"Mejor: {nf(mj[0][0])} en {mj[0][1]} y {nf(mj[1][0])} en {mj[1][1]}" if all(mj) else "", cas + pinnacle_html(f, mk) if cas else "", True)
                    + X("merc", "lista", "Todos los mercados", "Ganador, sets, hándicap y juegos", tmerc)
                    + X("dir", "vivo", "Cuota justa en directo", "Según quién gane el primer set", dire)) or "<p class='vacio'>Aún no hay cuotas de las casas para este partido. Llegan con la foto de las 14:17.</p>"
            pn_j = (enlaces_jugadores(f, id1, id2) + X("perf", "perfil", "Cómo juega cada uno", *ph("perf"), True) + X("choque", "comun", "Saque contra resto", *ph("choque")) + X("rasgos", "lista", "Rasgo a rasgo", *ph("rasgos"))
                    + X("supf", "sitio", "Superficies y últimos meses", *ph("supf")) + X("simil", "cara", "Contra rivales parecidos al de hoy", *ph("simil")) + X("cal", "subida", "Contra quién han ganado", *ph("cal"))
                    + X("exp", "diana", "Rinden más o menos de lo esperado", jgh.get("exp_r"), jgh.get("exp", "")) + X("pre", "presion", "Bajo presión", jgh.get("pre_r"), jgh.get("pre", ""))
                    + X("sets", "sets", "Tie-breaks y sets decisivos", ctx.get("sets_r"), ctx.get("sets", "")))
            forma = (f"{visual.get('caja', '')}{avisos}<div class='fds'>{forma_detalle(f['A']['nombre'], rA)}{forma_detalle(f['B']['nombre'], rB)}</div>"
                     "<div class='nu'><button type='button' class='gl' data-g='dominio'>Dominio</button> = puntos ganados al resto ÷ puntos perdidos al saque. Más de 1 = ganó más puntos de los que cedió; "
                     "por encima de 1,3, dominio claro. En cada partido: saque y resto frente a su nivel habitual (entre paréntesis, la diferencia), y lo que hizo mejor 🟢 y peor 🔴.</div>")
            pn_h = (X("cara", "cara", "Cara a cara", f"{hist.get('cara_r')} para {nA_}" if hist.get("cara_r") and int(hist["cara_r"].split("-")[0]) >= int(hist["cara_r"].split("-")[1]) else f"{'-'.join(reversed(hist.get('cara_r', '').split('-')))} para {nB_}", hist.get("cara", ""), True)
                    + X("ua", "bola", nA_, hist.get("a_r"), hist.get("a", ""), True) + X("ub", "bola", nB_, hist.get("b_r"), hist.get("b", ""))
                    + X("rc", "comun", "Rivales en común", *ph("rc")) + X("sem", "semana", "Cómo jugaron esta semana", visual.get("forma", ""), forma)) or "<p class='vacio'>No hay partidos en nuestros datos.</p>"
            pn_c = (X("proy", "sets", "Cómo puede ir el partido", *ph("proy"), True) + X("lug", "sitio", "Sitio, tiempo y viaje", ", ".join(x for x in (f.get("_ciudad"), f.get("_tiempo")) if x), ctx.get("sitio", ""), True)
                    + X("can", "pila", "Cansancio", *ph("can")) + X("mot", "meta", "Lo que se juegan", *ph("mot")) + X("sede", "sitio", "En este torneo y en esta pista", *ph("sede"))
                    + X("lec", "libro", "Lectura del partido", "Todo lo anterior, en frases", lectura_html(an, rA, rB, f.get("rfin"), mk, f["vel"], f.get("sup_txt") or f["sup"], yfrase))
                    + X("yi", "diana", "Rentabilidad de cada jugador", "Qué habría pasado apostando siempre por él", ytabla)
                    + X("mod", "calc", "Nuestro modelo, paso a paso", "Cálculos completos", f"{texto_analisis(an)}<div class='cjs'>{''.join(det)}</div>{texto_rend(f['A']['nombre'], rA)}{texto_rend(f['B']['nombre'], rB)}"))
            T_ = VI.acceso
            pr_c, cn = ph("proy")[0], ph("can")[0]
            accesos = (T_("a", "mov", "cuota", "Cuota", f"{ru[2]} → {ru[3]}" if ru and ru[3] else ru[2] if ru else "", ru[0] if ru else "")
                       + (T_("h", "cara", "cara", "Cara a cara", hist["cara_r"], f"para {nA_}" if int(hist["cara_r"].split("-")[0]) > int(hist["cara_r"].split("-")[1]) else "") if hist.get("cara_r") else T_("h", "ua", "bola", "Partidos", "Últimos 12", "no se han enfrentado"))
                       + T_("c", "proy", "sets", "Duración", pr_c.split(",")[0] + "" if pr_c.count(",") < 2 else pr_c.split(", ")[0], pr_c.split(", ")[-1] if pr_c else "")
                       + T_("c", "can", "pila", "Cansancio", cn.replace(" sobre 100", ""), "sobre 100")
                       + T_("j", "perf", "perfil", "Estilo", *((lambda a, b: (a or b, f"contra {b[0].lower() + b[1:]}" if a and b else "el otro, sin datos"))(*anal["_tipos"]) if anal.get("_tipos") else ("", "")))
                       + T_("c", "lug", "sitio", "Pista", f.get("_ciudad", ""), f.get("_tiempo", "") or e(sup)))
            accesos = f"<div class='acs'>{accesos}</div>" if accesos else ""
            hay_valor = any(pt.get("x", -1) >= 0.02 and pt.get("casa") not in (None, "media") for pt in pts)
            hay_valor = hay_valor or "class='vb'" in tmerc
            partes.append(
                f"<details class='pm' id='{pid}' data-top='{e(top)}' data-t='{texto}' data-v='{int(hay_valor)}' data-p='{sum(1 for x in pis if EVIDENCIA.get(x[2], ("",))[0] == "probada")}' data-ids='{e(id1 or "")},{e(id2 or "")}' data-s='{e(sg["nombre"] + "|" + f"{sg['cuota']:.2f}".replace(".", ",") + "|" + sg["casa"] + "|" + " · ".join(re.sub(r"<[^>]+>", "", m) for m in sg["motivos"])) if sg else ""}' data-e='0' data-ini='{e(f['r'].get('startTime') or '')}'><summary>"
                f"<span class='h'>{e(f['hora'][6:])}</span><span class='sb'>{fila_j(f['A']['nombre'], 0, rA)}{fila_j(f['B']['nombre'], 1, rB)}{f"<span class='pb'><i style='width:{pA * 100:.0f}%'></i></span>" if pA is not None else ""}</span>{marcas}</summary></details>")
            # el contenido va en su propio archivo (docs/m/) y se carga al tocar el partido: así la lista abre enseguida
            fichas[pid] = (
                f"<div class='det'>"
                f"<div class='mb'><button type='button' class='atras' aria-label='Volver a la lista'>‹</button><a href='torneo.html#{clave_torneo(torneo, f['r'].get('tour'))}'>{e(torneo)}<small>{e(f['hora'])}, {e(sup)}</small></a>"
                f"<span class='mini' aria-hidden='true'><b>{e(f['A']['nombre'])}</b> {pct[0]}<i></i>{pct[1]} <b>{e(f['B']['nombre'])}</b></span></div>{cabp}"
                f"<nav class='tb'>{''.join(f'<button data-p={chr(39)}{k}{chr(39)}{on}>{VI.ico(ic)}{n}</button>' for k, ic, n, on in TABS)}</nav>"
                f"<div class='pn' data-p='r'>{precio_html(f, mk, sg)}{rps}{comparar}{accesos}{pistas_html(pis, ver)}{ntj}</div>"
                f"<div class='pn' data-p='a' hidden>{pn_a}<div class='acc'>{bj}<a class='bt sec envivo' href='https://www.flashscore.com/match/{e(f['r'].get('matchId') or '')}/#/match-summary'>Marcador en directo</a></div></div>"
                f"<div class='pn' data-p='j' hidden>{pn_j}<div class='acc'>{enlace}</div></div><div class='pn' data-p='h' hidden>{pn_h}</div><div class='pn' data-p='c' hidden>{pn_c}</div>"
                f"</div>")
            del_dia.append({"mid": pid[1:], "ini": f["r"].get("startTime") or "", "a": f["A"]["nombre"], "b": f["B"]["nombre"], "tor": torneo, "c": circ_dia(f["r"].get("tour")), "top": top})
        partes.append("</section>")
    try:
        import info as IN
        print("Perfiles:", __import__("estilo").escribir(datetime.now(MADRID).date(), ISO2))
    except Exception as ex:
        print("Aviso perfiles:", ex)
    try:
        escribir_vivo()
    except Exception as ex:
        print("Aviso directo:", ex)
    try:
        registrar_senales()
        escribir_sistema()
    except Exception as ex:
        print("Aviso registro de señales:", ex)
    try:
        __import__("fun").actualizar([x[0] for v in bloques.values() for x in v], MIS_CASAS, ficha, movido)
    except Exception as ex:
        print("Aviso fun del día:", type(ex).__name__, ex)
    try:
        __import__("fun").picks([x[0] for v in bloques.values() for x in v], MIS_CASAS, ficha, movido)
        __import__("fun").precios([x[0] for v in bloques.values() for x in v], MIS_CASAS)
    except Exception as ex:
        print("Aviso picks:", type(ex).__name__, ex)
    try:
        __import__("fun").fondo([x[0] for v in bloques.values() for x in v], MIS_CASAS, ficha, movido)
    except Exception as ex:
        print("Aviso fun a medida:", type(ex).__name__, ex)
    try:
        escribir_torneos([x[0] for v in bloques.values() for x in v])
    except Exception as ex:
        print("Aviso torneos:", ex)
    try:
        escribir_cierres()
    except Exception as ex:
        print("Aviso cierres:", ex)
    try:
        escribir_alertas([])  # avisos de estrategias de valor desactivados
    except Exception as ex:
        print("Aviso alertas:", ex)
    try:
        registrar_papel(alertas)
    except Exception as ex:
        print("Aviso registro en papel:", ex)
    try:
        papel = resumen_papel()
    except Exception as ex:
        print("Aviso resumen papel:", ex)
        papel = ""
    cuerpo = "".join(partes) or sin_partidos()
    como = ("<details><summary>Cómo leer esta página</summary><div class='txt'>"
            "<p><b>En la lista</b>, a la derecha de cada jugador está su probabilidad y su cuota justa (sin el margen de la casa). <b>▼</b> quiere decir que ha bajado desde que "
            "abrió, porque entra dinero en él; <b>▲</b>, que ha subido. 🔥 llega en gran momento y 🥶 en mal momento.</p>"
            "<p><b>Toca un partido</b> para abrirlo. Lo primero que verás es si alguna de tus casas paga lo suficiente y, si no, a partir de qué cuota compensa.</p>"
            "<p><b>Toca el nombre de un torneo</b> para ver lo que queda por jugar, los resultados y los jugadores que siguen.</p>"
            "</div></details>")
    dias_ = sorted({k[0] for k in bloques}, key=lambda d: d[3:5] + d[:2])
    herr = mapa_html(puntos).replace("<details class='mapa' open>", "<details class='mapa'>") + como
    chips = "".join(f'<button data-c="{c}">{c}</button>' for c in ("Todos", "ATP", "Challenger", "WTA", "WTA 125"))
    plantilla = (RAIZ / "scripts" / "plantilla_chuleta.html").read_text(encoding="utf-8")
    pagina = (plantilla.replace("__SPRITE__", VI.sprite()).replace("__ACT__", f"{hoy:%d/%m a las %H:%M}").replace("__VER__", f"{hoy:%Y%m%d%H%M%S}")
              .replace("__DIAS__", "".join(f"<button data-d='{d}'>{'Hoy' if d == f'{hoy:%d/%m}' else 'Mañana' if d == f'{hoy + timedelta(days=1):%d/%m}' else d}</button>" for d in dias_) if len(dias_) > 1 else "")
              .replace("__HERR__", herr).replace("__CHIPS__", chips).replace("__CUERPO__", cuerpo))
    (RAIZ / "docs" / "datos" / "ver.json").write_text(json.dumps({"v": f"{hoy:%Y%m%d%H%M%S}"}), encoding="utf-8")
    carp = RAIZ / "docs" / "m"
    carp.mkdir(exist_ok=True)
    for x in carp.glob("*.html"):
        if x.stem not in fichas:
            x.unlink()
    for k, h in fichas.items():
        (carp / f"{k}.html").write_text(h, encoding="utf-8")
    (RAIZ / "datos" / "dia.json").write_text(json.dumps({"hecho": hoy.isoformat(timespec="seconds"), "partidos": del_dia}, ensure_ascii=False), encoding="utf-8")
    (RAIZ / "docs" / "index.html").write_text(pagina.replace("__TITULO__", ""), encoding="utf-8")
    return len(filas)


def main():
    if "--archivo" in sys.argv:
        partidos = json.load(open(sys.argv[sys.argv.index("--archivo") + 1], encoding="utf-8"))
    else:
        partidos = vistos(programados())
    idx, sr = cargar_tablas()
    # mano de cada jugador (Tennis Abstract), solo para los que aún no tenemos y solo en GitHub
    if os.environ.get("GITHUB_ACTIONS") or "--manos" in sys.argv:
        try:
            import manos as MN
            js = []
            for r in partidos:
                muj = r.get("tour") in ("wta", "challenger-women")
                for k in ("player1", "player2"):
                    pj = r.get(k) or {}
                    if pj.get("playerId"):
                        js.append((pj["playerId"], pj.get("name"), pj.get("url"), muj))
            MN.completar(js)
        except Exception as ex:
            print("Aviso manos:", ex)
    global LINEAS
    try:
        LINEAS = lineas_mercado()
    except Exception as ex:
        print("No se pudieron obtener las líneas del mercado:", ex)
    global PREVISION
    try:
        PREVISION = PV.actualizar(partidos, {k: v["apertura"] for k, v in (LINEAS or {}).items() if v.get("apertura") and all(v["apertura"])})
    except Exception as ex:
        PREVISION = PV.leer()
        print("Aviso previsión:", ex)
    global PROXIMOS
    try:
        PROXIMOS = proximos()
    except Exception as ex:
        print("Aviso próximos:", ex)
    n = generar(analizar(partidos, idx, sr))
    print(f"Chuleta generada con {n} partidos.")


if __name__ == "__main__":
    main()
