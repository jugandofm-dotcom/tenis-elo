"""Empareja nombres completos («Juan Carlos Martín Manzano») con los nuestros («Martin Manzano J. C.»)."""
import json
from collections import defaultdict
from pathlib import Path

from ranking import llano

RAIZ = Path(__file__).resolve().parent.parent


class Casa:
    def __init__(s, sexo):
        s.k = defaultdict(list)
        for x in json.loads((RAIZ / "docs" / "jugadores" / "indice.json").read_text(encoding="utf-8"))["jugadores"]:
            if x[3] != sexo:
                continue
            p = llano(x[1]).split()
            n = next((i for i, w in enumerate(p) if i and len(w) <= 3 and "." in x[1].split()[min(i, len(x[1].split()) - 1)]), len(p))
            ap, ini = p[:n], p[n:]
            if ap:
                s.k[ap[-1]].append((ap, ini, x[0], int(x[5]) if str(x[5] or "").isdigit() else None))

    def busca(s, nombre, rank=None):
        w = llano(nombre).split()
        c = []
        for u in set(w):
            for ap, ini, j, r in s.k.get(u, ()):
                if not all(a in w for a in ap):
                    continue
                resto = [x for x in w if x not in ap]
                if ini and not (resto and resto[0].startswith(ini[0][:3] if len(ini[0]) > 1 else ini[0])):
                    continue
                c.append((-len(ap), abs((r or 1500) - rank) if rank else 0, j))
        c.sort()
        if not c or (len(c) > 1 and c[0][:2] == c[1][:2]):
            return None
        return c[0][2] if not rank or c[0][1] < 700 or rank > 600 else None
