"""Contexto extra de cada partido: dónde se juega (altura), el tiempo a la hora del partido, el viaje de cada jugador
desde su torneo anterior y su perfil de sets (tie-breaks, sets decisivos, remontadas).

Usa Open-Meteo (gratis, sin clave): geocodificación de la ciudad del torneo (guardada en datos/geo/torneos.json)
y previsión horaria del tiempo.
"""
import csv, json, math, re, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
CACHE_GEO = RAIZ / "datos" / "geo" / "torneos.json"
CIUDAD = {"australian open": "Melbourne", "french open": "Paris", "roland garros": "Paris", "wimbledon": "London",
          "us open": "New York", "indian wells": "Indian Wells", "miami": "Miami Gardens", "monte carlo": "Monaco",
          "cincinnati": "Mason", "united cup": "Sydney", "davis cup": None, "billie jean king cup": None,
          "atp finals": "Turin", "wta finals": "Riyadh", "laver cup": None}
_geo = None
_tiempo = {}
_pais_torneo = None


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tenis-elo"}), timeout=20) as r:
        return json.load(r)


def ciudad(torneo):
    t = (torneo or "").strip()
    if " - " in t:
        t = t.split(" - ")[-1]
    t = re.sub(r"\s+\d+$", "", t)
    t = re.sub(r"\s*\(.*?\)", "", t).strip()
    return CIUDAD.get(t.lower(), t)


def geo(torneo, pais=None):
    """{'lat','lon','alt','tz','ciudad'} o None. Cachea en datos/geo/torneos.json."""
    global _geo
    if _geo is None:
        _geo = json.loads(CACHE_GEO.read_text(encoding="utf-8")) if CACHE_GEO.exists() else {}
    clave = f"{torneo}|{pais or ''}"
    if clave in _geo:
        return _geo[clave]
    c = ciudad(torneo)
    res = None
    if c:
        try:
            d = _get("https://geocoding-api.open-meteo.com/v1/search?count=10&language=en&name=" + urllib.parse.quote(c))
            cand = d.get("results") or []
            if pais and pais not in ("World", "Europe"):
                buenos = [x for x in cand if (x.get("country") or "").lower() == pais.lower()
                          or (pais == "USA" and x.get("country_code") == "US")]
                cand = buenos or cand
            if cand:
                x = cand[0]
                res = {"lat": x["latitude"], "lon": x["longitude"], "alt": x.get("elevation"), "tz": x.get("timezone"),
                       "ciudad": x.get("name")}
        except Exception as ex:
            print("Aviso geo", torneo, ex)
            return None  # no se guarda: se reintenta la próxima vez
    _geo[clave] = res
    CACHE_GEO.parent.mkdir(parents=True, exist_ok=True)
    CACHE_GEO.write_text(json.dumps(_geo, ensure_ascii=False, indent=0), encoding="utf-8")
    return res


