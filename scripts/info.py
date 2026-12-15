"""Información extra para cada partido: proyección saque/resto, rivales comunes, calidad de la forma, cansancio
acumulado, historial en la sede y en condiciones parecidas, motivación por ranking y fiabilidad de cada dato.
Todas las funciones aceptan `hoy` para no mirar el futuro (se usan también en los backtests)."""
import re
from datetime import date, timedelta
from functools import lru_cache

# ---------------------------------------------------------------- utilidades
def _d(s):
    return date.fromisoformat(s)


def _dr(st):
    return st[1] / (100 - st[0]) if st and st[0] is not None and st[1] is not None and st[0] < 100 else None


def _sets(res):
    return [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)", res or "")]


def fiabilidad(n):
    """('alta'|'media'|'baja', texto) según cuántos partidos sostienen un dato."""
    if n >= 20:
        return "alta", f"basado en {n} partidos"
    if n >= 8:
        return "media", f"basado en {n} partidos"
    return "baja", f"solo {n} partido{'s' if n != 1 else ''}: tómalo con pinzas"


def previos(ficha, hoy, dias=365):
    """Partidos jugados antes de `hoy` (sin walkovers), del más reciente al más antiguo."""
    lim = (hoy - timedelta(days=dias)).isoformat()
    h = hoy.isoformat()
    return [p for p in (ficha or {}).get("partidos", []) if lim <= p[0] < h and p[12] != "walkover"]


# ---------------------------------------------------------------- 2. proyección saque/resto (Markov)
def _juego(p):
    q = 1 - p
    return p ** 4 * (1 + 4 * q + 10 * q * q) + 20 * p ** 3 * q ** 3 * p * p / (1 - 2 * p * q)


@lru_cache(maxsize=4096)
def _tiebreak(pa, pb):
    """Probabilidad de que A gane el tie-break sacando primero (A saca 1 punto, luego 2 y 2…)."""
    pa, pb = round(pa, 4), round(pb, 4)
    dp = {(0, 0): 1.0}
    gana = 0.0
    for _ in range(12):
        nd = {}
        for (a, b), pr in dp.items():
            n = a + b
            saca_a = (n % 4 == 0) or (n % 4 == 3)
            pw = pa if saca_a else 1 - pb
            for (na, nb), pp in (((a + 1, b), pw), ((a, b + 1), 1 - pw)):
                if na >= 7 and na - nb >= 2:
                    gana += pr * pp
                elif nb >= 7 and nb - na >= 2:
                    pass
                else:
                    nd[(na, nb)] = nd.get((na, nb), 0) + pr * pp
        dp = nd
    # lo que queda está empatado (6-6, 7-7…): cada par de puntos tiene un saque de cada uno
    resto = sum(dp.values())
    w, l = pa * pb, (1 - pa) * (1 - pb)  # A gana su saque y el de B... (pb = prob de B ganando su saque)
    w = pa * (1 - pb); l = (1 - pa) * pb
    return gana + resto * (w / (w + l) if w + l else 0.5)


@lru_cache(maxsize=4096)
def _set(pa, pb, saca_a):
    """Lista de (gana_A, juegos_A, juegos_B, prob) de un set. pa/pb = prob. de ganar un punto con su saque."""
    ha, hb = _juego(pa), _juego(pb)
    dp = {(0, 0): 1.0}
    out = []
    while dp:
        nd = {}
        for (a, b), pr in dp.items():
            sirve_a = ((a + b) % 2 == 0) == saca_a
            if a == 6 and b == 6:
                t = _tiebreak(pa, pb) if sirve_a else 1 - _tiebreak(pb, pa)
                out += [(True, 7, 6, pr * t), (False, 6, 7, pr * (1 - t))]
                continue
            pw = ha if sirve_a else 1 - hb
            for (na, nb), pp in (((a + 1, b), pw), ((a, b + 1), 1 - pw)):
                if (na >= 6 and na - nb >= 2) or na == 7:
                    out.append((True, na, nb, pr * pp))
                elif (nb >= 6 and nb - na >= 2) or nb == 7:
                    out.append((False, na, nb, pr * pp))
                else:
                    nd[(na, nb)] = nd.get((na, nb), 0) + pr * pp
        dp = nd
    return out


