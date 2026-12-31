"""Campeón de torneo: quién puede ganar cada torneo según el cuadro oficial, con sus posibles rivales ronda a ronda. Diversión (1 €), NO valor.

- Cuadros: PDF oficiales de ATP y WTA (sin Challenger ni WTA 125: ahí las casas no ofrecen campeón); los cuatro Grand Slams, de Wikipedia. Gratis y sin gastar crédito de nadie.
- Fuerza de cada jugador: nuestra valoración de mercado (75%) y el Elo (25%) en la superficie del torneo.
- Se calcula la probabilidad exacta de cada ronda. El cuadro solo pesa la mitad de lo que dice la cuenta: en la prueba con 362 torneos de 2026,
  los jugadores con un cuadro aparentemente muy fácil ganaron menos de lo previsto (11 de 354 cuando se esperaban 29).
- Prueba (ajustado con ene-jun, comprobado con jul-dic de 2026): el favorito ganó 87 de 362
  (se esperaban 70). Para «nuestra apuesta», ver `elige`. No hay cuotas antiguas de campeón, así que no se sabe
  si da o quita dinero. Solo ATP y WTA (89 torneos): el favorito ganó 29 (esperados 23); nuestra apuesta, en `elige`; por eso la web pide más cuota a los no favoritos. Las casas se quedan bastante más margen aquí que en un partido: por eso se pide una cuota mínima.
Salida: docs/datos/campeones.json, datos/cuadros.json (ids y cuadros leídos), docs/datos/campeones_hist.json (cómo acaban las recomendaciones)."""
import csv
import json
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import cuadros
import elo
from ranking import llano

RAIZ = Path(__file__).resolve().parent.parent
IDS, MEM = RAIZ / "datos" / "cuadros_ids.json", RAIZ / "datos" / "cuadros.json"
SAL, HIST = RAIZ / "docs" / "datos" / "campeones.json", RAIZ / "docs" / "datos" / "campeones_hist.json"
UA = {"User-Agent": "tenis-elo (uso personal; github.com/jugandofm-dotcom/tenis-elo)"}
MES = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
SLAMS = {"australian open": "Australian Open", "french open": "French Open", "roland garros": "French Open", "wimbledon": "Wimbledon Championships", "us open": "US Open"}
RESP = []   # tamaño de cada respuesta, para ver en el registro si las webs contestan
ESCALA, PESO_CUADRO, CLASIF = 1., .5, 45   # CLASIF: puntos por debajo de la media de un clasificado aún sin nombre
BANDAS = ((3, 4), (5, 8), (9, 16), (17, 32))
RONDAS = ("Final", "Semifinales", "Cuartos", "Octavos")
SUP = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "dura"}


# ---------- cuentas (las usa también la prueba) ----------
def rondas(s, bye, hechas=None, a=ESCALA):
    """Probabilidad de que cada hueco del cuadro gane cada ronda. `hechas`: {(ronda, hueco)} ya ganadas de verdad."""
    N, R, b = len(s), [], 1
    M = 1 / (1 + 10 ** (-np.clip((s[:, None] - s[None, :]) * a, -4000, 4000) / 400))
    p, hechas = np.where(bye, 0, 1.), hechas or set()
    while b < N:
        q = np.zeros(N)
        for i in range(0, N, 2 * b):
            x, y = slice(i, i + b), slice(i + b, i + 2 * b)
            g = [k for k in range(i, i + 2 * b) if (len(R), k) in hechas]
            if g:
                q[g[0]] = 1
            elif p[x].sum() == 0:
                q[y] = p[y]
            elif p[y].sum() == 0:
                q[x] = p[x]
            else:
                q[x], q[y] = p[x] * (M[x, y] @ p[y]), p[y] * (M[y, x] @ p[x])
        R.append(q)
        p, b = q, b * 2
    return R, M


