"""En qué torneos está inscrito cada jugador (cuadro, previa, reserva, invitado, baja) y categoría de los torneos de la temporada.

Fuente: ticktocktennis.com (listas de inscritos de ATP, Challenger, WTA, WTA 125 e ITF; se actualiza a diario). Se lee como mucho dos veces al día.
Salida: datos/inscritos.json {"hecho", "torneos": [[lunes, nombre, categoría, pista, sexo]], "j": {id: [[índice, estado, puesto, ranking protegido]]}, "bajas": [[día, id, torneo, lunes]]}
        datos/categorias.json (se va completando)."""
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from nombres_web import Casa
from ranking import llano, lunes

RAIZ = Path(__file__).resolve().parent.parent
SAL, CAT = RAIZ / "datos" / "inscritos.json", RAIZ / "datos" / "categorias.json"
URL = "https://www.ticktocktennis.com/"
MES = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
PISTA = {"hardcourt": "dura", "claycourt": "tierra", "grasscourt": "hierba", "hard": "dura", "clay": "tierra", "grass": "hierba", "indoor": "cubierta", "indoor hardcourt": "cubierta", "indoor hard": "cubierta"}
CL = r"(name|main|wc|qual|qnext|cancelled|pdfLinks|mainPdf|qualPdf|draws|label|url|note|text|link|status)"


def baja(p):
    r = urllib.request.Request(URL + p, headers={"User-Agent": "tenis-elo (uso personal; github.com/jugandofm-dotcom/tenis-elo)"})
    with urllib.request.urlopen(r, timeout=40) as x:
        return x.read().decode("utf-8")


def semanas(t, hoy):
    """[(lunes, {grupo: [torneos]})]"""
    out = []
    for m in re.finditer(r"//\s*WEEK\s+\d+\s*-\s*(\w{3})\w*\s+(\d+)\s*\n\s*(?:atp|wta)Data\.week\d\s*=\s*", t):
        o = t[m.end():]
        o = o[:re.search(r"\};\s*\n", o).start() + 1]
        o = re.sub(r"([{,]\s*)" + CL + r"\s*:", r'\1"\2":', o)
        o = re.sub(r",(\s*[\]}])", r"\1", o)
        try:
            d = json.loads(o)
        except ValueError as ex:
            print("Aviso inscritos: semana ilegible", m.group(1), m.group(2), str(ex)[:80])
            continue
        f = min((date(y, MES[m.group(1)], int(m.group(2))) for y in (hoy.year - 1, hoy.year, hoy.year + 1)), key=lambda x: abs((x - hoy).days))
        out.append((lunes(f), d))
    return out


def cat_de(grupo, nombre):
    m = re.search(r"\(CH (\d+)\)", nombre)
    if m:
        return "CH-" + m.group(1)
    m = re.match(r"([MW]\d+)", nombre)
    if m:
        return m.group(1)
    return {"gs": "GS", "finals": "Finals"}.get(grupo) or re.sub(r"\D", "", grupo)


