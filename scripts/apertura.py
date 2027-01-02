"""🆕 Recién abierta: el único aviso que suena desde el 2 de enero de 2027.

La previsión (prevision.py) acierta hacia dónde va la cuota, pero eso solo paga si se entra al abrir. Con los 22.423 partidos de 2026 y entrenando solo con lo
anterior (analisis/todo2026.py), con 1+ pts previstos, cuota x previsión >= 1 y sin cuotas raras: en Betway, 1.340 apuestas, +5,8% de valor al cierre y 81% de
dirección; en la mejor casa, 3.150, +3,8% y 71%. Entrando al cierre, la misma regla da -0,8%. Minuto a minuto (Betway España, 27 casos) solo 10 cuotas existían
de verdad; a la hora quedaban 8 y a las cuatro horas, 4. Por eso se mira cada 15 minutos y solo se avisa de partidos que se ven desde hace menos de FRESCO.

python scripts/apertura.py   -> mira los partidos de mañana (una consulta de Apify) y apunta los avisos. Lo lanza el rastreo (TOCA abre)."""
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
RUTA = RAIZ / "datos" / "aperturas.json"
TOURS = ("atp", "wta", "challenger-men", "challenger-women")
PREVE, RARA, FRESCO = .01, 1.1, timedelta(minutes=120)
T = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))


def busca(bruto, ahora, crudo, leer, apunta=None, completa=False):
    """Añade a crudo los avisos nuevos y retira los que ya no valen. Devuelve cuántos nuevos."""
    import prevision as PV
    from combinar import info, torneo
    nombre = lambda r, i: (r.get(f"player{i}") or {}).get("name") or r.get(f"player{i}Name")
    try:
        est = json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        est = None
    vis = {k: v for k, v in (est or {}).get("v", {}).items() if T(v[1]) > ahora - timedelta(hours=6)}
    P = [r for r in bruto if r.get("tour") in TOURS and r.get("startTime") and T(r["startTime"]) > ahora + timedelta(minutes=20) and (r.get("odds") or {}).get("bookmakers")]
    for r in P:   # la primera vez que lo vemos con cuotas; lo que ya estaba abierto al estrenar esto no cuenta como nuevo
        if r["matchId"] not in vis:
            vis[r["matchId"]] = [ahora.isoformat() if est is not None else None, r["startTime"]]
    ap = {r["matchId"]: [r["odds"]["player1OpeningAverage"], r["odds"]["player2OpeningAverage"]] for r in P
          if r["odds"].get("player1OpeningAverage") and r["odds"].get("player2OpeningAverage")}
    prev = PV.leer()
    if set(ap) - set(prev):
        try:
            vistos = json.loads((RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            vistos = {}
        prev = PV.actualizar(list({**{r["matchId"]: r for r in P}, **{k: v for k, v in vistos.items() if k in ap}}.values()), ap)
    ya, nuevos = {a["id"] for a in crudo}, 0
    for r in P:
        m, pv = r["matchId"], prev.get(r["matchId"])
        p, casas = leer(r)
        if p is None:
            continue
        for a in crudo:   # los que ya sonaron: la cuota de ahora, y fuera si ninguna casa llega
            if a["id"].startswith(f"o-{m}-"):
                lo = int(a["id"][-1])
                casa, c = max(casas.items(), key=lambda kv: kv[1][lo])
                a.update(casa=casa, cuota=c[lo], cs={k: v[lo] for k, v in casas.items()}, val=c[lo] >= a["min"])
        if not pv or m not in ap or not vis[m][0] or ahora - T(vis[m][0]) > FRESCO:
            continue
        for lo, s in ((0, 1), (1, -1)):
            ph, po, pn = (pv["p"], pv["o"], p) if lo == 0 else (1 - pv["p"], 1 - pv["o"], 1 - p)
            aid = f"o-{m}-{lo}"
            if aid in ya or ph - po < PREVE or ph - pn < PREVE:
                continue
            V = {k: c[lo] for k, c in casas.items() if 1.3 <= c[lo] <= 4 and c[lo] <= RARA * ap[m][lo] and c[lo] * ph >= 1}
            if not V:
                continue
            casa = max(V, key=V.get)
            n1, n2 = nombre(r, 1), nombre(r, 2)
            h = T(r["startTime"]).astimezone(__import__("vigia").MADRID)
            fin = ap[m][lo] * po / ph   # cuota media de cierre que prevé
            f2 = lambda x: f"{x:.2f}".replace(".", ",")
            crudo.append({"id": aid, "inicio": r["startTime"], "min": math.ceil(100 / ph) / 100, "mid": m, "jug": (n1, n2)[lo], "partido": f"{n1} vs {n2} · {h:%d/%m %H:%M}",
                          "casa": casa, "cuota": V[casa], "val": True, "cs": {k: v[lo] for k, v in casas.items()}, "tor": torneo(r), "i": info(r),
                          "por": f"acaba de abrir · ➡️ Hacia dónde va: la media abrió a {f2(ap[m][lo])} y creo que cerrará sobre {f2(fin)} (acierta la dirección 7 u 8 de cada 10 veces)",
                          "titulo": f"🆕 {casa} acaba de abrir"})
            ya.add(aid)
            nuevos += 1
            if apunta:
                apunta({"visto": ahora.astimezone(h.tzinfo).strftime("%Y-%m-%d %H:%M"), "match_id": m, "inicio": r["startTime"], "tipo": "apertura", "jugador": (n1, n2)[lo], "lado": lo,
                        "casa": casa, "cuota": V[casa], "justa_pin": "", "apertura": ap[m][lo], "pts": round((ph - po) * 100, 1)})
    if est is not None or P:
        RUTA.write_text(json.dumps({"v": vis}, separators=(",", ":")), encoding="utf-8")
    return nuevos


def main():
    import historial
    import silencio
    import vigia as V
    from combinar import combinar
    ahora = datetime.now(timezone.utc)
    # es lo único que suena: tiene prioridad sobre las demás miradas (unos 0,0015 $ cada una)
    if silencio.callado() or not V.ritmo_ok(ahora, 4.5, .35) or V.gasto_mes() > float(os.environ.get("TOPE_VIGIA", "4.5")):
        print("Apertura: no se mira (es de noche o el gasto del mes va justo)")
        return
    bruto = V.descargar(["+1"], False)
    al = json.loads(V.ALERTAS.read_text(encoding="utf-8"))
    crudo = al.get("dinero_crudo") or []
    n = busca(bruto, ahora, crudo, V.leer, V.apunta)
    al["dinero_crudo"], al["dinero"] = crudo, combinar(crudo)
    historial.registrar(al["dinero"])
    historial.cogible({r["matchId"]: V.leer(r)[1] for r in bruto}, {r["matchId"]: [r.get("player1Name"), r.get("player2Name")] for r in bruto}, ahora)
    V.ALERTAS.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    print(f"Apertura: {len(bruto)} partidos de mañana, {n} avisos nuevos")


if __name__ == "__main__":
    main()
