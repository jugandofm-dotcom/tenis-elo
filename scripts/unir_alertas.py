"""Junta los avisos de esta copia con los que otra ejecución (vigía o cálculo diario) haya subido mientras tanto,
para que ninguna borre los de la otra. Uso: python scripts/unir_alertas.py diario|vigia   (después de git pull/fetch)"""
import csv, io, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from combinar import combinar

RAIZ = Path(__file__).resolve().parent.parent
DEL_VIGIA = ("v", "r", "x", "k", "q")


def remoto(ruta):
    r = subprocess.run(["git", "show", f"origin/main:{ruta}"], cwd=RAIZ, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def unir(mio, suyo, quien):
    """El dueño de cada aviso manda: v/r/x son del vigía, el resto del cálculo diario; 'm' (previsión) lo ponen los dos."""
    ahora = datetime.now(timezone.utc)
    vig, dia = (mio, suyo) if quien == "vigia" else (suyo, mio)
    cr = lambda d: d.get("dinero_crudo", [])
    tipo = lambda a: a["id"].split("-")[0]
    lista = [a for a in cr(vig) if tipo(a) in DEL_VIGIA] + [a for a in cr(dia) if tipo(a) not in DEL_VIGIA]
    lista += [a for a in cr(vig) if tipo(a) == "m"]
    vueltas = {(a.get("de") or "") for a in lista if tipo(a) == "x"}
    out, ids = [], set()
    # lo confirmado en las casas españolas (confirma.py) no se pierde aunque la otra copia haya rehecho el aviso
    todos = cr(vig) + cr(dia)
    for a in lista:
        b = max((x for x in todos if x["id"] == a["id"] and x.get("conf")), key=lambda x: x["conf"], default=None)
        if b and b["conf"] > (a.get("conf") or ""):
            a.update({k: b[k] for k in ("casa", "cuota", "val", "conf", "wmx", "wes", "wv", "urls", "cs") if k in b})
        if not a.get("cs"):
            b2 = next((x for x in todos if x.get("cs") and x.get("mid") == a.get("mid") and x.get("jug") == a.get("jug")), None)
            if b2:
                a["cs"] = b2["cs"]
        if not (b and b["conf"] == a.get("conf")) and not a.get("wmx"):
            b = next((x for x in todos if x.get("wmx") and x.get("mid") == a.get("mid") and x.get("jug") == a.get("jug")), None)
            if b:
                a["wmx"] = b["wmx"]
                if a.get("min") and a["wmx"] >= a["min"]:
                    a["wv"] = 1
    for a in lista:
        if a["id"] in ids or datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")) <= ahora:
            continue
        if a.get("mid") and f"{a['mid']}|{a.get('jug')}" in vueltas:
            continue
        ids.add(a["id"]); out.append(a)
    base = dict(dia or mio)
    base["dinero_crudo"], base["dinero"] = out, combinar(out)
    return base


def main(quien):
    p = RAIZ / "docs" / "alertas.json"
    try:
        suyo = json.loads(remoto("docs/alertas.json") or "{}")
    except ValueError:
        suyo = {}
    p.write_text(json.dumps(unir(json.loads(p.read_text(encoding="utf-8")), suyo, quien), ensure_ascii=False), encoding="utf-8")
    __import__("silencio").guardar()   # de noche, la app del móvil tampoco suena
    c = RAIZ / "datos" / "papel" / "anticipo.csv"
    r = remoto("datos/papel/anticipo.csv")
    if r and c.exists():
        a, b = list(csv.DictReader(io.StringIO(r))), list(csv.DictReader(open(c, newline="", encoding="utf-8")))
        filas = list({tuple(x.values()): x for x in a + b}.values())
        filas.sort(key=lambda x: x["visto"])
        with open(c, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
    import historial
    try:
        suyo_h = json.loads(remoto("docs/datos/historial.json") or "[]")
    except ValueError:
        suyo_h = []
    historial.guardar(historial.unir(historial.leer(), suyo_h))
    # contador de consultas (el mayor de los dos) y avisos ya enviados (los de ambos)
    for ruta, junta in (("datos/oddspapi_uso.json", lambda a, b: max((a, b), key=lambda x: (x.get("mes", ""), x.get("n", 0)))),
                        ("datos/telegram_enviados.json", lambda a, b: {**a, **b}),
                        ("datos/confirma.json", lambda a, b: a if (a.get("dia", ""), a.get("n", 0) + a.get("b", 0) + a.get("listas", 0)) >= (b.get("dia", ""), b.get("n", 0) + b.get("b", 0) + b.get("listas", 0)) else b)):
        try:
            b = json.loads(remoto(ruta) or "{}"); q = RAIZ / ruta
            a = json.loads(q.read_text(encoding="utf-8")) if q.exists() else {}
            if a or b:
                q.write_text(json.dumps(junta(a, b), ensure_ascii=False), encoding="utf-8")
        except ValueError:
            pass
    if quien == "diario":
        for ruta in ("datos/vigia.json", "datos/vigia_uso.json", "docs/datos/casas_lentas.json", "docs/datos/vigia_ult.json", "datos/pinnacle_cache.json",
                     "datos/pinnfeed.json", "datos/duracion.json", "docs/datos/duracion.json", "datos/papel/rastreo.csv", "datos/bet365.json", "datos/pinn_hist.json", "docs/datos/mercado.json"):
            x = remoto(ruta)
            if x:
                (RAIZ / ruta).write_text(x, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