def partido(pa, pb):
    """Proyección de un partido al mejor de 3 sets. pa, pb en 0-1 (puntos ganados con su saque)."""
    tot = {}
    pg = p3 = ptb = 0.0
    for saca_a, peso in ((True, 0.5), (False, 0.5)):  # no sabemos quién saca primero
        estados = [(0, 0, 0, saca_a, False, peso)]
        while estados:
            nuevos = []
            for sa, sb, juegos, sirve, tb, pr in estados:
                for ga, ja, jb, p in _set(pa, pb, sirve):
                    nsa, nsb = sa + ga, sb + (not ga)
                    nj, ntb = juegos + ja + jb, tb or (ja + jb == 13)
                    prob = pr * p
                    nsirve = sirve if (ja + jb) % 2 == 0 else not sirve
                    if nsa == 2 or nsb == 2:
                        tot[nj] = tot.get(nj, 0) + prob
                        pg += prob if nsa == 2 else 0
                        p3 += prob if nsa + nsb == 3 else 0
                        ptb += prob if ntb else 0
                    else:
                        nuevos.append((nsa, nsb, nj, nsirve, ntb, prob))
            estados = nuevos
    media = sum(k * v for k, v in tot.items())
    return {"hold_a": _juego(pa), "hold_b": _juego(pb), "gana_a": pg, "tres_sets": p3, "tiebreak": ptb,
            "juegos": media, "dist": tot}


def p_mas(dist, linea):
    return sum(v for k, v in dist.items() if k > linea)


def proyeccion(sr_a, sr_b, sup, vel=None):
    """sr_*: dict de saque_resto (corregido por rival). Devuelve la proyección o None."""
    if not sr_a or not sr_b:
        return None
    s = {"hard": "dura", "clay": "tierra", "grass": "hierba"}.get(sup, "dura")
    sa, ra = sr_a.get(f"saque_{s}") or sr_a.get("saque"), sr_a.get(f"resto_{s}") or sr_a.get("resto")
    sb, rb = sr_b.get(f"saque_{s}") or sr_b.get("saque"), sr_b.get(f"resto_{s}") or sr_b.get("resto")
    med = sr_a.get("_media_sup") or 62.0
    if None in (sa, ra, sb, rb):
        return None
    v = vel or 0
    # punto de saque de A = su saque + lo que el resto de B quita o da respecto a la media + velocidad del torneo
    pa = (sa - (rb - (100 - med)) + v) / 100
    pb = (sb - (ra - (100 - med)) + v) / 100
    pa, pb = min(max(pa, 0.40), 0.85), min(max(pb, 0.40), 0.85)
    out = partido(pa, pb)
    out.update(pa=pa, pb=pb)
    return out


# ---------------------------------------------------------------- 1. rivales comunes
def _cuota_juegos(p):
    s = _sets(p[11])
    g, t = sum(a for a, _ in s), sum(a + b for a, b in s)
    return g / t if t else None


def rivales_comunes(fa, fb, hoy, dias=365):
    pa, pb = previos(fa, hoy, dias), previos(fb, hoy, dias)
    ida = {p[6] for p in pa if p[6]}
    idb = {p[6] for p in pb if p[6]}
    comunes = (ida & idb) - {fa.get("id"), fb.get("id")}
    filas = []
    for rid in comunes:
        la = [p for p in pa if p[6] == rid]
        lb = [p for p in pb if p[6] == rid]
        ca = [x for x in (_cuota_juegos(p) for p in la) if x is not None]
        cb = [x for x in (_cuota_juegos(p) for p in lb) if x is not None]
        filas.append({"rid": rid, "rival": la[0][7], "a": la, "b": lb,
                      "ja": sum(ca) / len(ca) if ca else None, "jb": sum(cb) / len(cb) if cb else None})
    filas.sort(key=lambda f: max(f["a"][0][0], f["b"][0][0]), reverse=True)
    dif = [f["ja"] - f["jb"] for f in filas if f["ja"] is not None and f["jb"] is not None]
    return {"filas": filas, "n": len(filas), "dif_juegos": sum(dif) / len(dif) if dif else None,
            "ga": sum(p[10] for f in filas for p in f["a"]), "na": sum(len(f["a"]) for f in filas),
            "gb": sum(p[10] for f in filas for p in f["b"]), "nb": sum(len(f["b"]) for f in filas)}