def sorteo_medio(s, bye, seed, n=80, sem=7):
    """Lo mismo, de media, si se repitiera el sorteo respetando a los cabezas de serie."""
    rng, N, ac = np.random.default_rng(sem), len(s), None
    grupos = [[k for k in range(N) if seed[k] and lo <= seed[k] <= hi] for lo, hi in BANDAS] + [[k for k in range(N) if not seed[k] and not bye[k]]]
    for _ in range(n):
        o = np.arange(N)
        for g in grupos:
            if g:
                o[g] = rng.permutation(g)
        R = np.array(rondas(s[o], bye)[0])
        if ac is None:
            ac = np.zeros_like(R)
        ac[:, o] += R
    return ac / n


def mezcla(R, m):
    """El cuadro cuenta la mitad: media geométrica entre lo que sale con este cuadro y con un sorteo cualquiera."""
    out = []
    for r, x in enumerate(R):
        z = np.where(x > 0, np.maximum(m[r], 1e-9) * (np.maximum(x, 1e-12) / np.maximum(m[r], 1e-9)) ** PESO_CUADRO, 0)
        z = np.where(x >= 1, 1, z)
        hueco = len(x) >> (r + 1)
        for i in range(0, len(x), 2 << r):   # en cada tramo del cuadro solo pasa uno
            t = z[i:i + (2 << r)].sum()
            if t:
                z[i:i + (2 << r)] /= t
        assert abs(z.sum() - hueco) < 1e-6
        out.append(z)
    return out


def elige(q, vale, seed, casillas):
    """El favorito y «nuestra apuesta»: alguien que no sea el favorito ni uno de los dos primeros cabezas de serie, que venga en racha y cumpla
    al menos otra condición (cuadro favorable, buen año en esa superficie, defiende semifinal o más); si no hay nadie en racha, que cumpla dos.
    Ninguna condición suma opciones a lo que ya sabe el cálculo (362 torneos de 2026), pero esta combinación tampoco resta: en los
    76 torneos ATP y WTA donde había alguien, llegó a la final en 14 (se esperaban 12,6) y ganó 6 (se esperaban 6,5). Se probaron una docena de reglas."""
    c = sorted((i for i in range(len(q)) if vale[i]), key=lambda i: -q[i])
    f = int(np.argmax(q))
    v = [(i, casillas(i)) for i in c if i != f and seed[i] not in (1, 2) and .03 <= q[i] <= .2]
    v = [(i, x) for i, x in v if sum(y[1] for y in x) >= 2]
    v.sort(key=lambda z: (-z[1][1][1], -q[z[0]]))
    return ([f] if vale[f] else [None]) + ([v[0][0]] if v else [])


# ---------- descarga ----------
def _lee(p, v):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return v


