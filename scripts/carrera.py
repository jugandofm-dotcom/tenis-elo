"""Historial de carrera de cada jugador hasta el 31-12-2024 (desde 2025 ya están nuestros partidos) y puntos ITF de ene-may 2026.
Se hace UNA vez: python scripts/carrera.py /ruta/tennis-sackmann-archive  ->  datos/carrera.json y datos/puntos_itf.json
Fuente: Jeff Sackmann / Tennis Abstract (CC BY-NC-SA 4.0), copia de github.com/Aneeshers/tennis-sackmann-archive."""
import csv
import glob
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import ranking as RK
from nombres_web import Casa

RAIZ = Path(__file__).resolve().parent.parent
SUP = {"Hard": "d", "Clay": "t", "Grass": "h", "Carpet": "d"}
ORD = {"RR": 0, "BR": 0, "R128": 1, "R64": 2, "R32": 3, "R16": 4, "QF": 5, "SF": 6, "F": 7}


def nivel(l):
    """g = Grand Slam, t = circuito, c = challenger / WTA 125 / W100-W75, i = ITF"""
    return "g" if l == "G" else "t" if l in ("M", "A", "F", "O", "PM", "P", "I", "T1", "T2", "T3", "T4", "T5") else "c" if l == "C" else "x" if l in ("D", "BJK") else "i"


ALIAS = {"roland garros": "french open", "us open": "us open", "canada": "canada", "montreal": "canada", "toronto": "canada", "queen s club": "london", "s hertogenbosch": "hertogenbosch",
         "monte carlo": "monte carlo", "rosmalen": "hertogenbosch", "st petersburg": "st petersburg"}


def sede(t):
    n = RK.llano(re.sub(r"^[MW]\d+\+?H?\s", "", t or ""))
    n = re.sub(r"\b(masters|ch|tour|wta|atp|indoors?)\b|\s\d+$", "", n).strip()
    n = re.sub(r"\s+", " ", re.sub(r"\s\d+$", "", n))
    return ALIAS.get(n, n)


def main(ruta):
    out, itf = {}, defaultdict(list)
    for sx, d in (("hombres", "atp"), ("mujeres", "wta")):
        casa = Casa(sx)
        info = {r["player_id"]: r for r in csv.DictReader(open(f"{ruta}/{d}/{d}_players.csv", encoding="utf-8", errors="replace"))}
        ult, L = {}, []
        for f in sorted(glob.glob(f"{ruta}/{d}/{d}_matches_*.csv")):
            if not re.search(r"matches_(?:qual_chall_|qual_itf_|futures_)?20(0[4-9]|1\d|2\d)\.csv$", f):
                continue
            for r in csv.DictReader(open(f, encoding="utf-8", errors="replace")):
                L.append(r)
                for s in ("winner", "loser"):
                    i = r[s + "_id"]
                    if i not in ult or r["tourney_date"] >= ult[i][0]:
                        ult[i] = (r["tourney_date"], r[s + "_name"], r[s + "_rank"])
        mapa, usado = {}, {}
        for i, (f, n, rk) in ult.items():
            if f < "20230101":
                continue
            j = casa.busca(n, int(float(rk)) if rk else None)
            if j and (j not in usado or usado[j][0] < f):
                if j in usado:
                    mapa.pop(usado[j][1], None)
                usado[j] = (f, i); mapa[i] = j
        P = {i: {"sup": {k: [0, 0] for k in "dth"}, "niv": defaultdict(lambda: [0, 0]), "tit": defaultdict(int), "fin": defaultdict(int), "s": {}, "a": []} for i in mapa}
        T26 = defaultdict(list)
        for r in L:
            if r["tourney_date"] >= "20260101":
                if re.match(r"[MW]\d", r["tourney_name"]) and not r["round"].startswith("Q9"):
                    T26[r["tourney_id"]].append(r)
                continue
            if r["tourney_date"] >= "20241229" and not re.match(r"[MW]\d", r["tourney_name"]):
                continue
            if r["score"] in ("", "W/O") or r["tourney_date"] >= "20250101":
                continue
            nv, rd = nivel(r["tourney_level"]), r["round"]
            for s, g in (("winner", 1), ("loser", 0)):
                p = P.get(r[s + "_id"])
                if not p:
                    continue
                k = SUP.get(r["surface"])
                if k:
                    p["sup"][k][1 - g] += 1
                p["niv"][nv][1 - g] += 1
                if rd == "F":
                    (p["tit"] if g else p["fin"])[nv] += 1
                if nv in "gtc":
                    x = p["s"].setdefault(sede(r["tourney_name"]) + "|" + ("c" if nv == "c" else "t"), [0, 0, -1, 0, set()])
                    x[1 - g] += 1; x[4].add(r["tourney_date"][:4])
                    o = 8 if rd == "F" and g else ORD.get(rd, -1)
                    if o >= x[2]:
                        x[3] = int(r["tourney_date"][:4]); x[2] = o
        mej = {}
        for f in sorted(glob.glob(f"{ruta}/{d}/{d}_rankings_*.csv")):
            for r in csv.reader(open(f, encoding="utf-8", errors="replace")):
                if len(r) >= 3 and r[2] in mapa and r[1].isdigit():
                    n = int(r[1])
                    if r[2] not in mej or n < mej[r[2]][0]:
                        mej[r[2]] = (n, r[0])
        for i, j in mapa.items():
            p, q = P[i], info.get(i, {})
            out[j] = {"n": (q.get("dob") or "").split(".")[0], "h": int(float(q["height"])) if q.get("height") else None, "m": q.get("hand"), "r": mej.get(i),
                      "sup": p["sup"], "niv": dict(p["niv"]), "tit": dict(p["tit"]), "fin": dict(p["fin"]),
                      "s": {k: [x[0], x[1], x[2], x[3], len(x[4]), int(max(x[4]))] for k, x in p["s"].items() if x[0] + x[1] >= 1 and x[2] >= 0 or x[0] + x[1] >= 3}}
        tab, tq = (RK.M, RK.MQ) if d == "wta" else (RK.H, {})
        for L2 in T26.values():
            c = re.match(r"([MW]\d+)", L2[0]["tourney_name"]).group(1)
            if c not in tab:
                continue
            u = {}
            for r in L2:
                for s, g in (("winner", 1), ("loser", 0)):
                    if r[s + "_id"] in mapa:
                        u.setdefault(r[s + "_id"], []).append((ORD.get(r["round"], -1), g, r["round"], int(float(r["draw_size"] or 32))))
            f0 = L2[0]["tourney_date"]
            fin = date(int(f0[:4]), int(f0[4:6]), int(f0[6:])) + timedelta(6)
            for i, x in u.items():
                o, g, rd, _ = max(x)
                q = [z for z in x if z[0] < 0]
                if o == 7 and g:
                    pts = tab[c][0]
                elif o >= 1:
                    d_ = 7 - o - g
                    pts = tab[c][1 + d_] if 1 + d_ < len(tab[c]) else 0
                else:
                    pts = 0
                if q and c in tq:
                    pts += tq[c][0] if o >= 1 or max(q)[1] else 0
                if pts:
                    itf[mapa[i]].append([c, L2[0]["tourney_name"], fin.isoformat(), pts, rd if not (o == 7 and g) else "W"])
        print(sx, len(mapa), "jugadores emparejados de", len(ult))
    (RAIZ / "datos" / "carrera.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (RAIZ / "datos" / "puntos_itf.json").write_text(json.dumps(itf, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