# ---------------------------------------------------------------- 3. calidad de la forma
def calidad_forma(ficha, hoy, rival_val=None, n=8):
    ps = previos(ficha, hoy, 70)[:n]
    if not ps:
        return None
    vals = [p[8] for p in ps if p[8]]
    gan = [p for p in ps if p[10]]
    mejor = [p for p in ps if p[8] and ficha.get("val") and p[8] > ficha["val"]]
    return {"n": len(ps), "g": len(gan), "media_rival": round(sum(vals) / len(vals)) if vals else None,
            "vs_mejores": (sum(p[10] for p in mejor), len(mejor)), "hoy": rival_val,
            "media_gan": round(sum(p[8] for p in gan if p[8]) / max(1, len([p for p in gan if p[8]]))) if gan else None}


# ---------------------------------------------------------------- 6. cansancio acumulado
def cansancio(ficha, hoy, geo_actual=None, geo_fn=None):
    ps = previos(ficha, hoy, 30)
    d = lambda p: (hoy - _d(p[0])).days
    p14 = [p for p in ps if d(p) <= 14]
    p7 = [p for p in ps if d(p) <= 7]
    min14 = sum(p[13] or 0 for p in p14)
    largos3 = [p for p in ps if d(p) <= 3 and (p[13] or 0) >= 150]
    dias = sorted({d(p) for p in ps if d(p) <= 7})
    seguidos = 0
    for k in range(1, 8):
        if k in dias:
            seguidos += 1
        else:
            break
    km = tz = None
    if ps and geo_actual and geo_fn:
        try:
            g0 = geo_fn(ps[0][1], ps[0][23] if len(ps[0]) > 23 else None)
            if g0 and ps[0][1] != (geo_actual.get("_torneo") or ""):
                import contexto as CX
                km = round(CX.distancia(g0, geo_actual))
                tz = abs((geo_actual.get("lon") or 0) - (g0.get("lon") or 0)) / 15
        except Exception:
            pass
    desde = d(ps[0]) if ps else None
    pts, motivos = 0, []
    h14 = min14 / 60
    pts += min(40, h14 * 4)
    if h14 >= 6:
        motivos.append(f"{h14:.1f} h en pista en 14 días".replace(".", ","))
    if seguidos >= 3:
        pts += 15; motivos.append(f"{seguidos} días seguidos jugando")
    if largos3:
        pts += 15; motivos.append("un partido de 2,5 h o más en los últimos 3 días")
    if km and km >= 5000 and desde is not None and desde <= 4:
        pts += 15; motivos.append(f"viaje de {km:,} km con {desde} días de margen".replace(",", "."))
    if tz and tz >= 5 and desde is not None and desde <= 5:
        pts += 15; motivos.append(f"cambio de unas {round(tz)} h de huso horario")
    return {"indice": round(min(100, pts)), "min14": min14, "n14": len(p14), "n7": len(p7), "seguidos": seguidos,
            "largos3": len(largos3), "km": km, "tz": tz, "dias_sin": desde, "motivos": motivos}


# ---------------------------------------------------------------- 5. sede y condiciones
def base_torneo(nombre):
    return re.sub(r"\s+\d+$", "", (nombre or "").strip()).lower()