def main():
    hoy = datetime.now(timezone.utc).date()
    try:
        antes = json.loads(SAL.read_text(encoding="utf-8"))
        if "--ya" not in sys.argv and datetime.now(timezone.utc) - datetime.fromisoformat(antes["hecho"]) < timedelta(hours=10):
            return
    except (OSError, ValueError, KeyError):
        antes = {}
    try:
        cats = json.loads(CAT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cats = {}
    T, J, sin = [], {}, 0
    for sx, p, s in (("hombres", "atp", "h"), ("mujeres", "wta", "m")):
        casa = Casa(sx)
        for lun, g in semanas(baja(p), hoy):
            for grupo, L in g.items():
                for x in L:
                    nom, _, su = x["name"].rpartition(" - ")
                    nom = nom or x["name"]
                    c = "UC" if "United Cup" in nom else cat_de(grupo, nom)
                    nom = re.sub(r"\s*\((CH|WTA|ATP)[^)]*\)", "", nom).strip()
                    if x.get("cancelled"):
                        continue
                    if c.startswith("CH") or c in ("250", "500", "1000", "125"):
                        cats.setdefault(f"{s}|{lun}|{llano(nom)}", c)
                    vis = {}
                    for k, est in (("main", "cuadro"), ("wc", "invitado"), ("qual", "previa"), ("qnext", "reserva")):
                        for i, y in enumerate(x.get(k) or [], 1):
                            j = casa.busca(y[1], y[0] if isinstance(y[0], int) else None)
                            if not j:
                                sin += 1
                                continue
                            e = "baja" if "W" in y[3:] else "invitado" if "WC" in y[3:] else est
                            if j not in vis or vis[j][0] in ("baja", "reserva"):
                                vis[j] = (e, i, int("PR" in y[3:]))
                    if vis:
                        T.append([lun.isoformat(), nom, c, PISTA.get(su.lower().strip(), su.lower()), s])
                        for j, (e, i, pr) in vis.items():
                            J.setdefault(j, []).append([len(T) - 1, e, i, pr])
    if len(J) < 200:
        print("Aviso inscritos: la página ha cambiado o viene vacía; se deja lo de antes")
        return
    # bajas: estaba dentro y ya no, o ahora sale tachado
    BA = [b for b in antes.get("bajas", []) if b[3] >= (hoy - timedelta(21)).isoformat()]
    ya = {(b[1], b[2], b[3]) for b in BA}
    hoyT = {(t[0], t[1], t[4]) for t in T}
    est = {(j, T[x[0]][1], T[x[0]][0]): x[1] for j, L in J.items() for x in L}
    for j, L in antes.get("j", {}).items():
        for x in L:
            t = antes["torneos"][x[0]]
            k = (j, t[1], t[0])
            if x[1] in ("cuadro", "previa", "invitado") and t[0] >= lunes(hoy).isoformat() and (t[0], t[1], t[4]) in hoyT and est.get(k, "baja") == "baja" and k not in ya and not re.match(r"[MW]\d", t[2]):
                BA.append([hoy.isoformat(), *k])
    for (j, n, l), e in est.items():
        if e == "baja" and not re.match(r"[MW]\d", n) and (j, n, l) not in ya and not any(b[1:] == [j, n, l] for b in BA):
            BA.append([None if not antes else hoy.isoformat(), j, n, l])
    SAL.write_text(json.dumps({"hecho": datetime.now(timezone.utc).isoformat(timespec="seconds"), "torneos": T, "j": J, "bajas": BA}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    try:   # ranking oficial de la semana, 1.000 primeros de cada circuito
        t = baja("players")
        d, _ = json.JSONDecoder().raw_decode(t[t.index("const data = ") + 13:])
        of = {}
        for k, sx in (("atp", "hombres"), ("wta", "mujeres")):
            casa = Casa(sx)
            for a in d[k + "_players"] + d.get(k + "_more", []):
                j = casa.busca(a[1], a[0])
                if j and j not in of:
                    of[j] = a[0]
        if len(of) > 900:
            (RAIZ / "datos" / "oficial.json").write_text(json.dumps({"hecho": datetime.now(timezone.utc).isoformat(timespec="seconds"), "j": of}, separators=(",", ":")), encoding="utf-8")
            print("Ranking oficial:", len(of), "jugadores")
    except Exception as ex:
        print("Aviso inscritos: ranking oficial no leído:", type(ex).__name__, ex)
    try:   # calendario de la temporada: semana, ciudad y categoría
        q = baja("draws")
        a = int(re.search(r"(20\d\d) Season", q).group(1))
        p1 = date(a, 1, 1)
        p1 += timedelta((7 - p1.weekday()) % 7)
        for n in ("atpEvents", "atpChallengers", "wtaEvents"):
            i = q.index("const " + n)
            for w, _, c, ci, _ in re.findall(r'\["(\d+)","((?:[^"\\]|\\.)*)","([^"]*)","([^"]*)","([^"]*)"', q[i:q.index("const ", i + 10)]):
                if c.startswith("CH-") or c in ("250", "500", "1000", "125"):
                    for x in ci.split(",")[0].split("/"):
                        cats[f"{'m' if n == 'wtaEvents' else 'h'}|{p1 + timedelta(7 * (int(w) - 1))}|{llano(x)}"] = c
    except Exception as ex:
        print("Aviso inscritos: calendario no leído:", type(ex).__name__, ex)
    lim = (hoy - timedelta(420)).isoformat()
    CAT.write_text(json.dumps({k: v for k, v in sorted(cats.items()) if k.split("|")[1] >= lim}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"Inscritos: {len(T)} torneos, {len(J)} jugadores nuestros, {sin} nombres sin ficha, {len(BA)} bajas")


if __name__ == "__main__":
    main()
