"""Sigue a Pinnacle gratis (PinnFeed) sin parar durante toda la pasada del vigía: cada minuto más o menos de 8:00 a 24:00 y cada 10 de madrugada.

- Si el movimiento es fuerte (4 puntos en una hora, mercado.py), pide mirar tus casas AL MOMENTO: si alguna aún paga, sale el aviso 🔷.
- Cuando Pinnacle se mueve 1,5 puntos o más desde la última vez que miramos TUS casas, pide una mirada (TOCA pin).
- Si bet365 se ha quedado atrás, pide revisarla (TOCA bet); si toca leerla, TOCA foto; si hay movimientos que publicar, TOCA guarda.
- Si PinnFeed falla o no trae nuestros partidos: miradas a ciegas (TOCA extra) cada 14 minutos, como antes.
Va escribiendo esas órdenes en su salida y el vigía (vigia.yml) las cumple mientras esto sigue mirando. NADA = se acabó.
No escribe en el repositorio: deja sus archivos en /tmp/estado y el vigía los copia al guardar.
Uso: python -u scripts/rastreo.py <hora de fin en segundos unix>
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bet365  # noqa: E402
import combinar  # noqa: E402
import mercado  # noqa: E402
import pinnfeed as PF  # noqa: E402
from combinar import PRUEBA  # noqa: E402
import vigia as V  # noqa: E402

TMP = Path(os.environ.get("RASTREO_TMP", "/tmp"))
HORAS, LEJOS, SALTO, SEPARA, TOPE_DIA, PUBLICA = 16, 24, 1.5, 300, 950, 600


def prob(g):
    return (1 / g[0]) / (1 / g[0] + 1 / g[1])


def escribe(nombre, x):
    p = TMP / nombre
    q = p.with_suffix(".tmp")
    q.write_text(json.dumps(x), encoding="utf-8")
    q.replace(p)   # de golpe: quien lo lee nunca ve medio archivo


def torneos():
    try:
        v = json.loads((V.RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))
        return {r.get("matchId"): {"tor": combinar.torneo(r), "i": combinar.info(r)} for r in v.values()}
    except (OSError, ValueError):
        return {}


def movidos(base, pins, cerca, ts):
    """Partidos en los que Pinnacle se ha movido SALTO puntos o más desde la base y la cuota del que sube es apostable."""
    out = []
    for m, g in pins.items():
        p, b = prob(g), base.get(m)
        if not b:
            base[m] = [p, ts]
            continue
        d = (p - b[0]) * 100
        lado = 0 if d > 0 else 1
        if abs(d) >= SALTO and 1.25 <= g[lado] <= 4.2 and m in cerca:
            out.append({"mid": m, "lado": lado, "pts": round(abs(d), 1), "p": round(p if lado == 0 else 1 - p, 4), "min": round((ts - b[1]) / 60)})
    return out


def en_espera(ts, hechas):
    """Avisos 🔷/🏷️ que ya han esperado lo suyo: hay que volver a mirar si la cuota sigue ahí (dos intentos como mucho)."""
    if datetime.fromtimestamp(ts, V.MADRID).hour < 8:
        return []
    try:
        cr = json.loads((V.RAIZ / "docs" / "alertas.json").read_text(encoding="utf-8")).get("dinero_crudo") or []
    except (OSError, ValueError):
        return []
    out = []
    for a in cr:
        if a.get("vt") and not a.get("val") and not a.get("conf") and hechas.get(a["id"] + a["vt"], 0) < (1 if a.get("bet") else 2) \
                and ts - datetime.fromisoformat(a["vt"]).timestamp() >= V.AGUANTE * 60:
            hechas[a["id"] + a["vt"]] = hechas.get(a["id"] + a["vt"], 0) + 1
            out.append({"mid": a["mid"], "lado": int(a["id"][-1]), "pts": 0, "p": 0, "min": 0, "rev": 1, "fuerte": 1, **({"bet": 1} if a.get("bet") else {})})
    return out


ABRE = lambda ts: 1800 if ts < 1799449200 else 900   # hasta que se renueva Apify (9 de enero de 2027), cada 30 min; luego cada 15. Cada cuánto se mira qué partidos de mañana acaban de abrir


def cada(ts, usadas=0):
    """Segundos entre lecturas: de madrugada (no se avisa) cada 10 min; de 8 a 24 h se reparten las consultas gratis que quedan, nunca menos de 45 s."""
    L = datetime.fromtimestamp(ts, V.MADRID)
    if L.hour < 8:
        return 600
    return min(300, max(45, (24 * 3600 - L.hour * 3600 - L.minute * 60 - L.second) / max(1, TOPE_DIA - 15 - usadas)))


def main(fin, ahora=time.time, duerme=time.sleep):
    M, mem, base, ya, tor = {}, {}, {}, [], torneos()
    mirada, ciega, publicado, foto_t, pendientes, fuertes = 0, ahora(), 0, 0, 0, []
    usadas, fallos, pf = 0, 0, bool(os.environ.get("PINNFEED_KEY"))
    # en prueba solo suena 🆕 (apertura.py): las miradas caras a 🔷/🏷️ se dejan en las de cada hora y lo ahorrado va a mirar qué partidos abren
    fuera = ("TOCA pin", "TOCA bet", "TOCA foto", "TOCA extra") if PRUEBA else ()
    pide = lambda q: None if q in fuera else print(q, flush=True)
    abre = 0   # la primera, nada más empezar la pasada
    log = lambda *a: print(*a, file=sys.stderr, flush=True)
    if pf:
        try:
            usadas = (PF._get("account").get("usage") or {}).get("restRequestsToday") or 0
        except Exception as ex:  # noqa: BLE001
            log("Rastreo: no pude leer el uso de PinnFeed:", type(ex).__name__)
    vacias, cerca, hechas = 0, {}, {}
    while True:
        ts = ahora()
        dt = datetime.fromtimestamp(ts, timezone.utc)
        c2 = V.proximos(dt, LEJOS)
        # si el vigía está cambiando los archivos justo ahora, vale la lista de antes
        vacias = 0 if c2 else vacias + 1
        cerca = c2 or (cerca if vacias < 3 else {})
        if ts >= fin or (not cerca and vacias >= 3):
            break
        c16 = {m: v for m, v in cerca.items() if (datetime.fromisoformat(v[0].replace("Z", "+00:00")) - dt).total_seconds() <= HORAS * 3600}
        cubre = 0
        if cerca and pf and fallos < 5 and usadas < TOPE_DIA:
            try:
                evs, n = PF.novedades(mem)
                usadas += n
                pins = PF.cruza(evs, cerca)
                escribe("pins.json", {"t": ts, "p": pins})
                cubre, fallos = len(pins) / len(cerca), 0
                if any(m not in tor for m in pins):
                    tor = torneos() or tor
                pendientes += mercado.mirar(M, pins, cerca, ts, tor, fuertes)
                if fuertes and ts - mirada >= 45:   # antes que nada: aquí cada segundo cuenta
                    log("Rastreo: movimiento fuerte:", ", ".join(f"{cerca[x['mid']][1 + x['lado']]} +{x['pts']}" for x in fuertes))
                    escribe("toca_pin.json", fuertes)
                    for x in fuertes:
                        base[x["mid"]] = [prob(pins[x["mid"]]) if x["mid"] in pins else (x["p"] if x["lado"] == 0 else 1 - x["p"]), ts]
                    fuertes, mirada, ciega = [], ts, ts
                    pide("TOCA pin")
                mercado.guardar(M, TMP / "estado")
                if pendientes and ts - publicado >= PUBLICA:
                    pide("TOCA guarda")
                    publicado, pendientes = ts, 0
                p16 = {m: g for m, g in pins.items() if m in c16}
                if PF.vale():   # bet365 sigue a Pinnacle con horas de retraso: se busca en cada vuelta
                    if ts - foto_t >= 1200 and bet365.toca(c16, dt):
                        pide("TOCA foto")
                        foto_t = ts
                    hay = bet365.busca(p16, dt, ya)
                    if hay:
                        log("Rastreo: bet365 se ha quedado atrás:", ", ".join(cerca[x["mid"]][1 + x["lado"]] for x in hay))
                        escribe("toca_bet.json", hay)
                        pide("TOCA bet")
                mv = movidos(base, p16, c16, ts)
                if mv and ts - mirada >= SEPARA:
                    log(f"Rastreo: Pinnacle se mueve en {len(mv)} partidos:", ", ".join(f"{cerca[x['mid']][1 + x['lado']]} +{x['pts']}" for x in mv))
                    escribe("toca_pin.json", mv)
                    for m, g in p16.items():   # base nueva: lo que veremos ahora en tus casas
                        base[m] = [prob(g), ts]
                    mirada = ciega = ts
                    pide("TOCA pin")
            except Exception as ex:  # noqa: BLE001
                fallos += 1
                mem.clear()
                log("Rastreo: fallo:", type(ex).__name__, getattr(ex, "code", ""), str(ex)[:120])
        # segunda mirada a los avisos en espera: si la cuota aguanta, suenan
        if ts - mirada >= 120:
            rev = [x for x in en_espera(ts, hechas) if x["mid"] in cerca]
            try:
                g = json.loads((TMP / "pins.json").read_text(encoding="utf-8"))["p"]
            except (OSError, ValueError, KeyError):
                g = {}
            rb = [{**x, "g": g[x["mid"]], "c": g[x["mid"]]} for x in rev if x.get("bet") and x["mid"] in g]
            rev = [x for x in rev if not x.get("bet")]
            if rb:
                log("Rastreo: comprobar bet365 en directo:", ", ".join(cerca[x["mid"]][1 + x["lado"]] for x in rb))
                escribe("toca_bet.json", rb)
                pide("TOCA bet")
            if rev:
                log(f"Rastreo: segunda mirada a {len(rev)} avisos en espera")
                escribe("toca_pin.json", rev)
                mirada = ts
                pide("TOCA pin")
        if PRUEBA and ts - abre >= ABRE(ts) and datetime.fromtimestamp(ts, V.MADRID).hour >= 8:
            abre = ts
            pide("TOCA abre")
        # miradas a ciegas: cada 14 min; si Pinnacle cubre casi todo, la mitad (si no se mueve, casi nunca hay nada)
        if ts - ciega >= (1680 if cubre >= .6 else 840):
            ciega = ts
            if V.proximos(dt, 3):
                pide("TOCA extra")
        if not cerca:
            duerme(5)
            continue
        duerme(max(1, min(cada(ts, usadas) - (ahora() - ts), fin - ts)))
    log(f"Rastreo: fin · {usadas} consultas de PinnFeed hoy")
    pide("NADA")


if __name__ == "__main__":
    main(float(sys.argv[1]))