def sede(ficha, hoy, torneo):
    """Ediciones anteriores del mismo torneo (misma ciudad) — más de 120 días atrás."""
    b = base_torneo(torneo)
    ps = [p for p in previos(ficha, hoy, 800) if base_torneo(p[1]) == b and (hoy - _d(p[0])).days > 120]
    ed = {}
    for p in ps:
        ed.setdefault(p[0][:4], []).append(p)
    return [{"anio": a, "g": sum(p[10] for p in l), "p": sum(1 - p[10] for p in l), "partidos": l} for a, l in sorted(ed.items(), reverse=True)]


def velocidad(ficha, hoy, vel_hoy):
    """Rendimiento frente al mercado en pistas rápidas / lentas (velocidad propia de cada torneo)."""
    ps = [p for p in previos(ficha, hoy, 730) if p[14] is not None and p[17] is not None]
    def grupo(l):
        if not l:
            return None
        esp = sum(p[14] for p in l) / 100
        return {"n": len(l), "g": sum(p[10] for p in l), "exceso": sum(p[10] for p in l) - esp}
    rap = grupo([p for p in ps if p[17] >= 2])
    len_ = grupo([p for p in ps if p[17] <= -2])
    tipo = None if vel_hoy is None else "rápida" if vel_hoy >= 2 else "lenta" if vel_hoy <= -2 else "media"
    return {"rapida": rap, "lenta": len_, "hoy": tipo}


# ---------------------------------------------------------------- 7. motivación por ranking
CORTES = [  # fecha límite (inclusive) de los rankings que cuentan, y corte aproximado (histórico)
    {"evento": "la previa del Open de Australia 2027", "hasta": "2026-12-21", "hombres": 235, "mujeres": 228},
]


def motivacion_ranking(rank, sexo, hoy):
    try:
        r = int(rank)
    except (TypeError, ValueError):
        return None
    for c in CORTES:
        if hoy.isoformat() <= c["hasta"]:
            corte = c.get(sexo)
            if corte and corte - 30 <= r <= corte + 50:
                dentro = r <= corte
                return {"evento": c["evento"], "corte": corte, "rank": r, "dentro": dentro,
                        "texto": (f"Ranking {r}: ahora mismo entraría en {c['evento']} (corte aproximado ~{corte}) y aún puede perder el sitio"
                                  if dentro else f"Ranking {r}: se juega entrar en {c['evento']} (corte aproximado ~{corte}); esta semana es de las últimas que cuentan")}
    return None


# ---------------------------------------------------------------- calibración de la proyección (backtest_info.py)
@lru_cache(maxsize=1)
def calibracion():
    import json
    from pathlib import Path
    r = Path(__file__).resolve().parent.parent / "datos" / "calibracion_proyeccion.json"
    return json.load(open(r)) if r.exists() else {"juegos": [0, 1], "tres": [0, 1], "tb": [0, 1]}


def calibrar(pr):
    """Ajusta la proyección a lo que pasa de verdad (el modelo puro sobrestima lo igualados que son los partidos)."""
    c = calibracion()
    j = c["juegos"][0] + c["juegos"][1] * pr["juegos"]
    sh = j - pr["juegos"]
    out = dict(pr)
    out["juegos"] = j
    out["tres_sets"] = min(0.95, max(0.02, c["tres"][0] + c["tres"][1] * pr["tres_sets"]))
    out["tiebreak"] = min(0.95, max(0.02, c["tb"][0] + c["tb"][1] * pr["tiebreak"]))
    out["dist"] = {k + sh: v for k, v in pr["dist"].items()}
    return out


@lru_cache(maxsize=1)
def tabla_sr():
    import json
    from pathlib import Path
    return json.load(open(Path(__file__).resolve().parent.parent / "datos" / "saque_resto" / "saque_resto.json", encoding="utf-8"))


def sr_jugador(pid, sexo, sup):
    t = tabla_sr().get(sexo or "hombres", {})
    v = t.get("jugadores", {}).get(pid)
    if not v:
        return None
    d = dict(zip(t["columnas"], v))
    s = {"hard": "dura", "clay": "tierra", "grass": "hierba"}.get(sup, "dura")
    d["_media_sup"] = (t.get("media_superficie") or {}).get(s, 62.0)
    return d