def tiempo(g, inicio_iso):
    """Previsión a la hora del partido: temperatura, humedad, viento, rachas y probabilidad de lluvia."""
    if not g or not inicio_iso:
        return None
    k = (round(g["lat"], 2), round(g["lon"], 2))
    if k not in _tiempo:
        try:
            _tiempo[k] = _get(f"https://api.open-meteo.com/v1/forecast?latitude={k[0]}&longitude={k[1]}&timezone=UTC&forecast_days=3"
                              "&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,precipitation_probability")["hourly"]
        except Exception as ex:
            print("Aviso tiempo", ex)
            _tiempo[k] = None
    h = _tiempo[k]
    if not h:
        return None
    t = datetime.fromisoformat(inicio_iso.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00")
    if t not in h["time"]:
        return None
    i = h["time"].index(t)
    return {"temp": h["temperature_2m"][i], "hum": h["relative_humidity_2m"][i], "viento": h["wind_speed_10m"][i],
            "rachas": h["wind_gusts_10m"][i], "lluvia": h["precipitation_probability"][i]}


def pais_de_torneo(torneo):
    global _pais_torneo
    if _pais_torneo is None:
        _pais_torneo = {}
        for fn in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
            for r in csv.DictReader(open(fn, encoding="utf-8")):
                _pais_torneo[r["torneo"]] = r["pais_torneo"]
    return _pais_torneo.get(torneo)


def distancia(a, b):
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    return 6371 * 2 * math.asin(math.sqrt(math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def husos(a, b, dia):
    try:
        d = datetime(dia.year, dia.month, dia.day, 12)
        return (ZoneInfo(b["tz"]).utcoffset(d) - ZoneInfo(a["tz"]).utcoffset(d)).total_seconds() / 3600
    except Exception:
        return None


def viaje(ficha, torneo_actual, g_actual, hoy):
    """De dónde viene el jugador: torneo anterior, km, diferencia horaria y días desde su último partido allí."""
    if not ficha or not g_actual:
        return None
    ps = [p for p in ficha["partidos"] if p[0] < hoy.isoformat()]
    aqui = [p for p in ps if p[1] == torneo_actual and (hoy - date.fromisoformat(p[0])).days <= 12]
    if aqui:
        return {"mismo": True, "partidos": len(aqui)}
    if not ps:
        return None
    prev = ps[0]
    g = geo(prev[1], pais_de_torneo(prev[1]))
    out = {"mismo": False, "torneo": prev[1], "dias": (hoy - date.fromisoformat(prev[0])).days}
    if g:
        out["km"] = round(distancia(g, g_actual))
        out["husos"] = husos(g, g_actual, hoy)
    return out


def perfil_sets(ficha, hoy, dias=365):
    """Tie-breaks, sets decisivos y remontadas en los últimos `dias`."""
    if not ficha:
        return None
    tb_g = tb_j = dec_g = dec_j = s1g = s1g_g = s1p = s1p_g = tres = n = 0
    for p in ficha["partidos"]:
        if (hoy - date.fromisoformat(p[0])).days > dias or p[12] != "completo":
            continue
        sets = re.findall(r"(\d+)-(\d+)", p[11] or "")
        sets = [(int(a), int(b)) for a, b in sets]
        if len(sets) < 2:
            continue
        n += 1
        for a, b in sets:
            if (a, b) in ((7, 6), (6, 7)):
                tb_j += 1
                tb_g += a > b
        gw = sum(a > b for a, b in sets)
        gl = len(sets) - gw
        if abs(gw - gl) == 1:  # se decidió en el último set
            dec_j += 1
            dec_g += bool(p[10])
            tres += 1
        if sets[0][0] > sets[0][1]:
            s1g += 1
            s1g_g += bool(p[10])
        else:
            s1p += 1
            s1p_g += bool(p[10])
    if not n:
        return None
    return {"n": n, "tb": (tb_g, tb_j), "dec": (dec_g, dec_j), "s1g": (s1g_g, s1g), "s1p": (s1p_g, s1p), "tres": (tres, n)}


RONDA_ES = {"Q1": "1ª ronda de la previa", "Q2": "2ª ronda de la previa", "Q3": "última ronda de la previa",
            "1/64-finals": "1ª ronda", "1/32-finals": "1ª ronda", "1/16-finals": "1ª ronda o 2ª", "1/8-finals": "octavos",
            "Quarter-finals": "cuartos", "Semi-finals": "semifinales", "Final": "final"}


def defiende(ficha, torneo, hoy):
    """Lo que hizo el jugador en este mismo torneo hace un año (lo que defiende esta semana)."""
    if not ficha:
        return None
    c = ciudad(torneo)
    ps = [p for p in ficha["partidos"] if ciudad(p[1]) == c and 330 <= (hoy - date.fromisoformat(p[0])).days <= 400]
    if not ps:
        return {"nada": True}
    ult = ps[0]  # el último partido que jugó allí
    r = ult[5] or ""
    if ult[10] and r == "Final":
        txt = "fue campeón"
    elif not ult[10]:
        txt = f"perdió en {RONDA_ES.get(r, r or 'una ronda sin dato')}"
    else:
        txt = f"llegó hasta {RONDA_ES.get(r, r or 'una ronda sin dato')}"
    return {"nada": False, "txt": txt, "ronda": r, "campeon": bool(ult[10] and r == "Final"), "partidos": len(ps)}


def tras_llegar_lejos(ficha, torneo, sup, hoy):
    """Si este es su primer partido después de ganar un torneo o llegar a la final o semifinal: {"que", "tor", "dias", "malo", "txt"}.
    Medido con 42.000 partidos de 2025-26 frente a la cuota de cierre (primer partido del torneo siguiente, antes de 8 días):
    - Campeones: ganan el 68,8% y las casas daban el 67,0% (474). No hay resaca. Y repiten título lo calculado (18 de 172; se esperaban 17,1).
    - Campeón, finalista o semifinalista que cambia de superficie: 46% y daban el 54% (123; pasa en 2025 y en 2026).
    - Campeón o finalista que vuelve tras 22-60 días, sin contar enero: 55% y daban el 62,5% (139).
    Los dos últimos son grupos pequeños elegidos entre muchos: sirven para no apostar por él, no para apostar en contra.
    `sup` como en los datos: hard, clay, grass."""
    ps = [p for p in (ficha or {}).get("partidos", []) if p[0] <= hoy.isoformat() and p[12] != "walkover"]
    if not ps or (ciudad(ps[0][1]) == ciudad(torneo) and (hoy - date.fromisoformat(ps[0][0])).days <= 9):
        return None
    u = ps[0]
    que = "ganó" if u[10] and u[5] == "Final" else "llegó a la final" if u[5] == "Final" else "llegó a semifinales" if u[5] == "Semi-finals" else None
    d = (hoy - date.fromisoformat(u[0])).days
    if not que or d > 60:
        return None
    norm = lambda x: "hard" if x == "carpet" else x
    cambia = d <= 8 and norm(u[3]) != norm(sup)
    vuelve = 22 <= d <= 60 and que != "llegó a semifinales" and hoy.month != 1
    hace = "ayer" if d == 1 else "hoy" if d == 0 else f"hace {d} días"
    es = {"hard": "dura", "clay": "tierra", "grass": "hierba"}
    if cambia:
        txt = f"{que} en {u[1]} {hace} y ahora cambia a {es.get(norm(sup), sup)}: así suelen rendir peor en el primer partido (ganan el 46%, las casas daban el 54%; 123 casos)"
    elif vuelve:
        txt = f"{que} en {u[1]} y vuelve tras {d} días parado: así suelen rendir peor en el primer partido (ganan el 55%, las casas daban el 62%; 139 casos)"
    elif d <= 8 and que == "ganó":
        txt = f"ganó en {u[1]} {hace}. No le resta: los campeones rinden igual o algo mejor de lo que dicen las cuotas la semana siguiente (474 casos)"
    else:
        return None
    return {"que": que, "tor": u[1], "dias": d, "malo": cambia or vuelve, "txt": txt}


def proximos_de(prox, jid, torneo_actual):
    """Partidos ya programados del jugador en OTRO torneo en los próximos días."""
    c = ciudad(torneo_actual)
    return [x for x in (prox or {}).get(jid, []) if ciudad(x[1]) != c]


# ---- Puntos que defiende (aproximados) ----
# Categoría por nombre de torneo; el resto se toma como el nivel más habitual de su circuito.
GS = {"australian open", "french open", "roland garros", "wimbledon", "us open"}
M1000 = {"indian wells", "miami", "monte carlo", "madrid", "rome", "montreal", "toronto", "cincinnati", "shanghai", "paris"}
W1000 = {"doha", "dubai", "indian wells", "miami", "madrid", "rome", "montreal", "toronto", "cincinnati", "wuhan", "beijing"}
A500 = {"rotterdam", "rio de janeiro", "acapulco", "dubai", "barcelona", "halle", "london", "hamburg", "washington", "beijing",
        "tokyo", "basel", "vienna", "doha"}
W500 = {"adelaide", "abu dhabi", "charleston", "stuttgart", "berlin", "eastbourne", "san diego", "tokyo", "seoul", "ningbo", "linz"}
# puntos aproximados por ronda en la que cayó (o "W" si fue campeón)
TABLAS = {"GS": {"W": 2000, "Final": 1300, "Semi-finals": 800, "Quarter-finals": 400, "1/8-finals": 200, "1/16-finals": 100, "1/32-finals": 50, "1/64-finals": 10},
          "1000": {"W": 1000, "Final": 650, "Semi-finals": 400, "Quarter-finals": 200, "1/8-finals": 100, "1/16-finals": 50, "1/32-finals": 30, "1/64-finals": 10},
          "500": {"W": 500, "Final": 330, "Semi-finals": 200, "Quarter-finals": 100, "1/8-finals": 50, "1/16-finals": 0},
          "250": {"W": 250, "Final": 165, "Semi-finals": 100, "Quarter-finals": 50, "1/8-finals": 25, "1/16-finals": 0},
          "CH": {"W": 100, "Final": 50, "Semi-finals": 25, "Quarter-finals": 14, "1/8-finals": 7, "1/16-finals": 0},
          "W125": {"W": 125, "Final": 81, "Semi-finals": 49, "Quarter-finals": 27, "1/8-finals": 15, "1/16-finals": 1}}


def categoria(torneo, tour):
    c = (ciudad(torneo) or "").lower()
    t = (torneo or "").lower()
    if any(g in t for g in GS):
        return "GS"
    if tour == "atp":
        return "1000" if c in M1000 else "500" if c in A500 else "250"
    if tour == "wta":
        return "1000" if c in W1000 else "500" if c in W500 else "250"
    if tour == "challenger-men":
        return "CH"
    if tour == "challenger-women":
        return "W125"
    return None


def puntos(cat, ronda, gano):
    if not cat or not ronda or ronda in ("Q1", "Q2", "Q3"):
        return 0
    t = TABLAS[cat]
    return t["W"] if (ronda == "Final" and gano) else t.get(ronda, 0)


def defensa(ficha, hoy, semanas=4):
    """Lo que le caduca esta semana y las siguientes. pts = lo que PIERDE de verdad (entra su siguiente mejor resultado); bruto = lo que caduca."""
    P = ((ficha or {}).get("mas") or {}).get("p")
    if not P:
        return None
    l0 = hoy - timedelta(days=hoy.weekday())
    S = {s["l"]: s for s in P["sem"]}
    out = []
    for k in range(semanas + 1):
        s = S.get((l0 + timedelta(days=7 * k)).isoformat())
        if not s or not s["t"]:
            out.append({"k": k, "pts": 0, "bruto": 0, "torneo": None})
            continue
        x = s["t"][0]
        cat = "CH" if x[1].startswith("CH") else "W125" if x[1] == "125" else x[1]
        out.append({"k": k, "pts": max(0, s["n"]), "bruto": s["b"], "torneo": x[0], "txt": x[3], "cat": cat})
    return out