def _baja(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code != 429:
                return b""
            time.sleep(8 * (i + 1))
        except OSError:
            time.sleep(3)
    return b""


def _wiki(**p):
    b = _baja("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({**p, "format": "json"}))
    return json.loads(b) if b else {}


def _url(k, ano):
    c, i = k.split("_")
    return f"https://www.protennislive.com/posting/{ano}/{i}/mds.pdf" if c == "atp" else f"https://wtafiles.wtatennis.com/pdf/draws/{ano}/{i}/MDS.pdf"


def pdf(k, ano):
    b = _baja(_url(k, ano))
    RESP.append(len(b))
    if len(b) < 5000 or not b.startswith(b"%PDF"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(b)
        f.flush()
        return cuadros.lee(cuadros.texto(f.name))


def empieza(fechas, ano):
    m = cuadros.FECHAS.search(fechas)
    try:
        d = date(ano, MES[(m[2] or m[3]).lower()], int(m[1] or m[4]))
        return d.replace(year=ano - 1) if d.month == 12 and "January" in fechas else d
    except (KeyError, TypeError, ValueError):
        return None


def nuevos_ids(I, ano):
    """Torneos nuevos: los enlaces a cuadros oficiales que hay en Wikipedia (una vez por semana)."""
    n = 0
    for c, b in (("atp", f"www.protennislive.com/posting/{ano}/"), ("wta", f"wtafiles.wtatennis.com/pdf/draws/{ano}/")):
        sigue = {}
        for _ in range(8):
            d = _wiki(action="query", list="exturlusage", euquery=b, euprotocol="https", eulimit=500, eunamespace=0, **sigue)
            for x in (d.get("query") or {}).get("exturlusage", []):
                m = re.search(r"/20\d\d/(\d+)/", x["url"])
                if m and f"{c}_{m[1]}" not in I:
                    I[f"{c}_{m[1]}"] = {"c": "", "t": re.sub(r"^20\d\d | – .*$", "", x["title"])}
                    n += 1
            sigue = d.get("continue") or {}
            if not d:
                raise OSError("sin respuesta")
            if not sigue:
                break
            time.sleep(1.5)
    return n


def ciudad(x):
    return re.sub(r"\s+(\d+|ch|wta|open)$", "", llano(re.sub(r"\(.*?\)", "", x.split(",")[0])).strip())


def busca_cuadros(M, hoy):
    """Baja los cuadros de los torneos que empiezan estos días y refresca los que están en juego (clasificados y cambios de última hora)."""
    I = _lee(IDS, {})
    if M.get("wiki", "") < (hoy - timedelta(days=6)).isoformat():
        try:
            print("Cuadros: torneos nuevos localizados", nuevos_ids(I, (hoy + timedelta(days=4)).year))
            M["wiki"] = hoy.isoformat()
        except Exception as ex:
            print("Cuadros: Wikipedia no responde", type(ex).__name__)
            M["wiki"] = (hoy - timedelta(days=5)).isoformat()   # otra vez pasado mañana
    ins = _lee(RAIZ / "datos" / "inscritos.json", {}).get("torneos", [])
    cerca = [t for t in ins if -8 <= (date.fromisoformat(t[0]) - hoy).days <= 5 and not re.match(r"[MW]\d", t[2]) and t[2] not in ("UC", "Finals", "125") and not t[2].startswith("CH")]   # en Challenger y WTA 125 no se puede apostar al campeón
    T = M.setdefault("t", {})
    # 1) por ciudad; 2) los que no tienen ciudad conocida todavía
    ver = set()
    for lun, nom, cat, _, sx in cerca:
        c = ciudad(nom)
        for k, v in I.items():
            if (k[:3] == "atp") == (sx == "h") and (c == ciudad(v["c"]) or c in llano(v["t"]).split(" open")[0] or (not v["c"] and c in llano(v["t"]))):
                ver.add(k)
    ver |= {t["k"] for t in T.values() if t["k"][:3] in ("atp", "wta") and not t.get("fin") and (hoy - date.fromisoformat(t["ini"])).days <= 15}
    bien = 0
    ver = {k for k in ver if not any(t["k"] == k and t.get("fin") for t in T.values())}
    for k in sorted(ver):
        ano = (hoy + timedelta(days=5)).year
        d = pdf(k, ano)
        bien += d is not None
        time.sleep(.4)
        ini = d and empieza(d["fechas"], ano)
        if not ini or not -16 <= (ini - hoy).days <= 6:
            continue
        I.setdefault(k, {"c": "", "t": d["titulo"]})["c"] = d["ciudad"]
        if "challenger" in (d["fechas"] + d["titulo"]).lower():
            continue
        c = f"{k}_{ini.year if ini.month < 12 else ano}"
        T.setdefault(c, {"k": k, "ini": ini.isoformat()}).update(titulo=d["titulo"], ciudad=d["ciudad"], fechas=d["fechas"], cuadro=d["cuadro"])
    if ver:
        print(f"Cuadros: {len(ver)} consultados, {bien} publicados; respuestas {RESP}")
    # 3) Grand Slams
    for lun, nom, cat, _, sx in cerca:
        s = SLAMS.get(llano(nom))
        if cat != "GS" or not s:
            continue
        ano, c = lun[:4], f"gs-{'atp' if sx == 'h' else 'wta'}_{llano(s).replace(' ', '')}_{lun[:4]}"
        if T.get(c, {}).get("fin"):
            continue
        x = "Men" if sx == "h" else "Women"
        w = ((_wiki(action="parse", page=f"{ano} {s} – {x}'s singles", prop="wikitext", redirects=1).get("parse") or {}).get("wikitext") or {}).get("*", "")
        d = cuadros.wikipedia(w)
        time.sleep(1.5)
        if d:
            T.setdefault(c, {"k": c.split("_")[0], "ini": lun}).update(titulo=nom, ciudad=nom, fechas="", cuadro=d)
    IDS.write_text(json.dumps(I, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return ins


# ---------- de cuadro a recomendación ----------
class Datos:
    def __init__(s):
        s.ind = _lee(RAIZ / "docs" / "jugadores" / "indice.json", {"jugadores": []})["jugadores"]
        hoy = date.today()
        s.nom = {}
        for sx in ("hombres", "mujeres"):
            s.nom[sx] = cuadros.Nombres([(x[0], x[1], f"{(x[6] or '')[:4]}{9999 - int(x[5]) if str(x[5] or '').isdigit() else 0:05d}") for x in s.ind if x[3] == sx])
        s.E = {x["id"]: x for v in _lee(RAIZ / "datos" / "elo" / "elo.json", {}).values() for x in v}
        s.H = defaultdict(list)   # {jugador: [(fecha, ganó, probabilidad según las casas)]}
        for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-14:]:
            with open(p, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["estado"] != "walkover":
                        q = elo.q_mercado(r)
                        s.H[r["ganador_id"]].append((r["fecha"], 1, q))
                        s.H[r["perdedor_id"]].append((r["fecha"], 0, q and 1 - q))
        for v in s.H.values():
            v.sort(key=lambda x: x[0])
        s.P = defaultdict(list)
        for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
            with open(p, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if not r["ronda"].startswith("Q") or r["ronda"].startswith("Quarter"):
                        s.P[frozenset((r["ganador_id"], r["perdedor_id"]))].append(r)

    def ficha(s, j):
        return _lee(RAIZ / "docs" / "jugadores" / f"{j}.json", None)


def fuerza(e, sup):
    n = int(e[f"partidos_{sup}"])
    w = .5 * min(1, n / 20)
    return float(e[f"val_{sup}"]), (1 - w) * float(e["elo"]) + w * float(e[f"elo_{sup}"])


def fisico(F, hoy):
    hace = lambda x: (hoy - date.fromisoformat(x[:10])).days
    return any(hace(m[0]) <= 14 for m in F.get("mto") or []) or any(p[12] == "retirada" and not p[10] and hace(p[0]) <= 21 for p in F["partidos"][:3])


def ronda(nr, k):
    """Nombre de la ronda k (la primera es la 0) en un cuadro de nr rondas."""
    return RONDAS[nr - 1 - k] if nr - 1 - k < 4 else f"{k + 1}ª ronda"


def pc(x):
    return f"{100 * x:.0f}%" if x >= .095 else f"{100 * x:.1f}%".replace(".", ",")


def analiza(t, D, cat, sup, hoy, slam=False):
    B, ini = t["cuadro"], date.fromisoformat(t["ini"])
    N, sx = len(B), "mujeres" if "wta" in t["k"] else "hombres"
    ids = [b[0] if isinstance(b[0], str) else D.nom[sx].busca(*b[0]) for b in B]
    vis = set()
    for i, j in enumerate(ids):   # el mismo jugador no puede estar dos veces: el segundo se queda sin identificar
        if j not in ("bye", "q", None) and j in vis:
            ids[i] = None
        vis.add(j)
    bye = np.array([j == "bye" for j in ids])
    f = [fuerza(D.E[j], sup) if j in D.E else None for j in ids]
    ok = [x for x in f if x]
    if len(ok) < .7 * sum(1 for b in B if not isinstance(b[0], str)) or len(ok) < N * .4:
        return None
    v, e = np.array([x[0] for x in ok]), np.array([x[1] for x in ok])
    s = np.array([.75 * x[0] + .25 * (x[1] - e.mean() + v.mean()) if x else 0. for x in f])
    med = s[[bool(x) for x in f]].mean()
    for i, x in enumerate(f):
        if not x and not bye[i]:
            s[i] = med - (CLASIF if ids[i] == "q" else 90)
    # rondas ya jugadas (con margen por si se retrasa la final, pero sin entrar en el torneo de la semana siguiente)
    dura = 15 if N == 128 else 13 if N == 64 and t["k"].startswith("atp") else 8
    en, V = {j for j in ids if j in D.E}, defaultdict(list)
    for k, v in D.P.items():
        if k <= en:
            for x in v:
                if -2 <= (date.fromisoformat(x["fecha"]) - ini).days <= dura:
                    V[x["torneo"]].append((k, x))
    P = defaultdict(list)   # solo los partidos de este torneo: dos rivales pudieron verse también la semana anterior o la siguiente
    for k, x in max(V.values(), key=len, default=[]):
        P[k].append(x)
    ultima = N.bit_length() - 2
    hechas, elim, r = set(), {}, 0
    vivo = [i if not bye[i] else None for i in range(N)]
    while len(vivo) > 1:
        sig = []
        for a, b in zip(vivo[::2], vivo[1::2]):
            if r == 0 and (bye[2 * len(sig)] or bye[2 * len(sig) + 1]):
                sig.append(b if a is None else a)
                continue
            m = None
            if a is not None and b is not None and ids[a] and ids[b]:
                m = next((x for x in P.get(frozenset((ids[a], ids[b])), []) if (x["ronda"] == "Final") == (r == ultima)), None)
            g = p = None
            if m:
                g, p = (a, b) if m["ganador_id"] == ids[a] else (b, a)
            elif a is not None or b is not None:   # sin resultado (no se jugó o no nos llegó): pasa el que ya ha jugado contra alguien de más adelante
                tam = 2 << r
                fuera = {ids[x] for x in range(N) if x // tam != (b if a is None else a) // tam and ids[x] in D.E}
                h = [x for x in (a, b) if x is not None and ids[x] and any(ids[x] in q and (q - {ids[x]}) & fuera for q in P)]
                if len(h) == 1:
                    g, p = h[0], b if h[0] == a else a
            if g is None:
                sig.append(None)
                continue
            hechas.add((r, g))
            if p is not None:
                elim[p] = r
            sig.append(g)
        vivo, r = sig, r + 1
    nr, a5 = r, ESCALA * (1.2 if slam and sx == "hombres" else 1)
    seed = [b[1] for b in B]
    R, M = rondas(s, bye, hechas, a5)
    medio = sorteo_medio(s, bye, seed)
    base = mezcla(rondas(s, bye, None, a5)[0], medio)
    Q = R if hechas else base
    q = Q[-1]
    camp = next((ids[i] for (k, i) in hechas if k == nr - 1), None)
    if not camp:   # algún nombre sin identificar por el camino: manda la final
        camp = next((x["ganador_id"] for v in P.values() for x in v if x["ronda"] == "Final"), None)
    F = {}

    def fic(i):
        if i not in F:
            F[i] = D.ficha(ids[i]) if ids[i] in D.E else None
        return F[i]

    def rivales(i):
        out = []
        for k in range(nr):
            if (k, i) in hechas or (k == 0 and bye[i ^ 1]):
                continue
            tam = 1 << k
            ini_ = ((i // tam) ^ 1) * tam
            p = (R[k - 1] if k else np.where(bye, 0, 1.))[ini_:ini_ + tam]
            o = [int(x) + ini_ for x in np.argsort(-p)[:3] if p[x] > .08][:2]
            out.append([ronda(nr, k), [[ids[x] if ids[x] in D.E else "", nombre(x), round(float(p[x - ini_]), 3), round(float(M[i, x]), 3)] for x in o]])
        return out

    def nombre(i):
        j = ids[i]
        return D.E[j]["nombre"] if j in D.E else "un clasificado" if j == "q" else B[i][0][0].title() if not isinstance(B[i][0], str) else ""

    def casillas(i):
        """[[qué, cumple, dato]] de las cuatro condiciones."""
        x, L = fic(i), []
        m, z = medio[-1][i], base[-1][i]
        L.append(["Cuadro favorable", int(z >= 1.08 * m), f"{pc(z)} de ganar, y con un sorteo cualquiera {pc(m)}"])
        u = [h for h in D.H[ids[i]] if h[0] < t["ini"]][-10:]
        g, y = sum(h[1] for h in u), [h[1] - h[2] for h in u if h[2]]
        L.append(["En racha", int(len(y) >= 6 and g >= 6 and sum(y) / len(y) >= .05), f"{g} victorias en sus últimos {len(u)} partidos" + (", más de lo que esperaban las casas" if y and sum(y) / len(y) >= .05 else ", lo que esperaban las casas o menos" if y else "") + (f". Viene de ganar en {lejos(i)['tor']}: comprobado, eso no le resta" if lejos(i) and not lejos(i)["malo"] else "")])
        u = [p for p in (x or {}).get("partidos", []) if p[12] != "walkover" and SUP.get(p[3]) == sup and p[0] < t["ini"] and (ini - date.fromisoformat(p[0])).days <= 365]
        g = sum(bool(p[10]) for p in u)
        L.append([f"Buen año en {sup}", int(len(u) >= 6 and g / len(u) >= .62), f"{g} victorias y {len(u) - g} derrotas"])
        from contexto import defiende
        y = defiende(x, t["ciudad"].split(",")[0].title(), ini) or {}
        if x and not y.get("nada", True):
            q_ = y["campeon"] or y["ronda"] in ("Final", "Semi-finals")
            L.append(["Defiende puntos", int(q_), "aquí el año pasado " + (y["txt"].replace("campeón", "campeona") if sx == "mujeres" else y["txt"]).replace("en final", "en la final").replace("en 1ª ronda o 2ª", "en las primeras rondas")])
        else:
            L.append(["Defiende puntos", 0, "no jugó aquí el año pasado"])
        return L

    def lejos(i):
        from contexto import tras_llegar_lejos
        x = fic(i)   # como estaba antes de empezar el torneo
        x = x and {"partidos": [p for p in x["partidos"] if p[0] < t["ini"]]}
        return tras_llegar_lejos(x, t["ciudad"].split(",")[0].title(), {"dura": "hard", "tierra": "clay", "hierba": "grass"}[sup], ini) or {}

    def contra(i, f):
        L, c = [], [(p * (1 - w), n, k) for k, o in rivales(i) for _, n, p, w in o if k != "Final"]
        if c:
            _, n, k = max(c)
            L.append(f"Su cruce más peligroso antes de la final es {n} ({k.lower()})")
        if i != f and (i < N // 2) == (f < N // 2) and not (L and nombre(f) in L[0]):
            L.append(f"{nombre(f)}, quien más opciones tiene, va por su mitad del cuadro")
        if base[-1][i] <= .92 * medio[-1][i]:
            L.append("El cuadro le perjudica")
        if lejos(i).get("malo"):
            L.append(lejos(i)["txt"][0].upper() + lejos(i)["txt"][1:])
        return L

    empezado = bool(hechas) or hoy > ini
    if not empezado:
        orden = [i for i in np.argsort(-q)[:14] if ids[i] in D.E]
        vale = [i in orden and int(D.E[ids[i]]["partidos"]) >= 10 and bool(fic(i)) and not fisico(fic(i), hoy) for i in range(N)]
        f = int(np.argmax(q))
        t["rec"] = [{"j": ids[i], "n": n, "q": round(float(q[i]), 4), "qf": round(float(Q[-2][i]), 4), "a": casillas(i), "contra": contra(i, f)}
                    for n, i in enumerate(elige(q, vale, seed, lambda i: [] if lejos(i).get("malo") else casillas(i))) if i is not None]
    J = []
    for i in np.argsort(-q):
        i = int(i)
        if ids[i] not in D.E or (q[i] < .004 and ids[i] not in [x["j"] for x in t.get("rec", [])]):
            continue
        x = D.E[ids[i]]
        J.append({"j": ids[i], "n": x["nombre"], "p": x["pais"], "rk": x["ranking"], "s": B[i][1], "m": B[i][2], "q": round(float(q[i]), 4), "f": round(float(Q[-2][i]), 4), **({"r": rivales(i)} if len(J) < 10 or ids[i] in [y["j"] for y in t.get("rec", [])] else {}),
                  **({"el": ronda(nr, elim[i])} if i in elim else {})})
    if camp:
        t["fin"] = 1
    finalistas = [ids[i] for (k, i) in hechas if k == nr - 2]
    t["res"] = {"c": camp, "f": finalistas, "el": [ids[i] for i in elim if ids[i]]}
    falta = sum(1 for i, b in enumerate(B) if ids[i] is None or b[0] == "q")
    return {"J": J[:24], "rec": t.get("rec", []), "n": N, "empezado": int(empezado), "camp": camp, "faltan": falta, "queda": 1 if camp else sum(1 for i in range(N) if not bye[i] and i not in elim)}


def main():
    hoy = datetime.now(timezone.utc).date()
    M = _lee(MEM, {})
    ins = busca_cuadros(M, hoy)
    D, L = Datos(), []
    cats = {(t[4], ciudad(t[1]), t[0]): (t[2], t[3], t[1]) for t in ins}
    for c, t in sorted(M["t"].items(), key=lambda x: x[1]["ini"]):
        ini = date.fromisoformat(t["ini"])
        if (hoy - ini).days > 21:
            continue
        sx, lun = ("m" if "wta" in t["k"] else "h"), (ini + timedelta(days=3)) - timedelta(days=(ini + timedelta(days=3)).weekday())
        x = cats.get((sx, ciudad(t["ciudad"]), lun.isoformat())) or t.get("cat")
        if x:
            t["cat"] = list(x)
        g = (t["fechas"] + " " + t["titulo"]).lower()
        sup = "tierra" if "clay" in g else "hierba" if "grass" in g else {"tierra": "tierra", "hierba": "hierba"}.get(x[1] if x else "", "dura")
        slam = t["k"].startswith("gs")
        try:
            a = analiza(t, D, x and x[0], sup, hoy, slam)
        except Exception as ex:
            print("Campeones: falla", c, type(ex).__name__, ex)
            continue
        if not a:
            print("Campeones: cuadro con demasiados nombres sin identificar", c)
            continue
        cat = x[0] if x else ""
        circ = "Grand Slam" if slam else ("Challenger" if "challenger" in g or cat.startswith("CH") else "ATP") if sx == "h" else "WTA 125" if cat == "125" or re.search(r"\$ ?1\d\d,\d{3} ", t["fechas"] + " ") else "WTA"
        L.append({"k": c, "t": x[2] if x else t["ciudad"].split(",")[0].title(), "circ": circ, "cat": cat.replace("CH-", ""), "sx": sx, "sup": sup, "ini": t["ini"], **a})
    fin = _lee(SAL, {}).get("fin", {})
    H = {x["k"] + x["j"]: x for x in _lee(HIST, [])}
    for c, t in M["t"].items():
        if t.get("res") and (t["res"]["el"] or t["res"]["f"]):
            fin[c] = t["res"]
        for r in t.get("rec", []):
            h = H.setdefault(c + r["j"], {"k": c, "j": r["j"], "ini": t["ini"]})
            h.update(n=r["n"], q=r["q"], qf=r["qf"])
            if t.get("res", {}).get("c"):
                h["r"], h["rf"] = int(t["res"]["c"] == r["j"]), int(t["res"]["c"] == r["j"] or r["j"] in t["res"]["f"])
    # una recomendación que cambió antes de empezar no cuenta
    vig = {c + r["j"] for c, t in M["t"].items() for r in t.get("rec", [])}
    H = {k: v for k, v in H.items() if v["k"] not in M["t"] or k in vig}
    M["t"] = {c: t for c, t in M["t"].items() if (hoy - date.fromisoformat(t["ini"])).days <= 40}
    MEM.write_text(json.dumps(M, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    SAL.write_text(json.dumps({"hecho": datetime.now(timezone.utc).isoformat(timespec="minutes"), "L": L, "fin": fin}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    HIST.write_text(json.dumps(sorted(H.values(), key=lambda x: x["ini"]), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Campeones: {len(L)} torneos con cuadro, {sum(not x['empezado'] for x in L)} sin empezar;", ", ".join(x["t"] for x in L))


if __name__ == "__main__":
    main()