# ---------------------------------------------------------------- 4. perfil del jugador con percentiles
METRICAS = [("saque", "Saque", True), ("resto", "Resto", True), ("p1", "1.er saque", True), ("bps", "Salva breaks", True),
            ("bpc", "Convierte", True), ("tb", "Tie-breaks", True), ("ace", "Aces", True), ("df", "Sin dobles", False)]


def metricas(ficha, hoy, sup=None):
    ps = [p for p in previos(ficha, hoy, 365) if p[16] and p[16][0] is not None]
    if len(ps) < 8:
        return None
    st = [p[16] for p in ps]
    suma = lambda i: sum((s[i] or 0) for s in st)
    tbg = tbt = 0
    for p in previos(ficha, hoy, 365):
        for a, b in _sets(p[11]):
            if a + b == 13:
                tbt += 1; tbg += a > b
    sr = sr_jugador(ficha.get("id"), ficha.get("sexo"), sup) if ficha.get("id") else None
    s_key = {"hard": "dura", "clay": "tierra", "grass": "hierba"}.get(sup or "", None)
    sg = suma(11)
    return {"n": len(ps),
            "saque": (sr.get(f"saque_{s_key}") if sr and s_key else None) or (sr or {}).get("saque") or sum(s[0] for s in st) / len(st),
            "resto": (sr.get(f"resto_{s_key}") if sr and s_key else None) or (sr or {}).get("resto") or sum(s[1] for s in st) / len(st),
            "p1": sum(s[4] or 0 for s in st) / len(st),
            "bps": suma(7) / suma(8) * 100 if suma(8) else None, "bpc": suma(9) / suma(10) * 100 if suma(10) else None,
            "tb": tbg / tbt * 100 if tbt >= 3 else None, "ace": suma(2) / sg if sg else None, "df": suma(3) / sg if sg else None}


@lru_cache(maxsize=4)
def distribuciones(hoy_iso):
    """Valores de todos los jugadores con 8+ partidos en el último año, por sexo (para los percentiles)."""
    import glob, json
    from pathlib import Path
    hoy = date.fromisoformat(hoy_iso)
    D = {"hombres": {k: [] for k, _, _ in METRICAS}, "mujeres": {k: [] for k, _, _ in METRICAS}}
    for r in glob.glob(str(Path(__file__).resolve().parent.parent / "docs" / "jugadores" / "*.json")):
        try:
            f = json.load(open(r, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(f, dict) or f.get("sexo") not in D:
            continue
        m = metricas(f, hoy)
        if not m:
            continue
        for k, _, _ in METRICAS:
            if m.get(k) is not None:
                D[f["sexo"]][k].append(m[k])
    for s in D.values():
        for k in s:
            s[k].sort()
    return D


def percentiles(m, sexo, hoy):
    import bisect
    D = distribuciones(hoy.isoformat()).get(sexo or "hombres", {})
    out = {}
    for k, _, alto in METRICAS:
        v, l = m.get(k), D.get(k) or []
        if v is None or len(l) < 20:
            out[k] = None; continue
        pc = bisect.bisect_left(l, v) / len(l) * 100
        out[k] = round(pc if alto else 100 - pc)
    return out


def escribir_perfiles(hoy):
    """docs/datos/perfiles.json: percentiles de cada jugador (para el radar de las fichas)."""
    import glob, json
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    out = {"metricas": [[k, t] for k, t, _ in METRICAS], "hoy": hoy.isoformat(), "j": {}}
    for r in glob.glob(str(raiz / "docs" / "jugadores" / "*.json")):
        try:
            f = json.load(open(r, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(f, dict) or not f.get("id"):
            continue
        m = metricas(f, hoy)
        if not m:
            continue
        pc = percentiles(m, f.get("sexo"), hoy)
        out["j"][f["id"]] = [m["n"]] + [pc.get(k) for k, _, _ in METRICAS]
    (raiz / "docs" / "datos").mkdir(parents=True, exist_ok=True)
    (raiz / "docs" / "datos" / "perfiles.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    return len(out["j"])
