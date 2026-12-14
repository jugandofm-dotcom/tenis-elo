"""Perfil de rendimiento de cada jugador frente a lo que esperaban las casas.

Para cada partido con cuota de cierre, "exceso" = ganó (1/0) menos la probabilidad que daban las casas.
Sumado sobre un grupo de partidos: cuántas victorias más (o menos) de las esperadas consiguió.
"""
import glob, json
from datetime import date, timedelta
from pathlib import Path

import contexto as CX

RAIZ = Path(__file__).resolve().parent.parent
_medias = None
_sr = None
_manos = None


def manos():
    """{id: 'L'|'R'} de datos/manos.json (ver scripts/manos.py)."""
    global _manos
    if _manos is None:
        try:
            _manos = json.loads((RAIZ / "datos" / "manos.json").read_text(encoding="utf-8"))["manos"]
        except Exception:
            _manos = {}
    return _manos


def _ps(ficha, hoy, dias=730):
    return [p for p in ficha["partidos"] if p[12] != "walkover" and 0 < (hoy - date.fromisoformat(p[0])).days <= dias]


def exceso(ps):
    v = [(p[10] - p[14] / 100) for p in ps if p[14] is not None]
    return (len(v), sum(v), sum(p[14] for p in ps if p[14] is not None) / 100 / len(v) if v else None,
            sum(p[10] for p in ps if p[14] is not None) / len(v) if v else None)


def _indoor(p):
    return str(p[4]) == "True"


def _alt(p):
    g = CX.geo(p[1], CX.pais_de_torneo(p[1]))
    return (g or {}).get("alt") or 0


def condiciones(ficha, hoy, sup, indoor, alt, en_casa_pais):
    """Filas (etiqueta, n, exceso, ganadas %, esperadas %) para las condiciones de este partido."""
    ps = _ps(ficha, hoy)
    filas = [("Todos sus partidos (2 años)", ps)]
    nom_sup = {"hard": "pista dura", "clay": "tierra", "grass": "hierba"}.get(sup, sup)
    filas.append((f"En {nom_sup}", [p for p in ps if p[3] == sup]))
    filas.append(("En pista cubierta" if indoor else "Al aire libre", [p for p in ps if _indoor(p) == bool(indoor)]))
    if alt and alt >= 800:
        filas.append(("En altura (más de 800 m)", [p for p in ps if _alt(p) >= 800]))
    if en_casa_pais:
        filas.append(("Jugando en su país", [p for p in ps if CX.pais_de_torneo(p[1]) == en_casa_pais]))
    filas.append(("Como favorito", [p for p in ps if p[14] is not None and p[14] >= 50]))
    filas.append(("Como no favorito", [p for p in ps if p[14] is not None and p[14] < 50]))
    out = []
    for et, l in filas:
        n, ex, esp, real = exceso(l)
        if n:
            out.append((et, n, ex, real, esp))
    return out


def detalles(ficha, hoy):
    """Primer partido del torneo frente a rondas avanzadas, y la semana después de una final o un título."""
    ps = _ps(ficha, hoy)
    asc = sorted(ps, key=lambda p: p[0])
    primero, resto, resaca = [], [], []
    vistos = {}
    for i, p in enumerate(asc):
        clave = (p[1], p[0][:7])
        prev = asc[i - 1] if i else None
        if prev and prev[1] == p[1] and (date.fromisoformat(p[0]) - date.fromisoformat(prev[0])).days <= 10:
            resto.append(p)
        else:
            primero.append(p)
            # ¿el torneo anterior acabó en final (ganada o perdida) hace menos de 10 días?
            if prev and (prev[5] or "") == "Final" and (date.fromisoformat(p[0]) - date.fromisoformat(prev[0])).days <= 10:
                resaca.append(p)
    out = []
    for et, l in (("Primer partido de cada torneo", primero), ("Rondas siguientes del torneo", resto),
                  ("Torneo justo después de jugar una final", resaca)):
        n, ex, esp, real = exceso(l)
        if n:
            out.append((et, n, ex, real, esp))
    return out


def medias_presion():
    """Medias de break points salvados y convertidos por circuito (de todas las fichas, último año)."""
    global _medias
    if _medias is not None:
        return _medias
    ruta = RAIZ / "datos" / "medias_presion.json"
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if d.get("fecha") == date.today().isoformat():
            _medias = d["medias"]
            return _medias
    except Exception:
        pass
    acc = {}
    hoy = date.today()
    for fn in glob.glob(str(RAIZ / "docs" / "jugadores" / "*.json")):
        if fn.endswith("indice.json"):
            continue
        f = json.load(open(fn, encoding="utf-8"))
        for p in f["partidos"]:
            st = p[16] if len(p) > 16 else None
            if not st or (hoy - date.fromisoformat(p[0])).days > 365:
                continue
            a = acc.setdefault(p[2], [0, 0, 0, 0])
            a[0] += st[7] or 0; a[1] += st[8] or 0; a[2] += st[9] or 0; a[3] += st[10] or 0
    _medias = {k: {"salvados": v[0] / v[1] if v[1] else None, "convertidos": v[2] / v[3] if v[3] else None} for k, v in acc.items()}
    ruta.write_text(json.dumps({"fecha": hoy.isoformat(), "medias": _medias}), encoding="utf-8")
    return _medias


def presion(ficha, hoy):
    """Break points salvados y convertidos en el último año, y la media de su circuito."""
    ps = [p for p in _ps(ficha, hoy, 365) if len(p) > 16 and p[16]]
    if not ps:
        return None
    s = [sum((p[16][i] or 0) for p in ps) for i in (7, 8, 9, 10)]
    tour = max({p[2] for p in ps}, key=lambda t: sum(1 for p in ps if p[2] == t))
    m = medias_presion().get(tour, {})
    return {"salvados": (s[0], s[1], m.get("salvados")), "convertidos": (s[2], s[3], m.get("convertidos")), "n": len(ps)}


def _tabla_sr():
    global _sr
    if _sr is None:
        _sr = json.load(open(RAIZ / "datos" / "saque_resto" / "saque_resto.json", encoding="utf-8"))
    return _sr


def vs_tipo_rival(ficha, hoy):
    """Rendimiento frente a lo esperado contra grandes sacadores y contra grandes restadores (cuarto superior de su circuito)."""
    sr = _tabla_sr().get(ficha.get("sexo") or "hombres", {}).get("jugadores", {})
    if not sr:
        return []
    saques = sorted(v[0] for v in sr.values() if v and v[0])
    restos = sorted(v[1] for v in sr.values() if v and v[1])
    if not saques or not restos:
        return []
    c_s, c_r = saques[int(len(saques) * 0.75)], restos[int(len(restos) * 0.75)]
    ps = _ps(ficha, hoy)
    sac = [p for p in ps if (sr.get(p[6]) or [0, 0])[0] >= c_s]
    res = [p for p in ps if (sr.get(p[6]) or [0, 0])[1] >= c_r]
    m = manos()
    zur = [p for p in ps if m.get(p[6]) == "L"]
    out = []
    for et, l in (("Contra grandes sacadores", sac), ("Contra grandes restadores", res), ("Contra zurdos", zur)):
        n, ex, esp, real = exceso(l)
        if n:
            out.append((et, n, ex, real, esp))
    return out
