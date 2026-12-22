"""Dobles de los últimos días, solo como información física: quién jugó anoche, cuánto y quién se retiró.

No entran en el Elo ni en la forma. Guarda datos/dobles.json: {id: {f, fin, t, du, e, res, g, p, gn, pn}}
(g/p = ids de la pareja que ganó/perdió; e = completo | retirada | walkover | baja). Unos 0,0013 $ por llamada.
Uso: APIFY_TOKEN=... python scripts/dobles.py
"""
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from descargar import TOURS, ESTADOS  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "dobles.json"
DIAS = 12


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _pal(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {x for x in re.split(r"[^a-z]+", s) if len(x) > 2}


def fila(r):
    pj = {k: [(p.get("playerId"), p.get("name")) for p in (r.get(k) or {}).get("players") or []] for k in ("player1", "player2")}
    if not all(len(v) == 2 for v in pj.values()):
        return None
    e = ESTADOS.get(r.get("status"))
    gana = r.get("winner")
    if e and gana in pj:
        pierde = "player2" if gana == "player1" else "player1"
    elif r.get("status") == "cancelled" and "withdr" in (r.get("note") or "").lower():
        # "Rincon Daniel, Sanchez Quilez Alejo - withdrawn.": la pareja que se da de baja
        n = _pal(r["note"])
        q = [k for k, v in pj.items() if all(_pal(nom) & n for _, nom in v)]
        if len(q) != 1:
            return None
        e, pierde = "baja", q[0]
        gana = "player2" if pierde == "player1" else "player1"
    else:
        return None
    fin = r.get("endTime")
    du = r.get("durationMinutes")
    du = du if isinstance(du, (int, float)) and 10 <= du <= 300 else None
    if not fin and r.get("startTime"):
        fin = (datetime.fromisoformat(r["startTime"].replace("Z", "+00:00")) + timedelta(minutes=du or 0)).isoformat()
    ids = lambda k: [x[0] for x in pj[k]]
    nom = lambda k: [x[1] for x in pj[k]]
    return {"f": r.get("date"), "fin": fin, "t": r.get("tournament"), "du": du, "e": e, "res": r.get("score"),
            "g": ids(gana), "p": ids(pierde), "gn": nom(gana), "pn": nom(pierde)}


def de(jid, ini, datos):
    """Dobles de un jugador antes de `ini` (datetime con zona): [(horas antes, fila, ganó, compañero)] de los últimos 5 días."""
    out = []
    for x in datos.values():
        lado = "g" if jid in x["g"] else "p" if jid in x["p"] else None
        if not jid or not lado or not x.get("fin"):
            continue
        h = (ini - datetime.fromisoformat(x["fin"].replace("Z", "+00:00"))).total_seconds() / 3600
        if 0 < h <= 120:
            out.append((h, x, lado == "g", next((n for i, n in zip(x[lado], x[lado + "n"]) if i != jid), "")))
    return sorted(out, key=lambda z: z[0])


def main():
    if "APIFY_TOKEN" not in os.environ:
        sys.exit("Falta APIFY_TOKEN")
    import itf
    d = itf.apify({"mode": "matches", "dateFrom": "-2", "dateTo": "today", "tours": TOURS, "matchType": "doubles", "status": "all",
                   "includeStatistics": False, "includeOdds": False, "includeH2H": False, "maxItems": 1500})
    t = leer()
    t.update({r["matchId"]: f for r in d if (f := fila(r))})
    lim = (datetime.now(timezone.utc).date() - timedelta(days=DIAS)).isoformat()
    t = {k: v for k, v in sorted(t.items()) if (v.get("f") or "") >= lim}
    RUTA.write_text(json.dumps(t, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Dobles: {len(d)} recibidos, {len(t)} guardados de los últimos {DIAS} días")


if __name__ == "__main__":
    main()
