"""Lee la página de MTO de The Tennis Trader pegada a mano en mto/pegar_aqui.txt y acumula los MTO en
datos/mto/mto.csv (sin repetir). Cruza cada MTO con nuestros jugadores (docs/jugadores/indice.json).

Fuente: https://thetennistrader.com/tennis-medical-timeouts.html (copiada a mano por el usuario).
"""
import csv, json, re, sys, unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "mto" / "pegar_aqui.txt"
SALIDA = RAIZ / "datos" / "mto" / "mto.csv"
COLS = ["fecha", "jugador_web", "jugador_id", "nombre", "evento", "torneo", "circuito", "mtos_temporada",
        "ultimo_mto_previo", "marcador", "minutos", "cuotas", "superficie", "fuente"]


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).split()


def separar(nombre_web):
    """'L. Andrade da Silva' -> (['andrade','da','silva'], 'l'); 'Teixido Garcia Aran' -> (...,'')"""
    partes = nombre_web.split()
    ini = [p for p in partes if re.fullmatch(r"[A-ZÁÉÍÓÚÑ]\.", p)]
    ape = [p for p in partes if p not in ini]
    return norm(" ".join(ape)), (norm(ini[0])[0] if ini else "")


def evento(ev):
    """'ATP Challenger. Nonthaburi 3. Qualification' -> (circuito, torneo)"""
    ev = ev.split(" / ")[0]
    trozos = [t.strip() for t in ev.split(".") if t.strip()]
    circ = trozos[0] if trozos else ""
    resto = [t for t in trozos[1:] if t.lower() not in ("qualification", "men", "women")]
    return circ, (resto[0].replace("-", " ") if resto else "")


def leer(texto):
    lineas = [l.strip() for l in texto.splitlines()]
    out = []
    # Registro completo: 3 líneas por MTO
    for i, l in enumerate(lineas):
        m = re.match(r"^(.+?) took a medical timeout (\d+) this season$", l)
        if not m or i + 2 >= len(lineas):
            continue
        m2 = re.match(r"^(\d{4}-\d{2}-\d{2}) · (.+)$", lineas[i + 1])
        if not m2:
            continue
        det = lineas[i + 2]
        prev = re.search(r"last MTO (\d{2})\.(\d{2})\.(\d{2})", det)
        sc = re.search(r"score (.+?) ⌚️", det)
        mins = re.search(r"⌚️\s*(\d+)\s*m", det)
        odds = re.search(r"odds (.+?) · ", det)
        sup = det.rsplit(" · ", 1)[-1].strip() if " · " in det else ""
        circ, tor = evento(m2.group(2))
        out.append({"fecha": m2.group(1), "jugador_web": m.group(1), "evento": m2.group(2), "torneo": tor, "circuito": circ,
                    "mtos_temporada": m.group(2),
                    "ultimo_mto_previo": f"20{prev.group(3)}-{prev.group(2)}-{prev.group(1)}" if prev else "",
                    "marcador": sc.group(1).strip() if sc else "", "minutos": mins.group(1) if mins else "",
                    "cuotas": odds.group(1).strip() if odds else "", "superficie": sup, "fuente": "registro"})
    # Tabla "Currently hurt" (14 días): solo lo que no esté ya en el registro
    vistos = {(o["jugador_web"], o["fecha"]) for o in out}
    for l in lineas:
        c = l.split("\t")
        if len(c) == 5 and re.match(r"^\d{4}-\d{2}-\d{2}", c[1]):
            fecha = c[1][:10]
            if (c[0], fecha) in vistos:
                continue
            circ, tor = evento(c[2])
            out.append({"fecha": fecha, "jugador_web": c[0], "evento": c[2], "torneo": tor, "circuito": circ,
                        "mtos_temporada": c[4].strip(), "ultimo_mto_previo": "", "marcador": "", "minutos": "",
                        "cuotas": "", "superficie": "", "fuente": "tabla"})
    return out


def cruzar(regs):
    idx = json.load(open(RAIZ / "docs" / "jugadores" / "indice.json", encoding="utf-8"))["jugadores"]
    por_ape = {}
    for j in idx:
        # nuestro formato: "Andrade da Silva L." / "Cui J."
        partes = j[1].split()
        ini = [p for p in partes if re.fullmatch(r"[A-Za-zÀ-ÿ]{1,2}\.", p)]
        ape = norm(" ".join(p for p in partes if p not in ini))
        por_ape.setdefault(" ".join(ape), []).append((j, norm(ini[0])[0] if ini and norm(ini[0]) else ""))
    for r in regs:
        ape, ini = separar(r["jugador_web"])
        cands = por_ape.get(" ".join(ape), [])
        if ini:
            cands = [c for c in cands if not c[1] or c[1] == ini] or cands
        if len(cands) > 1 and r["torneo"]:
            # desempate: el que jugó ese torneo
            t = " ".join(norm(r["torneo"]))
            filtr = []
            for j, _ in cands:
                f = RAIZ / "docs" / "jugadores" / f"{j[0]}.json"
                ps = json.load(open(f, encoding="utf-8"))["partidos"] if f.exists() else []
                if any(" ".join(norm(p[1])) == t for p in ps[:15]):
                    filtr.append((j, _))
            cands = filtr or cands
        if len(cands) == 1:
            r["jugador_id"], r["nombre"] = cands[0][0][0], cands[0][0][1]
        else:
            r.setdefault("jugador_id", ""); r.setdefault("nombre", "")
    return regs


def main():
    texto = ENTRADA.read_text(encoding="utf-8") if ENTRADA.exists() else ""
    regs = cruzar(leer(texto))
    previos = {}
    if SALIDA.exists():
        with open(SALIDA, newline="", encoding="utf-8") as fh:
            for x in csv.DictReader(fh):
                previos[(x["jugador_web"], x["fecha"], x["evento"], x["marcador"])] = x
    nuevos = 0
    for r in regs:
        k = (r["jugador_web"], r["fecha"], r["evento"], r["marcador"])
        if r["fuente"] == "tabla" and any(p["jugador_web"] == r["jugador_web"] and p["fecha"] == r["fecha"] for p in previos.values()):
            continue
        if k not in previos:
            nuevos += 1
        previos[k] = {c: r.get(c, "") for c in COLS}
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    filas = sorted(previos.values(), key=lambda x: (x["fecha"], x["jugador_web"]), reverse=True)
    with open(SALIDA, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(filas)
    cruz = sum(1 for r in regs if r.get("jugador_id"))
    print(f"Leídos {len(regs)} MTO ({cruz} cruzados con nuestros jugadores). Nuevos: {nuevos}. Total guardados: {len(filas)}.")


if __name__ == "__main__":
    main()
