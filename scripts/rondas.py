"""Pone la ronda (Q1, Q2, 1/16-finals, Semi-finals, Final...) a los partidos que llegan sin ella. Gratis: la deduce de los propios partidos.

La lista diaria del proveedor no trae la ronda, solo si es fase previa (se guarda en datos/etapas.json al descargar). Con eso basta: en el cuadro,
la ronda de un partido es una más que la última que ganó cualquiera de los dos (así salen bien los exentos de primera ronda).
Si tampoco se sabe la fase y el torneo ha terminado, se reconstruye hacia atrás desde la final.
Comprobado con los partidos de 2026 que sí la traían: acierta el 99,3% sabiendo la fase y el 98% hacia atrás
(python scripts/rondas.py --prueba). Los fallos son días con dos rondas por la lluvia."""
import csv
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ETAPAS = RAIZ / "datos" / "etapas.json"
NOMBRE = ["Final", "Semi-finals", "Quarter-finals", "1/8-finals", "1/16-finals", "1/32-finals", "1/64-finals"]
FUERA = ("United Cup", "Davis Cup", "King Cup", "Finals", "Laver", "Olympic", "ATP Cup")   # con grupos: no hay cuadro


def _tam(L, n_cuadro=None):
    """Rondas del cuadro: del cuadro oficial si lo tenemos; si no, por los jugadores que han aparecido (32 si aún no se sabe)."""
    if n_cuadro:
        return n_cuadro.bit_length() - 1
    j = len({r[k] for r in L for k in ("ganador_id", "perdedor_id")})
    return 7 if j > 64 else 6 if j > 32 else 5


def _adelante(L):
    """{match_id: nº de ronda (1 = primera)} jugando hacia delante."""
    u, out = {}, {}
    # el mismo día puede haber dos rondas: primero los partidos de quien luego vuelve a jugar
    dias = defaultdict(list)
    for r in L:
        dias[r["fecha"]].append(r)
    for d in sorted(dias):
        X = dias[d]
        while X:
            libre = [r for r in X if not any(o is not r and (o["ganador_id"] in (r["ganador_id"], r["perdedor_id"])) and _antes(o, r) for o in X)] or X[:]
            for r in libre:
                k = 1 + max(u.get(r["ganador_id"], 0), u.get(r["perdedor_id"], 0))
                out[r["match_id"]] = k
                u[r["ganador_id"]] = k
            X = [r for r in X if r not in libre]
    return out


def _antes(o, r):
    """¿El partido o (de hoy) va antes que r? Sí si su ganador es el que pierde en r; si gana los dos, no hay forma segura de saberlo."""
    if o["ganador_id"] == r["perdedor_id"]:
        return True
    if o["ganador_id"] == r["ganador_id"]:   # ganó dos partidos el mismo día: antes, el de id que ya ordenó la fecha
        return o["match_id"] < r["match_id"]
    return False


def _atras(L, nr):
    """Desde la final: {match_id: ronda} de los partidos del cuadro (los demás son previa)."""
    X = sorted(L, key=lambda r: r["fecha"])
    fin = X[-1]
    if sum(r["fecha"] == fin["fecha"] for r in X) > 1:
        return None
    gan = defaultdict(list)
    for r in X:
        gan[r["ganador_id"]].append(r)
    out, nivel = {fin["match_id"]: nr}, [fin]
    for k in range(nr - 1, 0, -1):
        sig = []
        for r in nivel:
            for j in (r["ganador_id"], r["perdedor_id"]):
                a = [x for x in gan[j] if x["match_id"] not in out and x["fecha"] <= r["fecha"]]
                if a:
                    out[a[-1]["match_id"]] = k
                    sig.append(a[-1])
        nivel = sig
    return out


def ediciones(filas):
    """Partidos agrupados por torneo y edición."""
    G = defaultdict(list)
    for r in sorted(filas, key=lambda r: r["fecha"]):
        if r["tour"] in ("atp", "wta", "challenger-men", "challenger-women") and not any(x in r["torneo"] for x in FUERA):
            G[r["tour"], r["torneo"]].append(r)
    for (tour, _), L in G.items():
        ed = [L[0]]
        for r in L[1:]:
            if (date.fromisoformat(r["fecha"]) - date.fromisoformat(ed[-1]["fecha"])).days > 4:
                yield tour, ed
                ed = []
            ed.append(r)
        yield tour, ed


