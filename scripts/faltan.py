"""Vigila que no se nos escape ningún torneo: compara el calendario (datos/categorias.json) con los partidos guardados.
Mira los que empezaron hace entre 4 y 24 días. Lo que falte queda en datos/faltan.json y sale una vez en el mensaje de la mañana.
--todo repasa todo el año."""
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ranking as RK  # noqa: E402

RUTA = RAIZ / "datos" / "faltan.json"
ALIAS = {"bangkok": "nonthaburi", "bad rappenau": "heilbronn", "manacor": "mallorca", "s hertogenbosch": "hertogenbosch", "genoa": "genova", "saint": "st", "seville": "sevilla", "florence": "firenze", "prague": "praga", "queen s": "london"}


def nombre(s):
    s = re.sub(r"( \d+| ch| open| qualifying)+$", "", re.sub(r"\s+", " ", RK.llano(s))).strip()
    for a, b in ALIAS.items():
        s = re.sub(rf"\b{a}\b", b, s)
    return s


def igual(a, b):
    A, B = {w for w in a.split() if len(w) > 3}, {w for w in b.split() if len(w) > 3}
    return a == b or bool(A & B) or SequenceMatcher(None, a, b).ratio() >= .8


def busca(desde, hasta):
    P = defaultdict(set)
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv")):
        if p.stem < (desde - timedelta(40)).isoformat()[:7]:
            continue
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                P[r["tour"]].add((nombre(r["torneo"]), r["fecha"]))
    out = []
    for k, c in json.loads((RAIZ / "datos" / "categorias.json").read_text(encoding="utf-8")).items():
        s, l, n = k.split("|")
        l = date.fromisoformat(l)
        if not desde <= l <= hasta or not (c in ("1000", "500", "250", "125", "GS") or c.startswith("CH")) or "qualifying" in n:
            continue
        tour = ("challenger-men" if c.startswith("CH") else "atp") if s == "h" else ("challenger-women" if c == "125" else "wta")
        a, b, m = (l - timedelta(3)).isoformat(), (l + timedelta(14 if c in ("GS", "1000") else 7)).isoformat(), nombre(n)
        if not any(a <= f <= b and igual(m, x) for x, f in P[tour]):
            out.append([l.isoformat(), n.title(), c, tour])
    return sorted(out)


def main():
    hoy = date.today()
    if "--todo" in sys.argv:
        for x in busca(date(hoy.year, 1, 1) - timedelta(4), hoy - timedelta(4)):
            print(*x)
        return
    F = busca(hoy - timedelta(24), hoy - timedelta(4))
    try:
        avisado = json.loads(RUTA.read_text(encoding="utf-8")).get("avisado", [])
    except (OSError, ValueError):
        avisado = []
    RUTA.write_text(json.dumps({"faltan": F, "avisado": avisado[-60:]}, ensure_ascii=False), encoding="utf-8")
    print(f"Aviso torneos: faltan {len(F)} torneos: " + "; ".join(f"{x[1]} ({x[2]}, {x[0]})" for x in F) if F else "Torneos: no falta ninguno de las últimas semanas")


if __name__ == "__main__":
    main()
