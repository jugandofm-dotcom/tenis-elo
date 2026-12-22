"""Resumen de los avisos de mercado (datos/papel/anticipo.csv) contra lo que pasó: docs/datos/avisos.json.
Por tipo: cuántos, en cuántos la cuota de cierre quedó por debajo de la del aviso (llegamos antes que el mercado),
valor medio (cuota del aviso × probabilidad de cierre sin margen - 1) y beneficio apostando 1 unidad a la cuota del aviso."""
import csv, json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRES = {"temprano": "⏱️ Empieza a entrar dinero (fotos)", "vigia": "⏱️ Empieza a entrar dinero (vigía)",
           "rezagada": "🐢 Casa rezagada", "pinnacle": "💡 Paga más que Pinnacle", "modelo": "🔮 El modelo se adelanta (retirado)", "prevision": "📉 La cuota va a bajar", "pin_mueve": "🏷️ Pinnacle acaba de moverse"}


def main():
    ruta = RAIZ / "datos" / "papel" / "anticipo.csv"
    if not ruta.exists():
        return
    res = {}
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                res[r["match_id"]] = r
    tipos = {}
    hechos, hist = set(), []
    for a in csv.DictReader(open(ruta, newline="", encoding="utf-8")):
        if (a["match_id"], a["tipo"], a["lado"]) in hechos:  # el mismo aviso apuntado por el vigía y por la chuleta: cuenta el primero
            continue
        hechos.add((a["match_id"], a["tipo"], a["lado"]))
        if a["tipo"] not in NOMBRES or not a["cuota"]:
            continue
        r = res.get(a["match_id"])
        t = tipos.setdefault(a["tipo"], {"nombre": NOMBRES[a["tipo"]], "n": 0, "cerrados": 0, "antes": 0, "clv": 0.0, "ben": 0.0, "ganados": 0})
        t["n"] += 1
        if not r or r.get("estado") == "walkover":
            continue
        ape = a["jugador"].split()[0].lower()
        gana = ape in r["ganador"].lower()
        if not gana and ape not in r["perdedor"].lower():
            continue
        try:
            cierre = float(r["cuota_cierre_ganador" if gana else "cuota_cierre_perdedor"])
            otro = float(r["cuota_cierre_perdedor" if gana else "cuota_cierre_ganador"])
        except (ValueError, TypeError):
            continue
        c = float(a["cuota"])
        t["cerrados"] += 1
        t["antes"] += c > cierre + 0.005
        t["clv"] += c * (1 / cierre) / (1 / cierre + 1 / otro) - 1
        t["ben"] += (c - 1) if gana else -1
        t["ganados"] += gana
        if a["tipo"] != "modelo" and a["visto"] >= "2026-12-22":  # los de antes eran de reglas ya cambiadas
            hist.append({"fecha": r["fecha"], "jugador": a["jugador"], "nombre": NOMBRES[a["tipo"]], "casa": a["casa"], "cuota": c, "gana": bool(gana),
                         "valor": round(c * (1 / cierre) / (1 / cierre + 1 / otro) - 1, 4)})
    for t in tipos.values():
        k = t["cerrados"] or 1
        t["pct_antes"] = round(t["antes"] / k, 3)
        t["clv"] = round(t["clv"] / k, 4)
        t["yield"] = round(t["ben"] / k, 4)
        t["ben"] = round(t["ben"], 2)
    (RAIZ / "docs" / "datos").mkdir(parents=True, exist_ok=True)
    (RAIZ / "docs" / "datos" / "avisos.json").write_text(json.dumps(list(tipos.values()), ensure_ascii=False), encoding="utf-8")
    (RAIZ / "docs" / "datos" / "avisos_hist.json").write_text(json.dumps(sorted(hist, key=lambda x: x["fecha"], reverse=True)[:60], ensure_ascii=False), encoding="utf-8")
    print("Resumen de avisos:", {k: (v["cerrados"], v["clv"]) for k, v in tipos.items()})


if __name__ == "__main__":
    main()