def deduce(tour, L, etapa, n_cuadro=None, hoy=None):
    """{match_id: ronda} para una edición. `etapa`: {match_id: 1 previa | 0 cuadro}."""
    sabe = [r for r in L if r["match_id"] in etapa]
    if len(sabe) == len(L):
        pre, cua = [r for r in L if etapa[r["match_id"]]], [r for r in L if not etapa[r["match_id"]]]
        nr = _tam(cua, n_cuadro)
        A = _adelante(cua) if cua else {}
    else:
        nr = n_cuadro.bit_length() - 1 if n_cuadro else 5
        if len(L) < 20 or (hoy and (hoy - date.fromisoformat(L[-1]["fecha"])).days < 2):
            return {}
        A = _atras(L, nr)
        if not A or not (n_cuadro or tour.startswith("challenger") or len(L) < 60) or len(A) < 24:
            return {}
        pre, cua = [r for r in L if r["match_id"] not in A], [r for r in L if r["match_id"] in A]
    out = {m: NOMBRE[max(0, nr - k)] for m, k in A.items() if nr - k < 7}
    for m, k in (_adelante(pre) if pre else {}).items():
        out[m] = f"Q{min(k, 3)}"
    return out


def _lee(p, v):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return v


def cuadros_n():
    """[(circuito, inicio, ciudad, tamaño)] de los cuadros oficiales que tengamos."""
    return [("wta" if "wta" in t["k"] else "atp", date.fromisoformat(t["ini"]), t["ciudad"].split(",")[0].lower(), len(t["cuadro"])) for t in _lee(RAIZ / "datos" / "cuadros.json", {}).get("t", {}).values()]


def main():
    rutas = sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]
    P = {}
    for p in rutas:
        with open(p, newline="", encoding="utf-8") as fh:
            P[p] = list(csv.DictReader(fh))
    E, N = _lee(ETAPAS, {}), cuadros_n()
    todas = [r for L in P.values() for r in L]
    n = 0
    for tour, L in ediciones(todas):
        # sin ronda del proveedor: las vacías y las que pusimos nosotros (están en etapas.json)
        if all(r["ronda"] and r["match_id"] not in E for r in L):
            continue
        et = {r["match_id"]: E[r["match_id"]] for r in L if r["match_id"] in E}
        et.update({r["match_id"]: int(r["ronda"][:1] == "Q" and r["ronda"][:3] != "Qua") for r in L if r["ronda"] and r["match_id"] not in E})
        tam = next((x for s, d, c, x in N if s == tour and c in L[0]["torneo"].lower() and abs((d - date.fromisoformat(L[-1]["fecha"])).days) <= 16), None)
        D = deduce(tour, L, et, tam, date.today())
        for r in L:
            if (not r["ronda"] or r["match_id"] in E) and D.get(r["match_id"]) and r["ronda"] != D[r["match_id"]]:
                r["ronda"] = D[r["match_id"]]
                n += 1
    for p, L in P.items():
        if L:
            with open(p, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(L[0]))
                w.writeheader()
                w.writerows(L)
    print(f"Rondas: {n} puestas; sin ronda quedan {sum(not r['ronda'] and not any(x in r['torneo'] for x in FUERA) for r in todas)}")


def prueba():
    from collections import Counter
    F = [r for p in sorted((RAIZ / "datos" / "partidos").glob("202[56]*.csv")) for r in csv.DictReader(open(p, encoding="utf-8"))]
    F = [r for r in F if "2025-02" <= r["fecha"][:7] <= "2026-11"]
    for modo in ("fase", "atras", "a medias"):
        C, mal = Counter(), Counter()
        for tour, L in ediciones(F):
            if any(not r["ronda"] for r in L):
                continue
            v = {r["match_id"]: r["ronda"] for r in L}
            et = {m: int(x[0] == "Q" and x[:3] != "Qua") for m, x in v.items()}
            if modo == "a medias":   # torneo sin terminar: solo hasta cuatro días antes del final
                corte = (date.fromisoformat(L[-1]["fecha"]) - timedelta(days=4)).isoformat()
                L = [r for r in L if r["fecha"] <= corte]
                if not L:
                    continue
            jug = max(int(x[2:x.index("-")]) if x.startswith("1/") else 4 for x in v.values()) * 2
            D = deduce(tour, L, {} if modo == "atras" else et, jug if tour in ("atp", "wta") else None)
            for r in L:
                m = r["match_id"]
                k = "sin" if m not in D else "bien" if D[m] == v[m] else "MAL"
                C[k] += 1
                if k == "MAL":
                    mal[L[0]["torneo"], tour, L[0]["fecha"][:4]] += 1
        print(modo, dict(C), mal.most_common(6))


if __name__ == "__main__":
    prueba() if "--prueba" in sys.argv else main()
